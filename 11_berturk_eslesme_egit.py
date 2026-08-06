# -*- coding: utf-8 -*-
"""
ASAMA 11 — BERTURK ESLESME DOGRULAMA (CROSS-ENCODER)
=====================================================

NE YAPAR
    İki Excel dosyasını okur:

    1) veri/ai_egitim_verisi.xlsx
       Bu dosyadaki her satır doğru kabul edilir:
           Açıklama + Neden + Hasar -> Label 1

    2) veri/reddedilen_aciklama_eslesmeleri.xlsx
       Bu dosyadaki her satır reddedilmiş kabul edilir:
           Açıklama + Neden + Hasar -> Label 0

    BERTurk'a iki metni birlikte verir:

        Metin 1:
            saha açıklaması

        Metin 2:
            aday neden ve aday hasar

    Model şu soruyu öğrenir:
        "Bu açıklama ile bu neden-hasar adayı uyumlu mu?"

MEVCUT SISTEMI ETKILER MI?
    Hayır.

    10_berturk_egit.py tarafından üretilen modelin üzerine yazmaz.
    Ayrı model ve rapor üretir.

GIRDI
    veri/ai_egitim_verisi.xlsx
    veri/reddedilen_aciklama_eslesmeleri.xlsx

CIKTI
    cikti/berturk_eslesme_modeli/
    cikti/11_berturk_eslesme_en_iyi_model.pt
    cikti/11_berturk_eslesme_raporu.txt
    cikti/11_berturk_eslesme_test_tahminleri.xlsx
    cikti/11_berturk_eslesme_veri_ozeti.xlsx

CALISTIRMA
    python3 11_berturk_eslesme_egit.py

NOT
    Label sütununu Excel dosyalarına elle eklemeniz gerekmez.
    Script doğru dosyaya otomatik 1, reddedilen dosyaya otomatik 0 verir.
"""

import json
import math
import random
import re
import time
import unicodedata
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import GroupShuffleSplit
from torch.utils.data import DataLoader, Dataset
from transformers import (
    AutoModelForSequenceClassification,
    AutoTokenizer,
    get_linear_schedule_with_warmup,
)

import config
import ortak


# ==========================================================================
# DOSYALAR VE AYARLAR
# ==========================================================================

DOGRU_DOSYA = config.VERI_KLASORU / "ai_egitim_verisi.xlsx"
REDDEDILEN_DOSYA = (
    config.VERI_KLASORU / "reddedilen_aciklama_eslesmeleri.xlsx"
)

BERTURK_MODEL_ADI = "dbmdz/bert-base-turkish-cased"

MAKSIMUM_TOKEN = 192
BATCH_SIZE = 8
EPOCH_SAYISI = 4
OGRENME_ORANI = 2e-5
WEIGHT_DECAY = 0.01
WARMUP_ORANI = 0.10
GRADIENT_CLIP = 1.0
ERKEN_DURDURMA_SABRI = 2

MODEL_KLASORU = config.CIKTI_KLASORU / "berturk_eslesme_modeli"
EN_IYI_MODEL = (
    config.CIKTI_KLASORU / "11_berturk_eslesme_en_iyi_model.pt"
)
RAPOR_DOSYASI = (
    config.CIKTI_KLASORU / "11_berturk_eslesme_raporu.txt"
)
TEST_TAHMINLERI_DOSYASI = (
    config.CIKTI_KLASORU / "11_berturk_eslesme_test_tahminleri.xlsx"
)
VERI_OZETI_DOSYASI = (
    config.CIKTI_KLASORU / "11_berturk_eslesme_veri_ozeti.xlsx"
)


# ==========================================================================
# GENEL YARDIMCILAR
# ==========================================================================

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


def saniyeyi_yaz(saniye):
    saniye = max(0, int(saniye))
    dakika, saniye = divmod(saniye, 60)
    saat, dakika = divmod(dakika, 60)

    if saat:
        return f"{saat} sa {dakika} dk {saniye} sn"

    if dakika:
        return f"{dakika} dk {saniye} sn"

    return f"{saniye} sn"


