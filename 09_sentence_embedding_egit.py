# -*- coding: utf-8 -*-
"""
ASAMA 09 — SENTENCE TRANSFORMER EMBEDDING DENEYI
=================================================

NE YAPAR
    Temizlenmiş saha açıklamalarını Sentence Transformer ile
    anlam vektörlerine dönüştürür.

    Bu vektörler üzerinde Logistic Regression sınıflandırıcısı eğitir.

MEVCUT SISTEMI ETKILER MI?
    Hayır.

    03_model_egit.py tarafından üretilen:
        model.pkl
        vektorlestirici.pkl

    dosyalarına dokunmaz.

GIRDI
    cikti/veri_temiz.pkl

CIKTI
    cikti/sentence_embedding_model.pkl
    cikti/sentence_embedding_bilgisi.pkl
    cikti/09_sentence_embedding_raporu.txt

CALISTIRMA
    python3 09_sentence_embedding_egit.py
"""

from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sentence_transformers import SentenceTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report
from sklearn.model_selection import train_test_split

import config
import ortak


# --------------------------------------------------------------------------
# ÇIKTI DOSYALARI
# --------------------------------------------------------------------------

SENTENCE_MODEL_DOSYASI = (
    config.CIKTI_KLASORU
    / "sentence_embedding_model.pkl"
)

SENTENCE_BILGI_DOSYASI = (
    config.CIKTI_KLASORU
    / "sentence_embedding_bilgisi.pkl"
)

SENTENCE_RAPOR_DOSYASI = (
    config.CIKTI_KLASORU
    / "09_sentence_embedding_raporu.txt"
)


def metni_hazirla(deger):
    """
    Boş değerleri temizler ve metni tek satıra indirir.
    """
    if pd.isna(deger):
        return ""

    return " ".join(str(deger).split())


def top_k_dogruluk(
    gercek_etiketler,
    olasiliklar,
    siniflar,
    k,
):
    """
    Gerçek etiketin en yüksek olasılıklı ilk K tahmin
    içinde bulunma oranını hesaplar.
    """
    k = min(k, len(siniflar))

    # Her satır için en yüksek K sütunun indeksleri
    ilk_k_indeksleri = np.argsort(
        olasiliklar,
        axis=1,
    )[:, -k:]

    dogru_sayisi = 0

    for satir_no, gercek in enumerate(gercek_etiketler):
        tahminler = {
            siniflar[indeks]
            for indeks in ilk_k_indeksleri[satir_no]
        }

        if gercek in tahminler:
            dogru_sayisi += 1

    return (
        dogru_sayisi / len(gercek_etiketler)
        if len(gercek_etiketler)
        else 0.0
    )


