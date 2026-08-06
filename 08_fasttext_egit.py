# -*- coding: utf-8 -*-
"""
ASAMA 08 — FASTTEXT DENEYI
==========================

Mevcut temiz veri üzerinde FastText sınıflandırıcısını eğitir.
Mevcut Logistic/SGD modelini değiştirmez.

Girdi:
    cikti/veri_temiz.pkl

Çıktı:
    cikti/fasttext_model.bin
    cikti/fasttext_etiket_haritasi.json
    cikti/08_fasttext_raporu.txt
"""

import json
import re
from pathlib import Path

import fasttext
import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split

import config
import ortak


# FastText'in geçici eğitim ve test dosyaları
FASTTEXT_EGITIM_TXT = config.CIKTI_KLASORU / "fasttext_egitim.txt"
FASTTEXT_TEST_TXT = config.CIKTI_KLASORU / "fasttext_test.txt"

# Kalıcı deney çıktıları
FASTTEXT_MODEL = config.CIKTI_KLASORU / "fasttext_model.bin"
FASTTEXT_HARITA = config.CIKTI_KLASORU / "fasttext_etiket_haritasi.json"
FASTTEXT_RAPOR = config.CIKTI_KLASORU / "08_fasttext_raporu.txt"


def metni_tek_satir_yap(deger):
    """
    FastText her kaydı tek satır beklediği için satır sonlarını ve
    art arda gelen boşlukları temizler.
    """
    if pd.isna(deger):
        return ""

    metin = str(deger)
    metin = metin.replace("\n", " ").replace("\r", " ")
    metin = re.sub(r"\s+", " ", metin).strip()

    return metin


def etiket_haritasi_olustur(etiketler):
    """
    Neden-Hasar metinlerini güvenli FastText etiketlerine dönüştürür.

    Örnek:
        __label__SINIF_0001
        ->
        YANGIN || KABLO ARIZASI
    """
    benzersiz = sorted(set(str(x) for x in etiketler))

    koddan_etikete = {
        f"__label__SINIF_{sira:04d}": etiket
        for sira, etiket in enumerate(benzersiz, start=1)
    }

    etiketten_koda = {
        etiket: kod
        for kod, etiket in koddan_etikete.items()
    }

    return koddan_etikete, etiketten_koda


def fasttext_dosyasi_yaz(df, yol, etiketten_koda):
    """
    FastText biçimi:
        __label__SINIF_0001 açıklama metni
    """
    with open(yol, "w", encoding="utf-8") as dosya:
        for _, satir in df.iterrows():
            etiket = str(satir["Neden_Hasar"])
            metin = metni_tek_satir_yap(satir["Aciklama_Islenmis"])

            if not metin or etiket not in etiketten_koda:
                continue

            fasttext_etiketi = etiketten_koda[etiket]
            dosya.write(f"{fasttext_etiketi} {metin}\n")

def fasttext_tahmin_uyumlu(model, metin, k):
    """
    FastText 0.9.3 ile NumPy 2 arasindaki copy=False
    uyumsuzlugunu kontrollu bicimde asar.

    Normalde model.predict kullanilir. NumPy 2 kaynakli hata
    olursa, FastText'in kullandigi np.array davranisi gecici
    olarak np.asarray ile degistirilir.
    """
    try:
        return model.predict(metin, k=k)

    except ValueError as hata:
        if "Unable to avoid copy" not in str(hata):
            raise

        orijinal_array = np.array

        def array_uyumlu(
            nesne,
            dtype=None,
            copy=True,
            order="K",
            subok=False,
            ndmin=0,
            like=None,
        ):
            # FastText copy=False kullandiginda NumPy 2 hata veriyor.
            if copy is False:
                sonuc = np.asarray(
                    nesne,
                    dtype=dtype,
                    order=None if order == "K" else order,
                )

                if ndmin and sonuc.ndim < ndmin:
                    sonuc = np.array(
                        sonuc,
                        dtype=dtype,
                        copy=True,
                        order=order,
                        subok=subok,
                        ndmin=ndmin,
                    )

                return sonuc

            return orijinal_array(
                nesne,
                dtype=dtype,
                copy=copy,
                order=order,
                subok=subok,
                ndmin=ndmin,
                like=like,
            )

        np.array = array_uyumlu

        try:
            return model.predict(metin, k=k)
        finally:
            np.array = orijinal_array