def metni_hazirla(deger):
    """
    BERT doğal metni okuyacağı için ağır temizlik yapmaz.
    Yalnızca satır sonlarını ve fazla boşlukları düzenler.
    """
    if pd.isna(deger):
        return ""

    metin = str(deger)
    metin = metin.replace("\n", " ").replace("\r", " ")
    metin = re.sub(r"\s+", " ", metin).strip()

    return metin


def sutun_anahtari(sutun):
    """
    Sütun adlarını büyük/küçük harf ve Türkçe karakter farklarından
    bağımsız karşılaştırmak için sadeleştirir.
    """
    metin = str(sutun).strip().casefold()
    metin = unicodedata.normalize("NFKD", metin)
    metin = "".join(
        karakter
        for karakter in metin
        if not unicodedata.combining(karakter)
    )
    metin = re.sub(r"[^a-z0-9]+", "", metin)

    return metin


def sutun_bul(df, adaylar, dosya_adi):
    """
    Verilen olası sütun adlarından dosyada bulunan gerçek sütunu döndürür.
    """
    harita = {
        sutun_anahtari(sutun): sutun
        for sutun in df.columns
    }

    for aday in adaylar:
        anahtar = sutun_anahtari(aday)

        if anahtar in harita:
            return harita[anahtar]

    raise KeyError(
        f"\n{dosya_adi} içinde beklenen sütun bulunamadı.\n"
        f"Aranan adlardan biri: {adaylar}\n"
        f"Mevcut sütunlar: {df.columns.tolist()}"
    )


def aday_metni_olustur(neden, hasar):
    """
    BERT'e verilecek ikinci metni doğal ve açık biçimde oluşturur.
    """
    neden = metni_hazirla(neden)
    hasar = metni_hazirla(hasar)

    return f"Aday neden: {neden}. Aday hasar: {hasar}."


def grup_anahtari_olustur(aciklama):
    """
    Aynı veya çok benzer yazılmış açıklamaların eğitim ve test
    tarafına bölünmesini engellemek için grup anahtarı oluşturur.
    """
    metin = metni_hazirla(aciklama).casefold()
    metin = unicodedata.normalize("NFKD", metin)
    metin = "".join(
        karakter
        for karakter in metin
        if not unicodedata.combining(karakter)
    )
    metin = re.sub(r"[^a-z0-9]+", " ", metin)
    metin = re.sub(r"\s+", " ", metin).strip()

    return metin


# ==========================================================================
# VERI HAZIRLAMA
# ==========================================================================

def dosyayi_standartlastir(yol, label, kaynak_adi):
    """
    Doğru veya reddedilen Excel dosyasını aynı şemaya dönüştürür.
    """
    if not yol.exists():
        raise FileNotFoundError(
            f"\nDosya bulunamadı: {yol}\n"
            f"Dosyanın 'veri' klasöründe olduğundan emin olun."
        )

    ham = pd.read_excel(yol)

    aciklama_sutunu = sutun_bul(
        ham,
        ["Açıklama", "Aciklama"],
        kaynak_adi,
    )

    neden_sutunu = sutun_bul(
        ham,
        ["NEDEN", "Neden"],
        kaynak_adi,
    )

    hasar_sutunu = sutun_bul(
        ham,
        ["HASAR", "Hasar"],
        kaynak_adi,
    )

    sonuc = pd.DataFrame({
        "Aciklama": ham[aciklama_sutunu].map(metni_hazirla),
        "Neden": ham[neden_sutunu].map(metni_hazirla),
        "Hasar": ham[hasar_sutunu].map(metni_hazirla),
        "Label": int(label),
        "Kaynak": kaynak_adi,
    })

    # Doğru dosyada varsa izleme amacıyla diğer sütunları da taşı.
    for hedef, adaylar in {
        "Siparis_No": ["Sipariş No", "Siparis No"],
        "Katalog_Turu": ["Katalog türü", "Katalog Turu"],
        "Kod_Aciklamasi": ["Kod açıklaması", "Kod Aciklamasi"],
    }.items():
        try:
            kaynak_sutun = sutun_bul(
                ham,
                adaylar,
                kaynak_adi,
            )
            sonuc[hedef] = ham[kaynak_sutun].map(metni_hazirla)
        except KeyError:
            sonuc[hedef] = ""

    sonuc["Aday_Metni"] = [
        aday_metni_olustur(neden, hasar)
        for neden, hasar in zip(
            sonuc["Neden"],
            sonuc["Hasar"],
        )
    ]

    sonuc["Grup_Anahtari"] = (
        sonuc["Aciklama"]
        .map(grup_anahtari_olustur)
    )

    onceki = len(sonuc)

    sonuc = sonuc[
        (sonuc["Aciklama"] != "")
        & (sonuc["Neden"] != "")
        & (sonuc["Hasar"] != "")
        & (sonuc["Grup_Anahtari"] != "")
    ].copy()

    bos_atilan = onceki - len(sonuc)

    return sonuc.reset_index(drop=True), bos_atilan


