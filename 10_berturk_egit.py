# -*- coding: utf-8 -*-
"""
ASAMA 10 — BERTURK FINE-TUNING DENEYI
=====================================

Temiz veri üzerindeki doğal açıklamaları kullanarak BERTurk modelini
Neden-Hasar sınıflandırması için fine-tune eder.

Girdi:
    cikti/veri_temiz.pkl

Çıktı:
    cikti/berturk_modeli/
    cikti/berturk_etiket_haritasi.json
    cikti/10_berturk_raporu.txt
    cikti/10_berturk_en_iyi_model.pt
"""

import json
import math
import random
import time
from collections import Counter

import numpy as np
import pandas as pd
import torch
from sklearn.metrics import classification_report, confusion_matrix
from sklearn.model_selection import train_test_split
from torch.utils.data import DataLoader, Dataset
from transformers import (
    AutoModelForSequenceClassification,
    AutoTokenizer,
    get_linear_schedule_with_warmup,
)

import config
import ortak


BERTURK_MODEL_ADI = "dbmdz/bert-base-turkish-cased"
METIN_SUTUNU = "Aciklama"
HEDEF_SUTUNU = "Neden_Hasar"

MAKSIMUM_TOKEN = 128
BATCH_SIZE = 8
EPOCH_SAYISI = 4
OGRENME_ORANI = 2e-5
WEIGHT_DECAY = 0.01
WARMUP_ORANI = 0.10
GRADIENT_CLIP = 1.0
ERKEN_DURDURMA_SABRI = 2

BERTURK_KLASORU = config.CIKTI_KLASORU / "berturk_modeli"
BERTURK_EN_IYI_MODEL = config.CIKTI_KLASORU / "10_berturk_en_iyi_model.pt"
BERTURK_ETIKET_HARITASI = (
    config.CIKTI_KLASORU / "berturk_etiket_haritasi.json"
)
BERTURK_RAPORU = config.CIKTI_KLASORU / "10_berturk_raporu.txt"


def rastgeleligi_sabitle(tohum):
    random.seed(tohum)
    np.random.seed(tohum)
    torch.manual_seed(tohum)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(tohum)


def cihaz_sec():
    if torch.backends.mps.is_available():
        return torch.device("mps")
    if torch.cuda.is_available():
        return torch.device("cuda")
    return torch.device("cpu")


def metni_hazirla(deger):
    if pd.isna(deger):
        return ""
    return " ".join(str(deger).split()).strip()


def saniyeyi_yaz(saniye):
    saniye = max(0, int(saniye))
    dakika, saniye = divmod(saniye, 60)
    saat, dakika = divmod(dakika, 60)
    if saat:
        return f"{saat} sa {dakika} dk {saniye} sn"
    if dakika:
        return f"{dakika} dk {saniye} sn"
    return f"{saniye} sn"


def top_k_dogruluk(gercekler, olasiliklar, k):
    if len(gercekler) == 0:
        return 0.0
    k = min(k, olasiliklar.shape[1])
    ilk_k = np.argsort(olasiliklar, axis=1)[:, -k:]
    dogru = sum(
        int(gercek in adaylar)
        for gercek, adaylar in zip(gercekler, ilk_k)
    )
    return dogru / len(gercekler)


def sinif_agirliklarini_hesapla(y_egitim, sinif_sayisi):
    sayim = Counter(int(x) for x in y_egitim)
    toplam = len(y_egitim)
    agirliklar = []
    for sinif_id in range(sinif_sayisi):
        adet = sayim.get(sinif_id, 1)
        agirliklar.append(toplam / (sinif_sayisi * adet))
    return torch.tensor(agirliklar, dtype=torch.float32)