def top_k_dogruluk(model, test_df, koddan_etikete, k):
    """
    Doğru etiket modelin ilk K önerisi içinde mi?
    """
    dogru = 0
    toplam = 0

    for _, satir in test_df.iterrows():
        metin = metni_tek_satir_yap(satir["Aciklama_Islenmis"])
        gercek = str(satir["Neden_Hasar"])

        if not metin:
            continue

        tahmin_kodlari, _ = fasttext_tahmin_uyumlu(
                model,
                metin,
                k,
        )

        tahminler = [
            koddan_etikete.get(kod, "")
            for kod in tahmin_kodlari
        ]

        if gercek in tahminler:
            dogru += 1

        toplam += 1

    return dogru / toplam if toplam else 0.0


def main():
    ortak.klasorleri_hazirla()
    ortak.baslik("ASAMA 08 - FASTTEXT DENEYI")

    df = ortak.nesne_yukle(config.VERI_TEMIZ).copy()

    gerekli = ["Aciklama_Islenmis", "Neden_Hasar"]
    ortak.sutun_kontrol(df, gerekli, "FastText eğitim verisi")

    df = df[
        df["Aciklama_Islenmis"].notna()
        & df["Neden_Hasar"].notna()
    ].copy()

    df["Aciklama_Islenmis"] = (
        df["Aciklama_Islenmis"].map(metni_tek_satir_yap)
    )

    df = df[df["Aciklama_Islenmis"] != ""].reset_index(drop=True)

    print(f"Toplam temiz satır : {len(df):,}")
    print(f"Sınıf sayısı       : {df['Neden_Hasar'].nunique():,}")

    koddan_etikete, etiketten_koda = etiket_haritasi_olustur(
        df["Neden_Hasar"]
    )

    # Logistic deneyindekiyle aynı bölme mantığı:
    # aynı test oranı ve aynı rastgele tohum.
    egitim_df, test_df = train_test_split(
        df,
        test_size=config.TEST_ORANI,
        random_state=config.RASTGELE_TOHUM,
        stratify=df["Neden_Hasar"],
    )

    print(f"Eğitim satırı      : {len(egitim_df):,}")
    print(f"Test satırı        : {len(test_df):,}")

    fasttext_dosyasi_yaz(
        egitim_df,
        FASTTEXT_EGITIM_TXT,
        etiketten_koda,
    )

    fasttext_dosyasi_yaz(
        test_df,
        FASTTEXT_TEST_TXT,
        etiketten_koda,
    )

    # FastText supervised sınıflandırıcı.
    model = fasttext.train_supervised(
        input=str(FASTTEXT_EGITIM_TXT),
        lr=0.5,
        epoch=40,
        wordNgrams=2,
        dim=100,
        minn=3,
        maxn=5,
        loss="softmax",
        thread=config.MODEL_N_JOBS
        if config.MODEL_N_JOBS > 0
        else 4,
        verbose=2,
    )

    model.save_model(str(FASTTEXT_MODEL))

    with open(FASTTEXT_HARITA, "w", encoding="utf-8") as dosya:
        json.dump(
            koddan_etikete,
            dosya,
            ensure_ascii=False,
            indent=2,
        )

    top1 = top_k_dogruluk(
        model,
        test_df,
        koddan_etikete,
        k=1,
    )
    top3 = top_k_dogruluk(
        model,
        test_df,
        koddan_etikete,
        k=3,
    )
    top5 = top_k_dogruluk(
        model,
        test_df,
        koddan_etikete,
        k=5,
    )

    sonuc = [
        "FASTTEXT DENEY RAPORU",
        "=" * 60,
        f"Toplam satır : {len(df):,}",
        f"Eğitim       : {len(egitim_df):,}",
        f"Test         : {len(test_df):,}",
        f"Sınıf sayısı : {df['Neden_Hasar'].nunique():,}",
        "",
        f"Top-1 doğruluk : %{top1 * 100:.2f}",
        f"Top-3 doğruluk : %{top3 * 100:.2f}",
        f"Top-5 doğruluk : %{top5 * 100:.2f}",
        "",
        "Ayarlar:",
        "lr=0.5",
        "epoch=40",
        "wordNgrams=2",
        "dim=100",
        "minn=3",
        "maxn=5",
        "loss=softmax",
    ]

    FASTTEXT_RAPOR.write_text(
        "\n".join(sonuc),
        encoding="utf-8",
    )

    print()
    print("\n".join(sonuc))
    print()
    print(f"Model kaydedildi : {FASTTEXT_MODEL}")
    print(f"Rapor kaydedildi : {FASTTEXT_RAPOR}")


if __name__ == "__main__":
    main()