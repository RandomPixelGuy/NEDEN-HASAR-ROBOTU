# -*- coding: utf-8 -*-
"""
ASAMA 09 — FASTTEXT URETIM MODELI
=================================

NE YAPAR
    Arayuzun kullanacagi fastText modelini egitir ve diske kaydeder.
    08 karsilastirma icindi; bu, gercek urun modelidir.

IKI ASAMALI EGITIM
    1. Once egitim/test bolmesiyle egitip DURUST metrikleri raporlar
       (03 ile ayni bolme, ayni metrikler - karsilastirilabilir olsun diye)
    2. Sonra TUM veriyle yeniden egitip urun modelini kaydeder

    Ikinci adim onemli: urunde test seti tutmanin anlami yok, elinizdeki
    her satir modele katki saglamali. Ama metrikleri o modelden okumak
    yaniltici olurdu, o yuzden olcum birinci modelden geliyor.

CIKTILAR
    cikti/fasttext_model.bin        urun modeli (fastText kendi bicimi)
    cikti/fasttext_etiketler.pkl    kod -> "NEDEN || HASAR" haritasi
    cikti/09_fasttext_raporu.txt

KATALOG KISITI
    fastText de etiketlerini yalnizca egitimde gordugu kumeden secer.
    Script bunu dogrular ve raporlar - tipki 03'teki gibi.

CALISTIRMA
    python 09_fasttext_egit.py
"""

import os
import re
import tempfile
from pathlib import Path

import numpy as np
from sklearn.model_selection import train_test_split

import config
import ortak

ortak.konsolu_hazirla()

_TEMIZ = re.compile(r"[\n\r\t]+")


def egitim_dosyasi_yaz(metinler, etiketler, harita, yol):
    """fastText bicimi: __label__<kod> <metin>"""
    with open(yol, "w", encoding="utf-8") as f:
        for metin, etiket in zip(metinler, etiketler):
            if etiket not in harita:
                harita[etiket] = f"k{len(harita):05d}"
            temiz = _TEMIZ.sub(" ", str(metin)).strip()
            f.write(f"__label__{harita[etiket]} {temiz}\n")
    return yol


def model_egit(fasttext, dosya):
    return fasttext.train_supervised(
        input=str(dosya),
        epoch=config.FASTTEXT_EPOCH,
        lr=config.FASTTEXT_LR,
        wordNgrams=config.FASTTEXT_WORD_NGRAM,
        minn=config.FASTTEXT_MINN,
        maxn=config.FASTTEXT_MAXN,
        dim=config.FASTTEXT_DIM,
        loss=config.FASTTEXT_LOSS,
        minCount=config.FASTTEXT_MIN_COUNT,
        # Acikca veriliyor: fastText varsayilan 12 is parcacigi kullanir ve
        # bu sayi cekirdek sayisindan fazlaysa bazi ortamlarda cokuyor.
        thread=(config.FASTTEXT_THREAD or max(1, os.cpu_count() or 1)),
        verbose=1,
        seed=config.RASTGELE_TOHUM,
    )