class MetinDataset(Dataset):
    def __init__(self, metinler, etiketler, tokenizer, maksimum_token):
        self.metinler = list(metinler)
        self.etiketler = list(etiketler)
        self.tokenizer = tokenizer
        self.maksimum_token = maksimum_token

    def __len__(self):
        return len(self.metinler)

    def __getitem__(self, indeks):
        kodlama = self.tokenizer(
            self.metinler[indeks],
            add_special_tokens=True,
            max_length=self.maksimum_token,
            padding="max_length",
            truncation=True,
            return_attention_mask=True,
            return_tensors="pt",
        )
        return {
            "input_ids": kodlama["input_ids"].squeeze(0),
            "attention_mask": kodlama["attention_mask"].squeeze(0),
            "labels": torch.tensor(
                int(self.etiketler[indeks]),
                dtype=torch.long,
            ),
        }


def bir_epoch_egit(
    model,
    veri_yukleyici,
    optimizer,
    scheduler,
    kayip_fonksiyonu,
    cihaz,
):
    model.train()
    toplam_kayip = 0.0
    dogru = 0
    toplam = 0

    for adim, batch in enumerate(veri_yukleyici, start=1):
        optimizer.zero_grad(set_to_none=True)

        input_ids = batch["input_ids"].to(cihaz)
        attention_mask = batch["attention_mask"].to(cihaz)
        labels = batch["labels"].to(cihaz)

        cikti = model(
            input_ids=input_ids,
            attention_mask=attention_mask,
        )

        logits = cikti.logits
        kayip = kayip_fonksiyonu(logits, labels)
        kayip.backward()

        torch.nn.utils.clip_grad_norm_(
            model.parameters(),
            GRADIENT_CLIP,
        )

        optimizer.step()
        scheduler.step()

        toplam_kayip += float(kayip.item())
        tahminler = torch.argmax(logits, dim=1)
        dogru += int((tahminler == labels).sum().item())
        toplam += int(labels.size(0))

        if adim % 20 == 0 or adim == len(veri_yukleyici):
            print(
                f"      Batch {adim:>4}/{len(veri_yukleyici):<4} "
                f"kayip={kayip.item():.4f}"
            )

    return (
        toplam_kayip / len(veri_yukleyici),
        dogru / toplam if toplam else 0.0,
    )


@torch.no_grad()
def degerlendir(model, veri_yukleyici, kayip_fonksiyonu, cihaz):
    model.eval()

    toplam_kayip = 0.0
    tum_olasiliklar = []
    tum_tahminler = []
    tum_gercekler = []

    for batch in veri_yukleyici:
        input_ids = batch["input_ids"].to(cihaz)
        attention_mask = batch["attention_mask"].to(cihaz)
        labels = batch["labels"].to(cihaz)

        cikti = model(
            input_ids=input_ids,
            attention_mask=attention_mask,
        )

        logits = cikti.logits
        kayip = kayip_fonksiyonu(logits, labels)
        olasiliklar = torch.softmax(logits, dim=1)
        tahminler = torch.argmax(olasiliklar, dim=1)

        toplam_kayip += float(kayip.item())
        tum_olasiliklar.append(
            olasiliklar.detach().cpu().numpy()
        )
        tum_tahminler.extend(
            tahminler.detach().cpu().numpy().tolist()
        )
        tum_gercekler.extend(
            labels.detach().cpu().numpy().tolist()
        )

    olasiliklar = np.concatenate(
        tum_olasiliklar,
        axis=0,
    )

    return (
        toplam_kayip / len(veri_yukleyici),
        np.asarray(tum_gercekler, dtype=np.int64),
        np.asarray(tum_tahminler, dtype=np.int64),
        olasiliklar,
    )


