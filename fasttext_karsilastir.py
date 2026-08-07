# -*- coding: utf-8 -*-
"""
ASAMA 08 — FASTTEXT KARSILASTIRMASI  (ISTEGE BAGLI)
===================================================

NE YAPAR
    Facebook Research'un fastText siniflandiricisini ayni veri, ayni bolme
    ve ayni metriklerle egitir; mevcut SGD hattiyla YAN YANA karsilastirir.

    Mevcut pipeline'a DOKUNMAZ. Kendi modelini kurar, kendi sonucunu
    raporlar, isterseniz kapatirsiniz.

NEDEN FASTTEXT BU PROBLEME UYGUN
    fastText, kelimeleri alt-kelime (subword) karakter n-gramlarina bolerek
    temsil eder. Turkce eklemeli bir dil oldugu icin "baglanti / baglantisi /
    baglantida / baglantinin" ayni alt parcalari paylasir - kok bulmaya
    (stemming) gerek kalmadan cekim ekleri hallolur. Bizim char_wb
    denememizle ayni fikir, ama fastText bunu mimarisinin merkezine koyar
    ve gomme (embedding) ogrenerek yapar, seyrek sayim yerine.

    Ayrica hiyerarsik softmax sayesinde yuzlerce sinifta cok hizlidir.

DURUST KARSILASTIRMA ICIN UC SART (hepsi saglaniyor)
    1. Ayni veri      : cikti/veri_temiz.pkl
    2. Ayni bolme     : config.TEST_ORANI + config.RASTGELE_TOHUM, stratify
    3. Ayni metrik    : Top-1/3/5, gorulmus / GORULMEMIS metin ayrimiyla

    Ucuncusu kritik: tek bir karisik ortalama, veri setindeki tekrar oranina
    gore serbestce oynar. Iki modeli ancak GORULMEMIS metin sutununda
    karsilastirmak anlamlidir.

KATALOG KISITI
    fastText de etiketlerini yalnizca egitimde gordugu kumeden secer -
    tipki SGD gibi. Script bunu ayrica dogrular ve raporlar.

KURULUM
    pip install fasttext-wheel

    Windows'ta "fasttext" paketi C++ derleyicisi ister ve genellikle
    basarisiz olur; "fasttext-wheel" hazir derlenmis surumdur, onu kullanin.

    Kurulu degilse script CALISMAYI REDDETMEZ - anlasilir bir mesaj verip
    cikar, pipeline'a hicbir sey olmaz.

CALISTIRMA
    python 08_fasttext_karsilastir.py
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


# ==========================================================================
# ETIKET KODLAMA
# ==========================================================================
# fastText etiketleri "__label__X" bicimindedir ve BOSLUK ICEREMEZ.
# "OLUMSUZ HAVA SARTLARI || SIGORTA ARIZA" gibi etiketleri guvenli bir
# kimlige cevirip, tahminden sonra geri ceviriyoruz.
def etiket_kodla(etiket, harita):
    if etiket not in harita:
        harita[etiket] = f"k{len(harita):05d}"
    return harita[etiket]


_TEMIZ = re.compile(r"[\n\r\t]+")


def satir_yaz(metin, kod):
    """fastText egitim dosyasi bicimi: __label__<kod> <metin>"""
    return f"__label__{kod} {_TEMIZ.sub(' ', str(metin)).strip()}\n"


# ==========================================================================
# METRIKLER (03 ile birebir ayni mantik)
# ==========================================================================
def top_k_dogruluk_listeden(tahmin_listeleri, gercek, k):
    isabet = 0
    for adaylar, dogru in zip(tahmin_listeleri, gercek):
        if dogru in adaylar[:k]:
            isabet += 1
    return isabet / max(1, len(gercek))


def main():
    ortak.baslik("ASAMA 08 - FASTTEXT KARSILASTIRMASI")

    if not getattr(config, "FASTTEXT_AKTIF", False):
        print("config.FASTTEXT_AKTIF = False")
        print("fastText karsilastirmasi kapali. Acmak icin config.py'yi duzenleyin.")
        print("Sistem bu karsilastirma olmadan da tam calisir.")
        return

    try:
        import fasttext
    except ImportError:
        print("[!] fasttext kurulu degil.")
        print("    Kurmak icin:  pip install fasttext-wheel")
        print("    (Windows'ta 'fasttext' paketi C++ derleyicisi ister ve")
        print("     genellikle basarisiz olur; 'fasttext-wheel' hazir derlenmistir.)")
        print("\nPipeline'a hicbir sey olmadi, mevcut sistem calismaya devam eder.")
        return

    # ================================================== 1) VERI VE BOLME
    df = ortak.tablo_oku(config.VERI_TEMIZ)
    print(f"Veri: {len(df):,} satir, {df['Neden_Hasar'].nunique()} sinif")

    # np.asarray: bazi pandas surumlerinde .values Arrow dizisi dondurur ve
    # sklearn'in indeksleme mantigiyla uyusmaz. Numpy'a acikca ceviriyoruz.
    X = np.asarray(df["Aciklama_Islenmis"].astype(str), dtype=object)
    y = np.asarray(df["Neden_Hasar"].astype(str), dtype=object)

    # 03 ile BIREBIR AYNI bolme - karsilastirmanin gecerli olmasi icin sart
    try:
        X_egitim, X_test, y_egitim, y_test = train_test_split(
            X, y, test_size=config.TEST_ORANI,
            random_state=config.RASTGELE_TOHUM, stratify=y)
        print("Bolme: 03 ile birebir ayni (tabakali, ayni tohum)")
    except ValueError:
        X_egitim, X_test, y_egitim, y_test = train_test_split(
            X, y, test_size=config.TEST_ORANI,
            random_state=config.RASTGELE_TOHUM)
        print("[!] Tabakali bolme yapilamadi, duz bolundu.")

    print(f"Egitim: {len(X_egitim):,}   Test: {len(X_test):,}")

    # ==================================================== 2) FASTTEXT EGIT
    ortak.alt_baslik("FASTTEXT EGITIMI")
    print("Alt-kelime n-gramlari (minn-maxn) Turkce cekim eklerini")
    print("kok bulmaya gerek kalmadan yakalar - fastText'in bu problemdeki")
    print("temel avantaji budur.")

    harita = {}
    kod_to_etiket = {}
    gecici = Path(tempfile.mkdtemp())
    egitim_dosyasi = gecici / "egitim.txt"

    with open(egitim_dosyasi, "w", encoding="utf-8") as f:
        for metin, etiket in zip(X_egitim, y_egitim):
            kod = etiket_kodla(etiket, harita)
            kod_to_etiket[kod] = etiket
            f.write(satir_yaz(metin, kod))

    print(f"Egitim dosyasi hazir: {len(X_egitim):,} satir, "
          f"{len(harita)} etiket")

    model = fasttext.train_supervised(
        input=str(egitim_dosyasi),
        epoch=config.FASTTEXT_EPOCH,
        lr=config.FASTTEXT_LR,
        wordNgrams=config.FASTTEXT_WORD_NGRAM,
        minn=config.FASTTEXT_MINN,          # alt-kelime alt siniri
        maxn=config.FASTTEXT_MAXN,          # alt-kelime ust siniri
        dim=config.FASTTEXT_DIM,
        loss=config.FASTTEXT_LOSS,
        minCount=config.FASTTEXT_MIN_COUNT,
        # Is parcacigi sayisi ACIKCA verilmeli. fastText varsayilan olarak
        # 12 kullanir; cekirdek sayisindan fazla oldugunda bazi ortamlarda
        # "Floating point exception" ile cokuyor. Makinenin gercek cekirdek
        # sayisini kullaniyoruz.
        thread=(config.FASTTEXT_THREAD or max(1, os.cpu_count() or 1)),
        verbose=1,
        seed=config.RASTGELE_TOHUM,
    )
    print(f"Egitim bitti. Sozluk: {len(model.words):,} kelime, "
          f"{len(model.labels)} etiket")

    # ===================================================== 3) TAHMIN
    ortak.alt_baslik("TAHMIN VE METRIKLER")
    en_buyuk_k = max(config.TOP_K_LISTESI)
    temiz_test = [_TEMIZ.sub(" ", str(m)).strip() for m in X_test]
    kodlar, _ = model.predict(temiz_test, k=en_buyuk_k)

    tahminler = [
        [kod_to_etiket.get(k.replace("__label__", ""), "") for k in satir]
        for satir in kodlar
    ]

    # ----------------------------------------- katalog kisiti dogrulamasi
    uretilebilen = {kod_to_etiket[k.replace("__label__", "")]
                    for k in model.labels}
    kisit = ortak.nesne_yukle(config.KATALOG_CIKTI)
    katalog_ciftleri = {f"{n} || {h}" for n, h in kisit["ciftler"]}
    try:
        cift_kaynagi = ortak.nesne_yukle(config.CIKTI_KLASORU / "cift_kaynagi.pkl")
    except FileNotFoundError:
        cift_kaynagi = {c: "KATALOG" for c in katalog_ciftleri}
    tanimsiz = {c for c in uretilebilen if c not in cift_kaynagi}

    print(f"fastText'in uretebildigi cift : {len(uretilebilen):,}")
    print(f"Katalog disi (tanimsiz)       : {len(tanimsiz)}")
    if not tanimsiz:
        print("[OK] fastText de genisletilmis katalog disina cikamaz.")
    else:
        print("[!] Tanimsiz ciftler:", sorted(tanimsiz)[:5])

    # ------------------------------------------ durust degerlendirme
    egitim_metinleri = set(X_egitim)
    gorulmus = np.array([m in egitim_metinleri for m in X_test])

    print(f"\nMetni egitimde de gecen test satiri: {int(gorulmus.sum()):,} "
          f"(%{100*gorulmus.mean():.1f})")

    sonuclar = {}
    print(f"\n{'kume':<26}{'satir':>10}" +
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
            oran = top_k_dogruluk_listeden(alt_tahmin, alt_gercek, k)
            sonuclar[(ad, k)] = oran
            satir += f"{100*oran:>8.1f}%"
        print(satir)

    # ============================================ 4) SGD ILE KARSILASTIRMA
    ortak.alt_baslik("SGD HATTI ILE KARSILASTIRMA")
    try:
        sgd = ortak.nesne_yukle(config.MODEL_DOSYASI)
        vek = ortak.nesne_yukle(config.VEKTORLESTIRICI)
    except FileNotFoundError:
        print("[!] SGD modeli bulunamadi - once 03_model_egit.py calistirin.")
        print("    fastText sonuclari yukarida, karsilastirma yapilamadi.")
        return

    olasilik = sgd.predict_proba(vek.transform(X_test))
    siniflar = np.asarray(sgd.classes_)
    sgd_ilkk = siniflar[np.argsort(-olasilik, axis=1)[:, :en_buyuk_k]]

    print(f"{'kume':<20}{'metrik':>8}{'SGD':>10}{'fastText':>11}{'fark':>9}")
    for ad, maske in (("TUMU (karisik)", np.ones(len(X_test), dtype=bool)),
                      ("gorulmus metin", gorulmus),
                      ("GORULMEMIS metin", ~gorulmus)):
        if maske.sum() == 0:
            continue
        alt_gercek = y_test[maske]
        alt_sgd = sgd_ilkk[maske]
        for k in config.TOP_K_LISTESI:
            sgd_oran = np.mean([alt_gercek[i] in alt_sgd[i][:k]
                                for i in range(len(alt_gercek))])
            ft_oran = sonuclar[(ad, k)]
            fark = 100 * (ft_oran - sgd_oran)
            isaret = "+" if fark > 0 else ""
            print(f"{ad:<20}{'Top-'+str(k):>8}{100*sgd_oran:>9.1f}%"
                  f"{100*ft_oran:>10.1f}%{isaret}{fark:>8.1f}")

    print("""
KARAR NASIL VERILIR
   Sadece "GORULMEMIS metin" satirlarina bakin. Diger iki satir, veri
   setindeki tekrar oranina gore serbestce oynar ve iki modeli
   karsilastirmaya elverisli degildir.

   fastText belirgin sekilde ustunse (GORULMEMIS Top-5'te +3 puandan
   fazla), alt-kelime temsili bu veride ise yariyor demektir; SGD
   tarafinda KARAKTER_NGRAM_AKTIF = True ile ayni fikri denemek ya da
   dogrudan fastText'e gecmek mantikli olur.

   Fark kucukse mevcut hatta devam edin: SGD daha basit, daha hizli ve
   pipeline'a zaten entegre.
""")

    # Egitim dosyasini temizle
    try:
        egitim_dosyasi.unlink()
        gecici.rmdir()
    except OSError:
        pass


if __name__ == "__main__":
    main()