def cakisan_kayitlari_temizle(df):
    """
    Aynı açıklama + aynı neden + aynı hasar hem doğru hem reddedilen
    olarak bulunuyorsa bu kayıt çelişkilidir.

    Bu çiftleri iki taraftan da eğitimden çıkarır ve ayrıca raporlar.
    """
    df = df.copy()

    df["Eslesme_Anahtari"] = (
        df["Grup_Anahtari"]
        + " || "
        + df["Neden"].str.casefold()
        + " || "
        + df["Hasar"].str.casefold()
    )

    label_sayisi = (
        df.groupby("Eslesme_Anahtari")["Label"]
        .nunique()
    )

    celiskili_anahtarlar = set(
        label_sayisi[label_sayisi > 1].index
    )

    if celiskili_anahtarlar:
        celiskili = df[
            df["Eslesme_Anahtari"].isin(celiskili_anahtarlar)
        ].copy()

        temiz = df[
            ~df["Eslesme_Anahtari"].isin(celiskili_anahtarlar)
        ].copy()
    else:
        celiskili = df.iloc[0:0].copy()
        temiz = df.copy()

    # Aynı label içindeki birebir tekrarları kaldır.
    tekillik = [
        "Eslesme_Anahtari",
        "Label",
    ]

    onceki = len(temiz)

    temiz = (
        temiz
        .drop_duplicates(subset=tekillik)
        .reset_index(drop=True)
    )

    tekrar_atilan = onceki - len(temiz)

    return temiz, celiskili, tekrar_atilan


def grup_bazli_bol(df, test_orani, tohum):
    """
    Aynı açıklamanın eğitim ve testte birlikte bulunmasını önlemek için
    GroupShuffleSplit kullanır.
    """
    ayirici = GroupShuffleSplit(
        n_splits=1,
        test_size=test_orani,
        random_state=tohum,
    )

    egitim_indeksleri, test_indeksleri = next(
        ayirici.split(
            df,
            y=df["Label"],
            groups=df["Grup_Anahtari"],
        )
    )

    egitim_df = df.iloc[egitim_indeksleri].reset_index(drop=True)
    test_df = df.iloc[test_indeksleri].reset_index(drop=True)

    # Güvenlik kontrolü
    ortak_gruplar = (
        set(egitim_df["Grup_Anahtari"])
        & set(test_df["Grup_Anahtari"])
    )

    if ortak_gruplar:
        raise RuntimeError(
            "Aynı açıklamalar eğitim ve test tarafında birlikte bulundu."
        )

    # Her iki tarafta da 0 ve 1 olmalı.
    if egitim_df["Label"].nunique() < 2:
        raise RuntimeError(
            "Eğitim bölümünde iki label da bulunmuyor."
        )

    if test_df["Label"].nunique() < 2:
        raise RuntimeError(
            "Test bölümünde iki label da bulunmuyor."
        )

    return egitim_df, test_df


# ==========================================================================
# PYTORCH DATASET
# ==========================================================================