def main():
    rapor = []

    def yaz(satir=""):
        print(satir)
        rapor.append(satir)

    ortak.baslik("ASAMA 09 - FASTTEXT URETIM MODELI")

    try:
        import fasttext
    except ImportError:
        print("[!] fasttext kurulu degil.")
        print("    pip install fasttext-wheel")
        print("\nMevcut sistem etkilenmedi.")
        return

    df = ortak.tablo_oku(config.VERI_TEMIZ)
    X = np.asarray(df["Aciklama_Islenmis"].astype(str), dtype=object)
    y = np.asarray(df["Neden_Hasar"].astype(str), dtype=object)
    yaz(f"Veri: {len(df):,} satir, {len(set(y))} sinif")

    gecici = Path(tempfile.mkdtemp())

    # =============================================== 1) OLCUM MODELI
    ortak.alt_baslik("1/2 - OLCUM MODELI (egitim/test bolmesiyle)")
    try:
        X_egitim, X_test, y_egitim, y_test = train_test_split(
            X, y, test_size=config.TEST_ORANI,
            random_state=config.RASTGELE_TOHUM, stratify=y)
        yaz("Bolme: 03 ile birebir ayni (tabakali, ayni tohum)")
    except ValueError:
        X_egitim, X_test, y_egitim, y_test = train_test_split(
            X, y, test_size=config.TEST_ORANI,
            random_state=config.RASTGELE_TOHUM)
        yaz("[!] Tabakali bolme yapilamadi, duz bolundu.")

    harita_olcum = {}
    dosya = egitim_dosyasi_yaz(X_egitim, y_egitim, harita_olcum,
                               gecici / "olcum.txt")
    olcum_modeli = model_egit(fasttext, dosya)
    kod_to_etiket = {k: e for e, k in harita_olcum.items()}

    en_buyuk_k = max(config.TOP_K_LISTESI)
    temiz_test = [_TEMIZ.sub(" ", str(m)).strip() for m in X_test]
    kodlar, _ = olcum_modeli.predict(temiz_test, k=en_buyuk_k)
    tahminler = [[kod_to_etiket.get(k.replace("__label__", ""), "")
                  for k in satir] for satir in kodlar]

    egitim_metinleri = set(X_egitim)
    gorulmus = np.array([m in egitim_metinleri for m in X_test])

    ortak.alt_baslik("DURUST DEGERLENDIRME")
    yaz(f"Metni egitimde de gecen test satiri: {int(gorulmus.sum()):,} "
        f"(%{100*gorulmus.mean():.1f})")
    yaz("")
    yaz(f"{'kume':<26}{'satir':>10}" +
        "".join(f"{'Top-'+str(k):>9}" for k in config.TOP_K_LISTESI))

    for ad, maske in (("TUMU (karisik)", np.ones(len(X_test), dtype=bool)),
                      ("gorulmus metin", gorulmus),
                      ("GORULMEMIS metin", ~gorulmus)):
        if maske.sum() == 0:
            continue
        alt_tahmin = [t for t, m in zip(tahminler, maske) if m]
        alt_gercek = y_test[maske]
        satir = f"{ad:<26}{int(maske.sum()):>10,}"
        for k in config.TOP_K_LISTESI:
            isabet = sum(1 for adaylar, dogru in zip(alt_tahmin, alt_gercek)
                         if dogru in adaylar[:k])
            satir += f"{100*isabet/max(1,len(alt_gercek)):>8.1f}%"
        yaz(satir)

    yaz("")
    yaz("GORULMEMIS satiri urunun asil performansidir. Model")
    yaz("karsilastirmalarini ve hedefleri BU sayiya gore yapin.")

    # =============================================== 2) URETIM MODELI
    ortak.alt_baslik("2/2 - URETIM MODELI (tum veriyle)")
    yaz("Urunde test seti tutmanin anlami yok - elinizdeki her satir")
    yaz("modele katki saglamali. Metrikler yukaridaki olcum modelinden.")

    harita = {}
    dosya = egitim_dosyasi_yaz(X, y, harita, gecici / "uretim.txt")
    model = model_egit(fasttext, dosya)
    kod_to_etiket = {k: e for e, k in harita.items()}

    yaz(f"Sozluk: {len(model.words):,} kelime")
    yaz(f"Etiket: {len(model.labels)} adet")

    # ------------------------------------------ katalog dogrulamasi
    ortak.alt_baslik("KATALOG KISITI DOGRULAMASI")
    uretilebilen = {kod_to_etiket[k.replace("__label__", "")]
                    for k in model.labels}
    try:
        cift_kaynagi = ortak.nesne_yukle(config.CIKTI_KLASORU / "cift_kaynagi.pkl")
    except FileNotFoundError:
        kisit = ortak.nesne_yukle(config.KATALOG_CIKTI)
        cift_kaynagi = {f"{n} || {h}": "KATALOG" for n, h in kisit["ciftler"]}

    resmi = {c for c in uretilebilen if cift_kaynagi.get(c) == "KATALOG"}
    gozlemlenen = {c for c in uretilebilen if cift_kaynagi.get(c) == "GOZLEMLENEN"}
    tanimsiz = uretilebilen - resmi - gozlemlenen

    yaz(f"Modelin uretebildigi cift : {len(uretilebilen):,}")
    yaz(f"   - resmi katalogdan     : {len(resmi):,}")
    yaz(f"   - veriden gozlemlenen  : {len(gozlemlenen):,}")
    yaz(f"   - tanimsiz (olmamali)  : {len(tanimsiz):,}")
    if not tanimsiz:
        yaz("[OK] DOGRULANDI: fastText de genisletilmis katalog disina cikamaz.")
    else:
        yaz("[!] Tanimsiz ciftler:", sorted(tanimsiz)[:5])

    # ------------------------------------------------------ kaydet
    model.save_model(str(config.FASTTEXT_MODEL_DOSYASI))
    ortak.nesne_kaydet(kod_to_etiket, config.FASTTEXT_ETIKET_DOSYASI)

    ortak.alt_baslik("KAYDEDILDI")
    yaz(f"   {config.FASTTEXT_MODEL_DOSYASI}")
    yaz(f"   {config.FASTTEXT_ETIKET_DOSYASI}")
    yaz("")
    yaz("SIRADAKI ADIM:")
    yaz('   config.py icinde MOTOR_TURU = "fasttext" oldugundan emin olun')
    yaz("   streamlit run 05_arayuz.py")

    ortak.rapor_yaz(config.CIKTI_KLASORU / "09_fasttext_raporu.txt", rapor)

    for gecici_dosya in gecici.glob("*.txt"):
        try:
            gecici_dosya.unlink()
        except OSError:
            pass


if __name__ == "__main__":
    main()
