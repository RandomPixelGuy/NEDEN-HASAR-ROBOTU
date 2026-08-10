# -*- coding: utf-8 -*-
"""
ASAMA 03 — MODEL EGITIMI VE DEGERLENDIRME
=========================================

NE YAPAR
    1. Temiz veriyi egitim/test olarak boler
    2. Metni TF-IDF ile sayisallastirir
    3. Neden||Hasar cifti'ni tahmin eden bir siniflandirici egitir
    4. Top-1 / Top-3 / Top-5 dogrulugu olcer
    5. Modelin katalog disina cikamadigini DOGRULAR
    6. En cok karisan kategori ciftlerini raporlar
    7. Model ve vektorlestiriciyi diske kaydeder

NEDEN TOP-K ONEMLI
    Urun bir autocomplete. Calisana 5 aday gosteriyoruz; dogru cevabin o
    5'in icinde olmasi yeterli. Top-1 %70 ama Top-5 %95 ise urun basarilidir.
    Metrik seciminiz urununuzun tanimini yansitmali.

NEDEN "EN COK KARISAN CIFTLER" RAPORU
    Model KABLO ARIZASI ile KABLO HASARI'ni ayiramiyorsa sebep modelin
    zayifligi degil - bu iki kod sahada da ayrilmiyor. Bu rapor,
    hangi kategorilerin birlestirilmesi gerektiginin VERI KANITIDIR.

GIRDI   cikti/veri_temiz.pkl   (Asama 02 ciktisi)
        cikti/katalog.pkl      (Asama 01 ciktisi)
CIKTI   cikti/model.pkl
        cikti/vektorlestirici.pkl
        cikti/03_model_raporu.txt

CALISTIRMA
    python 03_model_egit.py
"""

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.pipeline import FeatureUnion
from sklearn.linear_model import LogisticRegression, SGDClassifier
from sklearn.metrics import classification_report
from sklearn.model_selection import train_test_split

import config
import ortak

ortak.konsolu_hazirla()


def top_k_dogruluk(olasiliklar, gercek_etiketler, siniflar, k):
    """
    Dogru cevap, modelin en yuksek k tahmini icinde mi?
    olasiliklar : (satir, sinif) boyutunda olasilik matrisi
    siniflar    : model.classes_ dizisi
    """
    k = min(k, olasiliklar.shape[1])
    # En yuksek k tahminin indeksleri (siralamaya gerek yok, sadece uyelik)
    en_iyi_k = np.argpartition(-olasiliklar, kth=k - 1, axis=1)[:, :k]
    sinif_dizisi = np.asarray(siniflar)
    isabet = 0
    gercek = np.asarray(gercek_etiketler)
    for satir in range(len(gercek)):
        if gercek[satir] in sinif_dizisi[en_iyi_k[satir]]:
            isabet += 1
    return isabet / len(gercek)