class EslesmeDataset(Dataset):
    """
    Açıklama ile aday neden-hasar metnini BERT'e iki ayrı sequence
    olarak verir. BERT bu iki metni birlikte okur.
    """

    def __init__(
        self,
        aciklamalar,
        aday_metinleri,
        etiketler,
        tokenizer,
        maksimum_token,
    ):
        self.aciklamalar = list(aciklamalar)
        self.aday_metinleri = list(aday_metinleri)
        self.etiketler = list(etiketler)
        self.tokenizer = tokenizer
        self.maksimum_token = maksimum_token

    def __len__(self):
        return len(self.aciklamalar)

    def __getitem__(self, indeks):
        kodlama = self.tokenizer(
            self.aciklamalar[indeks],
            self.aday_metinleri[indeks],
            add_special_tokens=True,
            max_length=self.maksimum_token,
            padding="max_length",
            truncation=True,
            return_attention_mask=True,
            return_token_type_ids=True,
            return_tensors="pt",
        )

        veri = {
            "input_ids": kodlama["input_ids"].squeeze(0),
            "attention_mask": kodlama["attention_mask"].squeeze(0),
            "labels": torch.tensor(
                int(self.etiketler[indeks]),
                dtype=torch.long,
            ),
        }

        # Bazı tokenizer'lar token_type_ids üretmeyebilir.
        if "token_type_ids" in kodlama:
            veri["token_type_ids"] = (
                kodlama["token_type_ids"].squeeze(0)
            )

        return veri


# ==========================================================================
# MODEL EGITIMI VE DEGERLENDIRME
# ==========================================================================

def batch_model_ciktisi(model, batch, cihaz):
    model_girdileri = {
        "input_ids": batch["input_ids"].to(cihaz),
        "attention_mask": batch["attention_mask"].to(cihaz),
    }

    if "token_type_ids" in batch:
        model_girdileri["token_type_ids"] = (
            batch["token_type_ids"].to(cihaz)
        )

    labels = batch["labels"].to(cihaz)

    cikti = model(**model_girdileri)

    return cikti.logits, labels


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
    tum_gercekler = []
    tum_tahminler = []

    for adim, batch in enumerate(veri_yukleyici, start=1):
        optimizer.zero_grad(set_to_none=True)

        logits, labels = batch_model_ciktisi(
            model,
            batch,
            cihaz,
        )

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

        tum_gercekler.extend(
            labels.detach().cpu().numpy().tolist()
        )
        tum_tahminler.extend(
            tahminler.detach().cpu().numpy().tolist()
        )

        if adim % 20 == 0 or adim == len(veri_yukleyici):
            print(
                f"      Batch {adim:>4}/{len(veri_yukleyici):<4} "
                f"kayip={kayip.item():.4f}"
            )

    ortalama_kayip = (
        toplam_kayip / len(veri_yukleyici)
        if len(veri_yukleyici)
        else 0.0
    )

    f1 = f1_score(
        tum_gercekler,
        tum_tahminler,
        zero_division=0,
    )

    dogruluk = accuracy_score(
        tum_gercekler,
        tum_tahminler,
    )

    return ortalama_kayip, dogruluk, f1


@torch.no_grad()
def degerlendir(
    model,
    veri_yukleyici,
    kayip_fonksiyonu,
    cihaz,
):
    model.eval()

    toplam_kayip = 0.0
    tum_gercekler = []
    tum_tahminler = []
    tum_pozitif_olasiliklar = []

    for batch in veri_yukleyici:
        logits, labels = batch_model_ciktisi(
            model,
            batch,
            cihaz,
        )

        kayip = kayip_fonksiyonu(logits, labels)
        olasiliklar = torch.softmax(logits, dim=1)
        tahminler = torch.argmax(olasiliklar, dim=1)

        toplam_kayip += float(kayip.item())

        tum_gercekler.extend(
            labels.detach().cpu().numpy().tolist()
        )
        tum_tahminler.extend(
            tahminler.detach().cpu().numpy().tolist()
        )
        tum_pozitif_olasiliklar.extend(
            olasiliklar[:, 1]
            .detach()
            .cpu()
            .numpy()
            .tolist()
        )

    ortalama_kayip = (
        toplam_kayip / len(veri_yukleyici)
        if len(veri_yukleyici)
        else 0.0
    )

    return (
        ortalama_kayip,
        np.asarray(tum_gercekler, dtype=np.int64),
        np.asarray(tum_tahminler, dtype=np.int64),
        np.asarray(tum_pozitif_olasiliklar, dtype=np.float64),
    )