def main():
    ortak.klasorleri_hazirla()
    ortak.baslik(
        "ASAMA 09 - SENTENCE TRANSFORMER EMBEDDING DENEYI"
    )

    # ------------------------------------------------------------------ veri
    df = ortak.nesne_yukle(config.VERI_TEMIZ).copy()

    gerekli_sutunlar = [
        "Aciklama",
        "Neden_Hasar",
    ]

    ortak.sutun_kontrol(
        df,
        gerekli_sutunlar,
        "Sentence Transformer eğitim verisi",
    )

    df = df[
        df["Aciklama"].notna()
        & df["Neden_Hasar"].notna()
    ].copy()

    df["Aciklama"] = (
        df["Aciklama"]
        .map(metni_hazirla)
    )

    df = df[
        df["Aciklama"] != ""
    ].reset_index(drop=True)

    print(f"Toplam temiz satır : {len(df):,}")
    print(
        f"Sınıf sayısı       : "
        f"{df['Neden_Hasar'].nunique():,}"
    )

    # ------------------------------------------------------------ veri bölme
    egitim_df, test_df = train_test_split(
        df,
        test_size=config.TEST_ORANI,
        random_state=config.RASTGELE_TOHUM,
        stratify=df["Neden_Hasar"],
    )

    print(f"Eğitim satırı      : {len(egitim_df):,}")
    print(f"Test satırı        : {len(test_df):,}")

    # ----------------------------------------------------- embedding modeli
    print()
    print("Sentence Transformer yükleniyor:")
    print(f"  {config.SEMANTIK_MODEL}")
    print(
        "Model daha önce indirildiyse yerel önbellekten okunur."
    )

    gomucu = SentenceTransformer(
        config.SEMANTIK_MODEL
    )

    print()
    print("Eğitim açıklamaları vektörleştiriliyor...")

    x_egitim = gomucu.encode(
        egitim_df["Aciklama"].tolist(),
        batch_size=32,
        show_progress_bar=True,
        convert_to_numpy=True,
        normalize_embeddings=True,
    )

    print("Test açıklamaları vektörleştiriliyor...")

    x_test = gomucu.encode(
        test_df["Aciklama"].tolist(),
        batch_size=32,
        show_progress_bar=True,
        convert_to_numpy=True,
        normalize_embeddings=True,
    )


    y_egitim = (
        egitim_df["Neden_Hasar"]
        .astype(str)
        .to_numpy()
    )

    y_test = (
        test_df["Neden_Hasar"]
        .astype(str)
        .to_numpy()
    )

    print()
    print(f"Embedding boyutu   : {x_egitim.shape[1]:,}")

    # ------------------------------------------------ Logistic Regression
    print()
    print("Logistic Regression eğitiliyor...")

    model = LogisticRegression(
        max_iter=max(config.MODEL_MAX_ITER, 500),
        class_weight=config.MODEL_SINIF_AGIRLIK,
        n_jobs=config.MODEL_N_JOBS,
        random_state=config.RASTGELE_TOHUM,
        solver="lbfgs",
    )

    model.fit(
        x_egitim,
        y_egitim,
    )

    # ----------------------------------------------------------- değerlendirme
    olasiliklar = model.predict_proba(x_test)
    tahminler = model.predict(x_test)
    siniflar = np.asarray(model.classes_)

    top1 = top_k_dogruluk(
        y_test,
        olasiliklar,
        siniflar,
        1,
    )

    top3 = top_k_dogruluk(
        y_test,
        olasiliklar,
        siniflar,
        3,
    )

    top5 = top_k_dogruluk(
        y_test,
        olasiliklar,
        siniflar,
        5,
    )

    sinif_raporu = classification_report(
        y_test,
        tahminler,
        zero_division=0,
    )

    # --------------------------------------------------------------- kaydet
    joblib.dump(
        model,
        SENTENCE_MODEL_DOSYASI,
    )

    bilgi = {
        "embedding_modeli": config.SEMANTIK_MODEL,
        "embedding_boyutu": int(x_egitim.shape[1]),
        "siniflar": list(model.classes_),
        "test_orani": config.TEST_ORANI,
        "rastgele_tohum": config.RASTGELE_TOHUM,
        "egitim_satiri": len(egitim_df),
        "test_satiri": len(test_df),
    }

    joblib.dump(
        bilgi,
        SENTENCE_BILGI_DOSYASI,
    )

    rapor_satirlari = [
        "SENTENCE TRANSFORMER EMBEDDING DENEY RAPORU",
        "=" * 70,
        "",
        f"Embedding modeli : {config.SEMANTIK_MODEL}",
        f"Embedding boyutu : {x_egitim.shape[1]:,}",
        "",
        f"Toplam satır     : {len(df):,}",
        f"Eğitim           : {len(egitim_df):,}",
        f"Test             : {len(test_df):,}",
        f"Sınıf sayısı     : {df['Neden_Hasar'].nunique():,}",
        "",
        f"Top-1 doğruluk   : %{top1 * 100:.2f}",
        f"Top-3 doğruluk   : %{top3 * 100:.2f}",
        f"Top-5 doğruluk   : %{top5 * 100:.2f}",
        "",
        "SINIF BAZLI RAPOR",
        "-" * 70,
        sinif_raporu,
    ]

    SENTENCE_RAPOR_DOSYASI.write_text(
        "\n".join(rapor_satirlari),
        encoding="utf-8",
    )

    print()
    print("=" * 70)
    print("SONUÇ")
    print("=" * 70)
    print(f"Top-1 doğruluk : %{top1 * 100:.2f}")
    print(f"Top-3 doğruluk : %{top3 * 100:.2f}")
    print(f"Top-5 doğruluk : %{top5 * 100:.2f}")

    print()
    print("KAYDEDİLDİ")
    print(f"Model : {SENTENCE_MODEL_DOSYASI}")
    print(f"Bilgi : {SENTENCE_BILGI_DOSYASI}")
    print(f"Rapor : {SENTENCE_RAPOR_DOSYASI}")


if __name__ == "__main__":
    main()