def main():
    rapor = []

    def yaz(satir=""):
        print(satir)
        rapor.append(satir)

    ortak.baslik("ASAMA 03 - MODEL EGITIMI")

    # ============================================================ 1) VERI
    df = ortak.tablo_oku(config.VERI_TEMIZ)
    yaz(f"Egitim verisi : {len(df):,} satir")
    yaz(f"Hedef sinif   : {df['Neden_Hasar'].nunique()} Neden-Hasar cifti")

    X = df["Aciklama_Islenmis"].astype(str)
    y = df["Neden_Hasar"].astype(str)

    # stratify=y : her sinifin orani egitim ve testte ayni kalsin.
    # Cok nadir siniflarda stratify hata verebilir; o durumda stratify'siz
    # bolmeye dusuyoruz (Asama 02'deki MIN_ORNEK_SAYISI bunu zaten onler).
    try:
        X_egitim, X_test, y_egitim, y_test = train_test_split(
            X, y,
            test_size=config.TEST_ORANI,
            random_state=config.RASTGELE_TOHUM,
            stratify=y,
        )
        yaz("Bolme yontemi : tabakali (stratify) - sinif oranlari korundu")
    except ValueError:
        X_egitim, X_test, y_egitim, y_test = train_test_split(
            X, y,
            test_size=config.TEST_ORANI,
            random_state=config.RASTGELE_TOHUM,
        )
        yaz("[!] Tabakali bolme yapilamadi (cok nadir sinif var), duz bolundu.")

    yaz(f"Egitim: {len(X_egitim):,}   Test: {len(X_test):,}")

    # ================================================= 2) VEKTORLESTIRME
    ortak.alt_baslik("METIN SAYISALLASTIRMA (TF-IDF)")
    yaz("TF-IDF her kelimeye bir agirlik verir: bir kayitta gecen ama tum")
    yaz("kayitlarda yaygin olmayan kelimeler yuksek puan alir. Yani 'ariza'")
    yaz("gibi her yerde gecen kelime otomatik olarak dusuk agirlik alir.")

    kelime_vek = TfidfVectorizer(
        analyzer="word",
        max_features=config.TFIDF_MAX_OZELLIK,
        ngram_range=config.TFIDF_NGRAM,
        min_df=config.TFIDF_MIN_DF,
        sublinear_tf=config.TFIDF_SUBLINEAR,
        token_pattern=r"(?u)\b\w+\b",   # tek karakterli tokenlari da al
    )

    if config.KARAKTER_NGRAM_AKTIF:
        yaz("Karakter n-gram AKTIF: kelimeler 3-5 harflik parcalara da")
        yaz("bolunuyor. Turkce eklemeli bir dil oldugu icin 'direk/direge/")
        yaz("diregi' ayni parcalari paylasir - kok bulmaya gerek kalmaz.")
        karakter_vek = TfidfVectorizer(
            analyzer="char_wb",
            ngram_range=config.KARAKTER_NGRAM_ARALIK,
            max_features=config.KARAKTER_MAX_OZELLIK,
            min_df=config.TFIDF_MIN_DF,
            sublinear_tf=config.TFIDF_SUBLINEAR,
        )
        vektorlestirici = FeatureUnion([
            ("kelime", kelime_vek),
            ("karakter", karakter_vek),
        ])
    else:
        vektorlestirici = kelime_vek

    X_egitim_vek = vektorlestirici.fit_transform(X_egitim)
    X_test_vek = vektorlestirici.transform(X_test)
    yaz(f"Toplam ozellik boyutu : {X_egitim_vek.shape[1]:,} terim")
    yaz(f"Kelime n-gram araligi : {config.TFIDF_NGRAM}")
    if config.KARAKTER_NGRAM_AKTIF:
        yaz(f"Karakter n-gram araligi: {config.KARAKTER_NGRAM_ARALIK}")

    # ====================================================== 3) EGITIM
    ortak.alt_baslik("MODEL EGITIMI")
    yaz(f"Secilen model turu: {config.MODEL_TURU}   (config.MODEL_TURU)")
    yaz(f"class_weight={config.MODEL_SINIF_AGIRLIK}: dengesiz siniflarda modelin")
    yaz("'hep en siki soyle' tembelligine kacmasini onler.")

    if config.MODEL_TURU == "logistic":
        yaz("LogisticRegression: yavas ama olasiliklari gercekci (kalibre).")
        yaz("Nihai urun icin dogru tercih.")
        model = LogisticRegression(
            max_iter=config.MODEL_MAX_ITER * 10,
            class_weight=config.MODEL_SINIF_AGIRLIK,
            n_jobs=config.MODEL_N_JOBS,
            random_state=config.RASTGELE_TOHUM,
        )
    else:
        yaz("SGDClassifier: cok hizli, siralamasi iyi. ANCAK urettigi mutlak")
        yaz("olasiliklar kalibre degildir - arayuz bu yuzden yuzde yerine")
        yaz("'rastgeleden kac kat iyi' olcusunu (nisbi guc) gosterir.")
        model = SGDClassifier(
            loss="log_loss",
            class_weight=config.MODEL_SINIF_AGIRLIK,
            max_iter=config.MODEL_MAX_ITER,
            n_jobs=config.MODEL_N_JOBS,
            random_state=config.RASTGELE_TOHUM,
            early_stopping=False,
        )
    model.fit(X_egitim_vek, y_egitim)
    yaz(f"Egitim tamamlandi. Ogrenilen sinif sayisi: {len(model.classes_)}")

    # ================================================ 4) DEGERLENDIRME
    ortak.alt_baslik("DOGRULUK")
    olasiliklar = model.predict_proba(X_test_vek)
    y_tahmin = model.classes_[np.argmax(olasiliklar, axis=1)]

    for k in config.TOP_K_LISTESI:
        oran = top_k_dogruluk(olasiliklar, y_test, model.classes_, k)
        etiket = "Top-%d" % k
        aciklama = ""
        if k == 1:
            aciklama = "  (ilk oneri dogru)"
        yaz(f"   {etiket:<8} dogruluk : %{100*oran:.2f}{aciklama}")

    yaz("")
    yaz("Top-K neden onemli: ekranda K aday gosteriyoruz, dogru cevabin")
    yaz("o listede olmasi calisanin isini gormesi icin yeterli.")

    # ==================================================================
    # DURUST DEGERLENDIRME: GORULMUS vs GORULMEMIS METIN
    # ==================================================================
    # Sahada ayni cumleler cok tekrar ediyor ("tesis calismasi bitti enerji
    # verildi"). Rastgele bolme yapinca bu tekrarlarin bir kopyasi egitimde,
    # bir kopyasi testte kaliyor ve model EZBERLEDIGINI tahmin ediyor.
    # Bu, tek bir ortalama skorun neyi olctugunu belirsizlestirir.
    #
    # Iki rejimi AYRI raporluyoruz cunku ikisi de gercek:
    #   - gorulmus metin  : sahada tekrar eden kalip ifadeler (gercek trafik)
    #   - gorulmemis metin: daha once hic yazilmamis ifade (asil zorluk)
    # Urun hedefi belirlerken IKINCI sayiya bakin.
    ortak.alt_baslik("DURUST DEGERLENDIRME (metin tekrari ayristirilmis)")

    egitim_metinleri = set(X_egitim)
    gorulmus = np.array([metin in egitim_metinleri for metin in X_test])

    yaz(f"Test satiri                        : {len(X_test):,}")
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
        satir = f"{ad:<26}{int(maske.sum()):>10,}"
        for k in config.TOP_K_LISTESI:
            oran = top_k_dogruluk(
                olasiliklar[maske],
                y_test[maske] if hasattr(y_test, "__getitem__") else y_test,
                model.classes_, k,
            )
            satir += f"{100*oran:>8.1f}%"
        yaz(satir)

    yaz("")
    yaz("GORULMEMIS satiri urunun asil performansidir: sahada yazilan yeni")
    yaz("bir aciklama tanimi geregi o kumeye duser. Hedeflerinizi ve model")
    yaz("karsilastirmalarinizi BU sayiya gore yapin - karisik ortalama,")
    yaz("veri setindeki tekrar oranina gore serbestce oynar.")

    # ============================================ 5) KATALOG DOGRULAMASI
    ortak.alt_baslik("KATALOG KISITI DOGRULAMASI")
    kisit = ortak.nesne_yukle(config.KATALOG_CIKTI)
    katalog_ciftleri = {f"{n} || {h}" for n, h in kisit["ciftler"]}
    model_ciftleri = set(model.classes_)

    # Genisletilmis katalog: resmi katalog + veriden gozlemlenen ciftler
    try:
        cift_kaynagi = ortak.nesne_yukle(config.CIKTI_KLASORU / "cift_kaynagi.pkl")
    except FileNotFoundError:
        cift_kaynagi = {c: "KATALOG" for c in katalog_ciftleri}

    resmi = {c for c in model_ciftleri if cift_kaynagi.get(c) == "KATALOG"}
    gozlemlenen = {c for c in model_ciftleri if cift_kaynagi.get(c) == "GOZLEMLENEN"}
    tanimsiz = model_ciftleri - resmi - gozlemlenen

    yaz(f"Resmi katalogdaki cift sayisi   : {len(katalog_ciftleri):,}")
    yaz(f"Modelin uretebildigi cift sayisi: {len(model_ciftleri):,}")
    yaz(f"   - resmi katalogdan           : {len(resmi):,}")
    yaz(f"   - veriden gozlemlenen        : {len(gozlemlenen):,}")
    yaz(f"   - tanimsiz (olmamali)        : {len(tanimsiz):,}")

    if not tanimsiz:
        yaz("[OK] DOGRULANDI: Model genisletilmis katalog disina cikamaz.")
        yaz("     Sebep mimari: siniflandirici, cikti olarak yalnizca egitimde")
        yaz("     gordugu siniflardan birini verebilir. Metin ureten bir model")
        yaz("     degil ki uydurma bir kombinasyon yazabilsin.")
    else:
        yaz("[!] UYARI - tanimsiz ciftler bulundu:")
        for cift in sorted(tanimsiz)[:20]:
            yaz(f"      {cift}")

    if gozlemlenen:
        yaz("")
        yaz("NOT: Gozlemlenen ciftler resmi katalogda YOK; sahada duzenli")
        yaz("kullanildiklari icin kabul edildiler. Arayuz bunlari ayri rozetle")
        yaz("gosterir. Kati kisite donmek icin: config.py icinde")
        yaz("KATALOG_DISI_SATIRLARI_AT = True yapip 02 ve 03'u yeniden calistirin.")
        yaz("En sik gozlemlenen ciftlerden ornekler:")
        for cift in sorted(gozlemlenen)[:10]:
            yaz(f"      {cift}")

    # =========================================== 6) KARISIKLIK ANALIZI
    ortak.alt_baslik("EN COK KARISAN KATEGORI CIFTLERI")
    yaz("Bu tablo modelin zayifligini degil, TAKSONOMININ zayifligini gosterir.")
    yaz("Surekli birbirine karisan iki kod, sahada da ayrilmiyor demektir.")
    yaz("Ekiple kategori birlestirme tartismasinda bu liste veri kanitidir.")
    yaz("")

    from collections import Counter
    karisiklik = Counter()
    for gercek, tahmin in zip(np.asarray(y_test), y_tahmin):
        if gercek != tahmin:
            karisiklik[(gercek, tahmin)] += 1

    if karisiklik:
        for (gercek, tahmin), adet in karisiklik.most_common(20):
            yaz(f"   {adet:>5}x  {gercek}")
            yaz(f"          ->  {tahmin}")
    else:
        yaz("   Hic hata yok (test setinde). Bu genelde verinin cok kolay")
        yaz("   veya sizintili oldugunu gosterir - dikkatle inceleyin.")

    # ================================== 7) SINIF BAZLI DETAYLI RAPOR
    ortak.alt_baslik("SINIF BAZLI RAPOR (rapor dosyasina yazildi)")
    detay = classification_report(y_test, y_tahmin, zero_division=0)
    print("   (uzun oldugu icin konsola basilmadi, dosyada)")
    rapor.append(detay)

    # ================================================== 8) KAYDET
    ortak.nesne_kaydet(model, config.MODEL_DOSYASI)
    ortak.nesne_kaydet(vektorlestirici, config.VEKTORLESTIRICI)

    ortak.alt_baslik("KAYDEDILDI")
    yaz(f"   {config.MODEL_DOSYASI}")
    yaz(f"   {config.VEKTORLESTIRICI}")
    yaz(f"   {config.MODEL_RAPORU}")
    yaz("")
    yaz("SIRADAKI ADIM:")
    yaz("   python 04_tahmin.py            (terminalden hizli test)")
    yaz("   streamlit run 05_arayuz.py     (asil urun ekrani)")

    ortak.rapor_yaz(config.MODEL_RAPORU, rapor)


if __name__ == "__main__":
    main()