def main():
    baslangic_zamani = time.time()

    ortak.klasorleri_hazirla()
    rastgeleligi_sabitle(config.RASTGELE_TOHUM)
    ortak.baslik("ASAMA 10 - BERTURK FINE-TUNING DENEYI")

    cihaz = cihaz_sec()

    print(f"BERTurk modeli     : {BERTURK_MODEL_ADI}")
    print(f"Cihaz              : {cihaz}")
    print(f"PyTorch            : {torch.__version__}")
    print(f"Maksimum token     : {MAKSIMUM_TOKEN}")
    print(f"Batch size         : {BATCH_SIZE}")
    print(f"Epoch              : {EPOCH_SAYISI}")
    print(f"Öğrenme oranı      : {OGRENME_ORANI}")

    df = ortak.nesne_yukle(config.VERI_TEMIZ).copy()

    ortak.sutun_kontrol(
        df,
        [METIN_SUTUNU, HEDEF_SUTUNU],
        "BERTurk eğitim verisi",
    )

    df = df[
        df[METIN_SUTUNU].notna()
        & df[HEDEF_SUTUNU].notna()
    ].copy()

    df[METIN_SUTUNU] = (
        df[METIN_SUTUNU]
        .map(metni_hazirla)
    )

    df = df[
        df[METIN_SUTUNU] != ""
    ].reset_index(drop=True)

    etiketler = sorted(
        df[HEDEF_SUTUNU].astype(str).unique()
    )

    etiketten_idye = {
        etiket: indeks
        for indeks, etiket in enumerate(etiketler)
    }

    idden_etikete = {
        indeks: etiket
        for etiket, indeks in etiketten_idye.items()
    }

    df["Etiket_ID"] = (
        df[HEDEF_SUTUNU]
        .astype(str)
        .map(etiketten_idye)
    )

    print()
    print(f"Toplam temiz satır : {len(df):,}")
    print(f"Sınıf sayısı       : {len(etiketler):,}")

    egitim_df, test_df = train_test_split(
        df,
        test_size=config.TEST_ORANI,
        random_state=config.RASTGELE_TOHUM,
        stratify=df["Etiket_ID"],
    )

    print(f"Eğitim satırı      : {len(egitim_df):,}")
    print(f"Test satırı        : {len(test_df):,}")

    print()
    print("Tokenizer yükleniyor...")

    tokenizer = AutoTokenizer.from_pretrained(
        BERTURK_MODEL_ADI,
        use_fast=True,
    )

    print("BERTurk sınıflandırma modeli yükleniyor...")

    model = AutoModelForSequenceClassification.from_pretrained(
        BERTURK_MODEL_ADI,
        num_labels=len(etiketler),
        id2label=idden_etikete,
        label2id=etiketten_idye,
    )

    model.to(cihaz)

    egitim_dataset = MetinDataset(
        egitim_df[METIN_SUTUNU].tolist(),
        egitim_df["Etiket_ID"].tolist(),
        tokenizer,
        MAKSIMUM_TOKEN,
    )

    test_dataset = MetinDataset(
        test_df[METIN_SUTUNU].tolist(),
        test_df["Etiket_ID"].tolist(),
        tokenizer,
        MAKSIMUM_TOKEN,
    )

    egitim_yukleyici = DataLoader(
        egitim_dataset,
        batch_size=BATCH_SIZE,
        shuffle=True,
        num_workers=0,
    )

    test_yukleyici = DataLoader(
        test_dataset,
        batch_size=BATCH_SIZE,
        shuffle=False,
        num_workers=0,
    )

    optimizer = torch.optim.AdamW(
        model.parameters(),
        lr=OGRENME_ORANI,
        weight_decay=WEIGHT_DECAY,
    )

    toplam_adim = len(egitim_yukleyici) * EPOCH_SAYISI
    warmup_adimi = int(toplam_adim * WARMUP_ORANI)

    scheduler = get_linear_schedule_with_warmup(
        optimizer,
        num_warmup_steps=warmup_adimi,
        num_training_steps=toplam_adim,
    )

    sinif_agirliklari = sinif_agirliklarini_hesapla(
        egitim_df["Etiket_ID"].tolist(),
        len(etiketler),
    ).to(cihaz)

    kayip_fonksiyonu = torch.nn.CrossEntropyLoss(
        weight=sinif_agirliklari
    )

    print()
    ortak.alt_baslik("EGITIM BASLIYOR")

    en_iyi_test_kaybi = math.inf
    iyilesmeyen_epoch = 0
    epoch_kayitlari = []

    for epoch in range(1, EPOCH_SAYISI + 1):
        epoch_baslangici = time.time()
        print()
        print(f"Epoch {epoch}/{EPOCH_SAYISI}")

        egitim_kaybi, egitim_dogrulugu = bir_epoch_egit(
            model,
            egitim_yukleyici,
            optimizer,
            scheduler,
            kayip_fonksiyonu,
            cihaz,
        )

        (
            test_kaybi,
            test_gercekler,
            test_tahminler,
            test_olasiliklar,
        ) = degerlendir(
            model,
            test_yukleyici,
            kayip_fonksiyonu,
            cihaz,
        )

        top1 = top_k_dogruluk(
            test_gercekler,
            test_olasiliklar,
            1,
        )

        top3 = top_k_dogruluk(
            test_gercekler,
            test_olasiliklar,
            3,
        )

        top5 = top_k_dogruluk(
            test_gercekler,
            test_olasiliklar,
            5,
        )

        epoch_suresi = time.time() - epoch_baslangici

        print(
            f"   Eğitim kaybı : {egitim_kaybi:.4f} | "
            f"doğruluk: %{egitim_dogrulugu * 100:.2f}"
        )
        print(
            f"   Test kaybı   : {test_kaybi:.4f} | "
            f"Top-1: %{top1 * 100:.2f} | "
            f"Top-3: %{top3 * 100:.2f} | "
            f"Top-5: %{top5 * 100:.2f}"
        )
        print(f"   Süre         : {saniyeyi_yaz(epoch_suresi)}")

        epoch_kayitlari.append({
            "epoch": epoch,
            "egitim_kaybi": egitim_kaybi,
            "egitim_dogrulugu": egitim_dogrulugu,
            "test_kaybi": test_kaybi,
            "top1": top1,
            "top3": top3,
            "top5": top5,
            "sure": epoch_suresi,
        })

        if test_kaybi < en_iyi_test_kaybi:
            en_iyi_test_kaybi = test_kaybi
            iyilesmeyen_epoch = 0
            torch.save(
                model.state_dict(),
                BERTURK_EN_IYI_MODEL,
            )
            print("   [OK] En iyi model güncellendi.")
        else:
            iyilesmeyen_epoch += 1
            print(
                f"   Test kaybı iyileşmedi "
                f"({iyilesmeyen_epoch}/{ERKEN_DURDURMA_SABRI})."
            )

            if iyilesmeyen_epoch >= ERKEN_DURDURMA_SABRI:
                print("   Erken durdurma uygulandı.")
                break

    if BERTURK_EN_IYI_MODEL.exists():
        durum = torch.load(
            BERTURK_EN_IYI_MODEL,
            map_location=cihaz,
        )
        model.load_state_dict(durum)

    (
        final_test_kaybi,
        final_gercekler,
        final_tahminler,
        final_olasiliklar,
    ) = degerlendir(
        model,
        test_yukleyici,
        kayip_fonksiyonu,
        cihaz,
    )

    final_top1 = top_k_dogruluk(
        final_gercekler,
        final_olasiliklar,
        1,
    )

    final_top3 = top_k_dogruluk(
        final_gercekler,
        final_olasiliklar,
        3,
    )

    final_top5 = top_k_dogruluk(
        final_gercekler,
        final_olasiliklar,
        5,
    )

    hedef_adlari = [
        idden_etikete[indeks]
        for indeks in range(len(etiketler))
    ]

    sinif_raporu = classification_report(
        final_gercekler,
        final_tahminler,
        labels=list(range(len(etiketler))),
        target_names=hedef_adlari,
        zero_division=0,
    )

    karisiklik = confusion_matrix(
        final_gercekler,
        final_tahminler,
        labels=list(range(len(etiketler))),
    )

    BERTURK_KLASORU.mkdir(
        parents=True,
        exist_ok=True,
    )

    model.save_pretrained(BERTURK_KLASORU)
    tokenizer.save_pretrained(BERTURK_KLASORU)

    with open(
        BERTURK_ETIKET_HARITASI,
        "w",
        encoding="utf-8",
    ) as dosya:
        json.dump(
            {
                "etiketten_idye": etiketten_idye,
                "idden_etikete": {
                    str(k): v
                    for k, v in idden_etikete.items()
                },
            },
            dosya,
            ensure_ascii=False,
            indent=2,
        )

    toplam_sure = time.time() - baslangic_zamani

    rapor = [
        "BERTURK FINE-TUNING DENEY RAPORU",
        "=" * 78,
        "",
        f"Model             : {BERTURK_MODEL_ADI}",
        f"Cihaz             : {cihaz}",
        f"Metin sütunu      : {METIN_SUTUNU}",
        f"Maksimum token    : {MAKSIMUM_TOKEN}",
        f"Batch size        : {BATCH_SIZE}",
        f"Planlanan epoch   : {EPOCH_SAYISI}",
        f"Çalışan epoch     : {len(epoch_kayitlari)}",
        f"Öğrenme oranı     : {OGRENME_ORANI}",
        f"Weight decay      : {WEIGHT_DECAY}",
        f"Warmup oranı      : {WARMUP_ORANI}",
        f"Sınıf ağırlığı    : balanced",
        "",
        f"Toplam satır      : {len(df):,}",
        f"Eğitim            : {len(egitim_df):,}",
        f"Test              : {len(test_df):,}",
        f"Sınıf sayısı      : {len(etiketler):,}",
        "",
        f"Final test kaybı  : {final_test_kaybi:.4f}",
        f"Top-1 doğruluk    : %{final_top1 * 100:.2f}",
        f"Top-3 doğruluk    : %{final_top3 * 100:.2f}",
        f"Top-5 doğruluk    : %{final_top5 * 100:.2f}",
        f"Toplam süre       : {saniyeyi_yaz(toplam_sure)}",
        "",
        "EPOCH SONUÇLARI",
        "-" * 78,
    ]

    for kayit in epoch_kayitlari:
        rapor.append(
            "Epoch {epoch}: "
            "train_loss={egitim_kaybi:.4f}, "
            "train_acc=%{egitim_dogrulugu:.2f}, "
            "test_loss={test_kaybi:.4f}, "
            "top1=%{top1:.2f}, "
            "top3=%{top3:.2f}, "
            "top5=%{top5:.2f}, "
            "sure={sure}".format(
                epoch=kayit["epoch"],
                egitim_kaybi=kayit["egitim_kaybi"],
                egitim_dogrulugu=(
                    kayit["egitim_dogrulugu"] * 100
                ),
                test_kaybi=kayit["test_kaybi"],
                top1=kayit["top1"] * 100,
                top3=kayit["top3"] * 100,
                top5=kayit["top5"] * 100,
                sure=saniyeyi_yaz(kayit["sure"]),
            )
        )

    rapor.extend([
        "",
        "SINIF BAZLI RAPOR",
        "-" * 78,
        sinif_raporu,
        "",
        "KARISIKLIK MATRISI",
        "-" * 78,
        np.array2string(
            karisiklik,
            threshold=karisiklik.size,
            max_line_width=200,
        ),
    ])

    BERTURK_RAPORU.write_text(
        "\n".join(rapor),
        encoding="utf-8",
    )

    print()
    ortak.alt_baslik("FINAL SONUC")
    print(f"Top-1 doğruluk : %{final_top1 * 100:.2f}")
    print(f"Top-3 doğruluk : %{final_top3 * 100:.2f}")
    print(f"Top-5 doğruluk : %{final_top5 * 100:.2f}")
    print(f"Toplam süre    : {saniyeyi_yaz(toplam_sure)}")

    print()
    ortak.alt_baslik("KAYDEDILDI")
    print(f"Model klasörü  : {BERTURK_KLASORU}")
    print(f"En iyi ağırlık : {BERTURK_EN_IYI_MODEL}")
    print(f"Etiket haritası: {BERTURK_ETIKET_HARITASI}")
    print(f"Rapor           : {BERTURK_RAPORU}")


if __name__ == "__main__":
    main()