def metrikleri_hesapla(
    gercekler,
    tahminler,
    pozitif_olasiliklar,
):
    sonuc = {
        "accuracy": accuracy_score(gercekler, tahminler),
        "precision": precision_score(
            gercekler,
            tahminler,
            zero_division=0,
        ),
        "recall": recall_score(
            gercekler,
            tahminler,
            zero_division=0,
        ),
        "f1": f1_score(
            gercekler,
            tahminler,
            zero_division=0,
        ),
    }

    try:
        sonuc["roc_auc"] = roc_auc_score(
            gercekler,
            pozitif_olasiliklar,
        )
    except ValueError:
        sonuc["roc_auc"] = float("nan")

    return sonuc


def sinif_agirliklarini_hesapla(etiketler):
    """
    Pozitif ve negatif sınıf sayılarını dengelemek için CrossEntropyLoss
    ağırlıklarını hesaplar.
    """
    sayim = Counter(int(x) for x in etiketler)
    toplam = len(etiketler)
    sinif_sayisi = 2

    agirliklar = [
        toplam / (sinif_sayisi * max(sayim.get(sinif_id, 0), 1))
        for sinif_id in range(sinif_sayisi)
    ]

    return torch.tensor(
        agirliklar,
        dtype=torch.float32,
    )


# ==========================================================================
# ANA AKIS
# ==========================================================================

def main():
    baslangic = time.time()

    ortak.klasorleri_hazirla()
    rastgeleligi_sabitle(config.RASTGELE_TOHUM)

    ortak.baslik(
        "ASAMA 11 - BERTURK ESLESME DOGRULAMA"
    )

    cihaz = cihaz_sec()

    print(f"Model              : {BERTURK_MODEL_ADI}")
    print(f"Cihaz              : {cihaz}")
    print(f"Maksimum token     : {MAKSIMUM_TOKEN}")
    print(f"Batch size         : {BATCH_SIZE}")
    print(f"Epoch              : {EPOCH_SAYISI}")
    print()

    # -------------------------------------------------------- dosyaları oku
    dogru_df, dogru_bos = dosyayi_standartlastir(
        DOGRU_DOSYA,
        label=1,
        kaynak_adi="DOGRU",
    )

    red_df, red_bos = dosyayi_standartlastir(
        REDDEDILEN_DOSYA,
        label=0,
        kaynak_adi="REDDEDILEN",
    )

    print(f"Doğru ham kayıt    : {len(dogru_df) + dogru_bos:,}")
    print(f"Doğru kullanılabilir: {len(dogru_df):,}")
    print(f"Reddedilen ham     : {len(red_df) + red_bos:,}")
    print(f"Red kullanılabilir : {len(red_df):,}")

    birlesik = pd.concat(
        [dogru_df, red_df],
        ignore_index=True,
    )

    (
        temiz,
        celiskili,
        tekrar_atilan,
    ) = cakisan_kayitlari_temizle(birlesik)

    print(f"Birebir tekrar atıldı : {tekrar_atilan:,}")
    print(f"Çelişkili kayıt       : {len(celiskili):,}")
    print(f"Final kayıt            : {len(temiz):,}")
    print(
        "Label dağılımı        : "
        + str(temiz["Label"].value_counts().sort_index().to_dict())
    )

    if len(temiz) == 0:
        raise RuntimeError(
            "Temizleme sonrasında kullanılabilir kayıt kalmadı."
        )

    # ----------------------------------------------------- veri özetini yaz
    ozet = temiz[
        [
            "Aciklama",
            "Neden",
            "Hasar",
            "Aday_Metni",
            "Label",
            "Kaynak",
            "Siparis_No",
            "Katalog_Turu",
            "Kod_Aciklamasi",
        ]
    ].copy()

    with pd.ExcelWriter(
        VERI_OZETI_DOSYASI,
        engine="openpyxl",
    ) as yazici:
        ozet.to_excel(
            yazici,
            sheet_name="Egitim_Verisi",
            index=False,
        )

        if not celiskili.empty:
            celiskili.to_excel(
                yazici,
                sheet_name="Celiskili_Kayitlar",
                index=False,
            )

    # --------------------------------------------------------- train / test
    egitim_df, test_df = grup_bazli_bol(
        temiz,
        test_orani=config.TEST_ORANI,
        tohum=config.RASTGELE_TOHUM,
    )

    print()
    print(f"Eğitim satırı      : {len(egitim_df):,}")
    print(
        "Eğitim label       : "
        + str(
            egitim_df["Label"]
            .value_counts()
            .sort_index()
            .to_dict()
        )
    )
    print(f"Test satırı        : {len(test_df):,}")
    print(
        "Test label         : "
        + str(
            test_df["Label"]
            .value_counts()
            .sort_index()
            .to_dict()
        )
    )

    # ---------------------------------------------------- tokenizer ve model
    print()
    print("Tokenizer yükleniyor...")

    tokenizer = AutoTokenizer.from_pretrained(
        BERTURK_MODEL_ADI,
        use_fast=True,
    )

    print("BERTurk ikili sınıflandırma modeli yükleniyor...")

    model = AutoModelForSequenceClassification.from_pretrained(
        BERTURK_MODEL_ADI,
        num_labels=2,
        id2label={
            0: "REDDEDILEN",
            1: "UYUMLU",
        },
        label2id={
            "REDDEDILEN": 0,
            "UYUMLU": 1,
        },
    )

    model.to(cihaz)

    # ------------------------------------------------------------ datasetler
    egitim_dataset = EslesmeDataset(
        aciklamalar=egitim_df["Aciklama"].tolist(),
        aday_metinleri=egitim_df["Aday_Metni"].tolist(),
        etiketler=egitim_df["Label"].tolist(),
        tokenizer=tokenizer,
        maksimum_token=MAKSIMUM_TOKEN,
    )

    test_dataset = EslesmeDataset(
        aciklamalar=test_df["Aciklama"].tolist(),
        aday_metinleri=test_df["Aday_Metni"].tolist(),
        etiketler=test_df["Label"].tolist(),
        tokenizer=tokenizer,
        maksimum_token=MAKSIMUM_TOKEN,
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

    # --------------------------------------------------------- optimizasyon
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
        egitim_df["Label"].tolist()
    ).to(cihaz)

    kayip_fonksiyonu = torch.nn.CrossEntropyLoss(
        weight=sinif_agirliklari
    )

    # -------------------------------------------------------------- eğitim
    print()
    ortak.alt_baslik("EGITIM BASLIYOR")

    en_iyi_f1 = -1.0
    en_iyi_test_kaybi = math.inf
    iyilesmeyen_epoch = 0
    epoch_kayitlari = []

    for epoch in range(1, EPOCH_SAYISI + 1):
        epoch_baslangici = time.time()

        print()
        print(f"Epoch {epoch}/{EPOCH_SAYISI}")

        (
            egitim_kaybi,
            egitim_dogrulugu,
            egitim_f1,
        ) = bir_epoch_egit(
            model=model,
            veri_yukleyici=egitim_yukleyici,
            optimizer=optimizer,
            scheduler=scheduler,
            kayip_fonksiyonu=kayip_fonksiyonu,
            cihaz=cihaz,
        )

        (
            test_kaybi,
            test_gercekler,
            test_tahminler,
            test_olasiliklar,
        ) = degerlendir(
            model=model,
            veri_yukleyici=test_yukleyici,
            kayip_fonksiyonu=kayip_fonksiyonu,
            cihaz=cihaz,
        )

        metrikler = metrikleri_hesapla(
            test_gercekler,
            test_tahminler,
            test_olasiliklar,
        )

        epoch_suresi = time.time() - epoch_baslangici

        print(
            f"   Eğitim kaybı : {egitim_kaybi:.4f} | "
            f"accuracy: %{egitim_dogrulugu * 100:.2f} | "
            f"F1: %{egitim_f1 * 100:.2f}"
        )
        print(
            f"   Test kaybı   : {test_kaybi:.4f} | "
            f"accuracy: %{metrikler['accuracy'] * 100:.2f} | "
            f"precision: %{metrikler['precision'] * 100:.2f} | "
            f"recall: %{metrikler['recall'] * 100:.2f} | "
            f"F1: %{metrikler['f1'] * 100:.2f}"
        )
        print(f"   Süre         : {saniyeyi_yaz(epoch_suresi)}")

        epoch_kayitlari.append({
            "epoch": epoch,
            "egitim_kaybi": egitim_kaybi,
            "egitim_accuracy": egitim_dogrulugu,
            "egitim_f1": egitim_f1,
            "test_kaybi": test_kaybi,
            **metrikler,
            "sure": epoch_suresi,
        })

        daha_iyi = (
            metrikler["f1"] > en_iyi_f1
            or (
                math.isclose(metrikler["f1"], en_iyi_f1)
                and test_kaybi < en_iyi_test_kaybi
            )
        )

        if daha_iyi:
            en_iyi_f1 = metrikler["f1"]
            en_iyi_test_kaybi = test_kaybi
            iyilesmeyen_epoch = 0

            torch.save(
                model.state_dict(),
                EN_IYI_MODEL,
            )

            print("   [OK] En iyi model güncellendi.")

        else:
            iyilesmeyen_epoch += 1

            print(
                f"   F1 iyileşmedi "
                f"({iyilesmeyen_epoch}/{ERKEN_DURDURMA_SABRI})."
            )

            if iyilesmeyen_epoch >= ERKEN_DURDURMA_SABRI:
                print("   Erken durdurma uygulandı.")
                break

    # ------------------------------------------------------ en iyi modeli yükle
    if EN_IYI_MODEL.exists():
        durum = torch.load(
            EN_IYI_MODEL,
            map_location=cihaz,
        )
        model.load_state_dict(durum)

    # ----------------------------------------------------- final değerlendirme
    (
        final_test_kaybi,
        final_gercekler,
        final_tahminler,
        final_olasiliklar,
    ) = degerlendir(
        model=model,
        veri_yukleyici=test_yukleyici,
        kayip_fonksiyonu=kayip_fonksiyonu,
        cihaz=cihaz,
    )

    final_metrikler = metrikleri_hesapla(
        final_gercekler,
        final_tahminler,
        final_olasiliklar,
    )

    final_rapor = classification_report(
        final_gercekler,
        final_tahminler,
        target_names=[
            "REDDEDILEN",
            "UYUMLU",
        ],
        zero_division=0,
    )

    final_karisiklik = confusion_matrix(
        final_gercekler,
        final_tahminler,
        labels=[0, 1],
    )

    # --------------------------------------------------- test tahminleri yaz
    test_sonuc = test_df.copy()
    test_sonuc["Gercek_Label"] = final_gercekler
    test_sonuc["Tahmin_Label"] = final_tahminler
    test_sonuc["Uyum_Olasiligi"] = final_olasiliklar
    test_sonuc["Dogru_Tahmin"] = (
        test_sonuc["Gercek_Label"]
        == test_sonuc["Tahmin_Label"]
    )

    test_sonuc[
        [
            "Aciklama",
            "Neden",
            "Hasar",
            "Gercek_Label",
            "Tahmin_Label",
            "Uyum_Olasiligi",
            "Dogru_Tahmin",
            "Kaynak",
        ]
    ].to_excel(
        TEST_TAHMINLERI_DOSYASI,
        index=False,
    )

    # --------------------------------------------------------------- kaydet
    MODEL_KLASORU.mkdir(
        parents=True,
        exist_ok=True,
    )

    model.save_pretrained(MODEL_KLASORU)
    tokenizer.save_pretrained(MODEL_KLASORU)

    toplam_sure = time.time() - baslangic

    rapor = [
        "BERTURK ESLESME DOGRULAMA RAPORU",
        "=" * 80,
        "",
        f"Model                  : {BERTURK_MODEL_ADI}",
        f"Cihaz                  : {cihaz}",
        f"Maksimum token         : {MAKSIMUM_TOKEN}",
        f"Batch size             : {BATCH_SIZE}",
        f"Planlanan epoch        : {EPOCH_SAYISI}",
        f"Çalışan epoch          : {len(epoch_kayitlari)}",
        f"Öğrenme oranı          : {OGRENME_ORANI}",
        f"Sınıf ağırlığı         : balanced",
        "",
        f"Doğru kullanılabilir   : {len(dogru_df):,}",
        f"Red kullanılabilir     : {len(red_df):,}",
        f"Tekrar atılan          : {tekrar_atilan:,}",
        f"Çelişkili atılan       : {len(celiskili):,}",
        f"Final toplam           : {len(temiz):,}",
        f"Eğitim                  : {len(egitim_df):,}",
        f"Test                    : {len(test_df):,}",
        "",
        f"Final test kaybı       : {final_test_kaybi:.4f}",
        f"Accuracy               : %{final_metrikler['accuracy'] * 100:.2f}",
        f"Precision (uyumlu)     : %{final_metrikler['precision'] * 100:.2f}",
        f"Recall (uyumlu)        : %{final_metrikler['recall'] * 100:.2f}",
        f"F1 (uyumlu)            : %{final_metrikler['f1'] * 100:.2f}",
        f"ROC-AUC                 : %{final_metrikler['roc_auc'] * 100:.2f}",
        f"Toplam süre            : {saniyeyi_yaz(toplam_sure)}",
        "",
        "EPOCH SONUÇLARI",
        "-" * 80,
    ]

    for kayit in epoch_kayitlari:
        rapor.append(
            "Epoch {epoch}: "
            "train_loss={train_loss:.4f}, "
            "train_acc=%{train_acc:.2f}, "
            "train_f1=%{train_f1:.2f}, "
            "test_loss={test_loss:.4f}, "
            "accuracy=%{accuracy:.2f}, "
            "precision=%{precision:.2f}, "
            "recall=%{recall:.2f}, "
            "f1=%{f1:.2f}, "
            "roc_auc=%{roc_auc:.2f}, "
            "sure={sure}".format(
                epoch=kayit["epoch"],
                train_loss=kayit["egitim_kaybi"],
                train_acc=kayit["egitim_accuracy"] * 100,
                train_f1=kayit["egitim_f1"] * 100,
                test_loss=kayit["test_kaybi"],
                accuracy=kayit["accuracy"] * 100,
                precision=kayit["precision"] * 100,
                recall=kayit["recall"] * 100,
                f1=kayit["f1"] * 100,
                roc_auc=kayit["roc_auc"] * 100,
                sure=saniyeyi_yaz(kayit["sure"]),
            )
        )

    rapor.extend([
        "",
        "SINIF BAZLI RAPOR",
        "-" * 80,
        final_rapor,
        "",
        "KARISIKLIK MATRISI",
        "-" * 80,
        "Satırlar gerçek, sütunlar tahmin:",
        "            REDDEDILEN  UYUMLU",
        f"REDDEDILEN  {final_karisiklik[0, 0]:>10}  {final_karisiklik[0, 1]:>6}",
        f"UYUMLU      {final_karisiklik[1, 0]:>10}  {final_karisiklik[1, 1]:>6}",
    ])

    RAPOR_DOSYASI.write_text(
        "\n".join(rapor),
        encoding="utf-8",
    )

    # -------------------------------------------------------------- sonuç
    print()
    ortak.alt_baslik("FINAL SONUC")

    print(
        f"Accuracy           : "
        f"%{final_metrikler['accuracy'] * 100:.2f}"
    )
    print(
        f"Precision (uyumlu) : "
        f"%{final_metrikler['precision'] * 100:.2f}"
    )
    print(
        f"Recall (uyumlu)    : "
        f"%{final_metrikler['recall'] * 100:.2f}"
    )
    print(
        f"F1 (uyumlu)        : "
        f"%{final_metrikler['f1'] * 100:.2f}"
    )
    print(
        f"ROC-AUC             : "
        f"%{final_metrikler['roc_auc'] * 100:.2f}"
    )
    print(f"Toplam süre        : {saniyeyi_yaz(toplam_sure)}")

    print()
    ortak.alt_baslik("KAYDEDILDI")

    print(f"Model klasörü      : {MODEL_KLASORU}")
    print(f"En iyi ağırlık     : {EN_IYI_MODEL}")
    print(f"Rapor              : {RAPOR_DOSYASI}")
    print(f"Test tahminleri    : {TEST_TAHMINLERI_DOSYASI}")
    print(f"Veri özeti         : {VERI_OZETI_DOSYASI}")


if __name__ == "__main__":
    main()