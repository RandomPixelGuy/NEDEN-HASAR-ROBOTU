# -*- coding: utf-8 -*-
"""
ETIKET DENETIMI — ELLE INCELEME LISTESI HAZIRLAMA
=================================================

NE YAPAR
    Tum Aciklama-Neden-Hasar uclulerini okur, her satiri EZBERLEMEDEN
    degerlendirir ve iki Excel uretir:

        cikti/inceleme_DUSUK_guven.xlsx   -> muhtemelen YANLIS etiketli
        cikti/inceleme_YUKSEK_guven.xlsx  -> muhtemelen DOGRU etiketli

    Ikisi de elle inceleme icindir. Dusuk guvenliler duzeltme adaylari,
    yuksek guvenliler kontrol grubudur (denetimin kendisini denetler).

"EZBERLEMEDEN" NASIL SAGLANIYOR — iki katmanli

    1. CAPRAZ DOGRULAMA (out-of-fold)
       Veri K parcaya bolunur. Her parca, o parcayi HIC GORMEMIS bir
       modelle tahmin edilir. Boylece hicbir satir kendi tahminine
       katkida bulunmaz. Ayni veriyle egitip ayni veriyi tahmin etmek
       ezber olurdu ve her satir "guvenilir" gorunurdu.

    2. METIN BAZLI GRUPLAMA (GroupKFold)
       Sahada ayni cumle binlerce kez tekrar ediyor. Rastgele bolme
       yapilirsa ayni metnin bir kopyasi egitimde bir kopyasi testte
       kalir - model yine ezberler. Bu yuzden AYNI METNE SAHIP tum
       satirlar ayni parcaya konur.

KOPYALA-YAPISTIR ATLAMA
    Aciklamasi zaten kodu tekrar eden satirlar denetim disi birakilir:
    onlarda model tahmin etmiyor, okuyor. Denetime bir sey katmazlar
    ve listeyi doldurup gercek supheleri gizlerler.

GUVENILIRLIK OLCUSU
    guven = modelin, VERITABANINDAKI etikete verdigi olasilik.
      dusuk -> model bu etikete inanmiyor, baskasini isaret ediyor
      yuksek -> model bagimsiz olarak ayni sonuca variyor

    Ayrica "fark" sutunu: modelin en iyi tahmini ile veritabani etiketi
    arasindaki olasilik farki. Buyuk fark = guclu itiraz.

CALISTIRMA
    python etiket_denetim.py
"""

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import SGDClassifier
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import FeatureUnion

import config
import ortak

ortak.konsolu_hazirla()

# ==========================================================================
# AYARLAR
# ==========================================================================
ORNEK_SAYISI = 3000          # her dosyada kac satir olacak
PARCA_SAYISI = 2             # capraz dogrulama parca sayisi
KOPYALA_YAPISTIR_ESIGI = 0.3 # kod kelimelerinin bu oranı metinde geciyorsa atla
MIN_KELIME = 2               # bu kadar kelimesi olmayan aciklamalar denetlenmez

DUSUK_DOSYA = config.CIKTI_KLASORU / "inceleme_DUSUK_guven.xlsx"
YUKSEK_DOSYA = config.CIKTI_KLASORU / "inceleme_YUKSEK_guven.xlsx"
TAM_DOSYA = config.CIKTI_KLASORU / "etiket_denetim_tam.pkl"


# ==========================================================================
# KOPYALA-YAPISTIR TESPITI
# ==========================================================================
def kod_kelimeleri(neden, hasar):
    """Kod adlarindaki anlamli kelimeler (kisa baglaclar haric)."""
    atla = {"ve", "veya", "ile", "icin", "bir"}
    kelimeler = set()
    for kod in (neden, hasar):
        for parca in ortak.tr_kucult(str(kod)).replace("/", " ").replace("-", " ").split():
            parca = "".join(k for k in parca if k.isalnum())
            if len(parca) >= 3 and parca not in atla:
                kelimeler.add(parca)
    return kelimeler


def kopyala_yapistir_mi(aciklama, neden, hasar, esik=KOPYALA_YAPISTIR_ESIGI):
    """
    Aciklama, kodu tekrar ediyor mu?
    Kod kelimelerinin `esik` oraninda fazlasi metinde geciyorsa evet.
    Oran kullaniyoruz cunku sabit sayi ("en az 2 kelime") kisa kod
    adlarinda yaniltici sonuc veriyor.
    """
    kelimeler = kod_kelimeleri(neden, hasar)
    if not kelimeler:
        return False
    metin = ortak.tr_kucult(str(aciklama))
    gecen = sum(1 for k in kelimeler if k in metin)
    return (gecen / len(kelimeler)) >= esik


# ==========================================================================
# ANA AKIS
# ==========================================================================
def main():
    ortak.baslik("ETIKET DENETIMI - ELLE INCELEME LISTESI")

    df = ortak.tablo_oku(config.VERI_TEMIZ).reset_index(drop=True)
    print(f"Okunan satir: {len(df):,}")

    # ---------------------------------------------------- 1) filtreleme
    ortak.alt_baslik("DENETIM DISI BIRAKILANLAR")

    kopya = df.apply(
        lambda s: kopyala_yapistir_mi(s["Aciklama"], s["Neden"], s["Hasar"]),
        axis=1,
    )
    print(f"Kopyala-yapistir (kod metinde yazili) : {int(kopya.sum()):,}")
    print("   Bunlarda model tahmin etmiyor, okuyor - denetime katki vermezler.")

    kisa = df["Aciklama_Islenmis"].astype(str).str.split().str.len() < MIN_KELIME
    print(f"Cok kisa aciklama ({MIN_KELIME} kelimeden az)      : {int(kisa.sum()):,}")

    denetlenecek = df[~(kopya | kisa)].copy().reset_index(drop=True)
    print(f"\nDenetlenecek satir: {len(denetlenecek):,} "
          f"(%{100*len(denetlenecek)/len(df):.1f})")

    if len(denetlenecek) < 100:
        raise SystemExit("Denetlenecek satir cok az - esikleri gevsetin.")

    # ------------------------------------------- 2) capraz dogrulama kur
    ortak.alt_baslik("EZBERSIZ TAHMIN (capraz dogrulama)")

    X = denetlenecek["Aciklama_Islenmis"].astype(str).values
    y = denetlenecek["Neden_Hasar"].astype(str).values

    # Ayni metne sahip satirlar AYNI parcaya gitsin - metin bazli gruplama
    gruplar = pd.factorize(X)[0]
    benzersiz_grup = len(set(gruplar))
    print(f"Benzersiz metin (grup) sayisi: {benzersiz_grup:,}")
    print(f"Parca sayisi: {PARCA_SAYISI}")
    print("Ayni metnin tum kopyalari ayni parcada - boylece model")
    print("hicbir satiri egitimde gormus olmayacak.")

    siniflar = np.array(sorted(set(y)))
    sinif_indeksi = {s: i for i, s in enumerate(siniflar)}
    olasilik = np.zeros((len(y), len(siniflar)), dtype=np.float32)

    def vektorlestirici_kur():
        kelime = TfidfVectorizer(
            analyzer="word", ngram_range=config.TFIDF_NGRAM,
            max_features=config.TFIDF_MAX_OZELLIK, min_df=config.TFIDF_MIN_DF,
            sublinear_tf=True, token_pattern=r"(?u)\b\w+\b",
        )
        if not getattr(config, "KARAKTER_NGRAM_AKTIF", False):
            return kelime
        karakter = TfidfVectorizer(
            analyzer="char_wb", ngram_range=config.KARAKTER_NGRAM_ARALIK,
            max_features=config.KARAKTER_MAX_OZELLIK,
            min_df=config.TFIDF_MIN_DF, sublinear_tf=True,
        )
        return FeatureUnion([("kelime", kelime), ("karakter", karakter)])

    bolucu = GroupKFold(n_splits=PARCA_SAYISI)
    for sira, (egitim_idx, test_idx) in enumerate(bolucu.split(X, y, gruplar), 1):
        print(f"   parca {sira}/{PARCA_SAYISI} egitiliyor "
              f"({len(egitim_idx):,} egitim / {len(test_idx):,} tahmin)")
        vek = vektorlestirici_kur()
        X_egitim = vek.fit_transform(X[egitim_idx])
        X_test = vek.transform(X[test_idx])

        model = SGDClassifier(
            loss="log_loss", class_weight=config.MODEL_SINIF_AGIRLIK,
            max_iter=config.MODEL_MAX_ITER, n_jobs=config.MODEL_N_JOBS,
            random_state=config.RASTGELE_TOHUM,
        )
        model.fit(X_egitim, y[egitim_idx])

        parca_olasilik = model.predict_proba(X_test)
        # Bu parcada gorulmeyen siniflar olabilir - global dizine hizala
        for yerel, sinif in enumerate(model.classes_):
            olasilik[test_idx, sinif_indeksi[sinif]] = parca_olasilik[:, yerel]

    # ---------------------------------------------------- 3) skorlama
    ortak.alt_baslik("SKORLAMA")

    en_iyi_idx = np.argmax(olasilik, axis=1)
    model_tahmini = siniflar[en_iyi_idx]
    model_olasiligi = olasilik[np.arange(len(y)), en_iyi_idx]

    db_idx = np.array([sinif_indeksi[e] for e in y])
    db_olasiligi = olasilik[np.arange(len(y)), db_idx]

    # Ilk 3 aday (insanin alternatifleri gormesi icin)
    ilk3 = np.argsort(-olasilik, axis=1)[:, :3]

    denetlenecek["Model_Tahmini"] = model_tahmini
    denetlenecek["Model_Olasiligi"] = model_olasiligi
    denetlenecek["DB_Etiket_Olasiligi"] = db_olasiligi
    denetlenecek["Fark"] = model_olasiligi - db_olasiligi
    denetlenecek["Uyusuyor_mu"] = model_tahmini == y
    denetlenecek["Aday_2"] = siniflar[ilk3[:, 1]]
    denetlenecek["Aday_3"] = siniflar[ilk3[:, 2]]

    uyum = denetlenecek["Uyusuyor_mu"].mean()
    print(f"Model ile veritabani etiketinin uyustugu oran: %{100*uyum:.1f}")
    print("   (Bu sayi 'dogruluk' DEGIL - iki taraf da yanilmis olabilir.")
    print("    Sadece nerede anlasmazlik oldugunu gosterir.)")

    # ---------------------------------------------------- 4) listeler
    def tekillestir(alt):
        """
        Ayni (aciklama + DB etiketi) uclusunu tek satira indirger.

        NEDEN: sahada ayni cumle binlerce kez tekrar ediyor. Insana ayni
        satiri 500 kez gostermek zaman israfi olur. Bunun yerine her
        benzersiz vakayi bir kez gosterip kac satiri temsil ettigini
        yaziyoruz - tek bir karar N satiri birden duzeltir.
        """
        alt = alt.copy()
        anahtar = (alt["Aciklama"].astype(str) + "\u0001"
                   + alt["Neden"].astype(str) + "\u0001"
                   + alt["Hasar"].astype(str))
        alt["_anahtar"] = anahtar
        sayim = anahtar.value_counts()
        alt["Etkilenen_Satir"] = anahtar.map(sayim)
        return alt.drop_duplicates("_anahtar").drop(columns=["_anahtar"])

    def excel_yaz(alt, yol, baslik):
        cikti = pd.DataFrame({
            "Etkilenen_Satir": alt["Etkilenen_Satir"],
            "Aciklama": alt["Aciklama"],
            "DB_Neden": alt["Neden"],
            "DB_Hasar": alt["Hasar"],
            "Model_Neden": [t.split(" || ")[0] for t in alt["Model_Tahmini"]],
            "Model_Hasar": [t.split(" || ")[1] for t in alt["Model_Tahmini"]],
            "Model_Guveni": (100 * alt["Model_Olasiligi"]).round(1),
            "DB_Etiketine_Guven": (100 * alt["DB_Etiket_Olasiligi"]).round(1),
            "Fark": (100 * alt["Fark"]).round(1),
            "Alternatif_2": alt["Aday_2"],
            "Alternatif_3": alt["Aday_3"],
            # Elle doldurulacak sutunlar
            "KARAR": "",
            "DOGRU_NEDEN": "",
            "DOGRU_HASAR": "",
            "NOT": "",
        })
        ortak.tablo_yaz(cikti, yol)
        print(f"   {baslik}: {len(cikti):,} satir -> {yol.name}")

    ortak.alt_baslik("INCELEME LISTELERI")

    # Once tekillestir, sonra sec: 2000 satir degil 2000 FARKLI VAKA.
    dusuk_havuz = tekillestir(denetlenecek[~denetlenecek["Uyusuyor_mu"]])
    yuksek_havuz = tekillestir(denetlenecek[denetlenecek["Uyusuyor_mu"]])

    print(f"Anlasmazlik: {int((~denetlenecek['Uyusuyor_mu']).sum()):,} satir "
          f"-> {len(dusuk_havuz):,} farkli vaka")
    print(f"Uyum       : {int(denetlenecek['Uyusuyor_mu'].sum()):,} satir "
          f"-> {len(yuksek_havuz):,} farkli vaka")

    # DUSUK GUVEN onceligi: modelin itirazi ne kadar guclu (Fark) ve vaka
    # kac satiri etkiliyor. Ikisini carpiyoruz - insan dakikasi basina en
    # cok satir duzeltilsin diye.
    dusuk_havuz = dusuk_havuz.assign(
        _oncelik=dusuk_havuz["Fark"] * np.log1p(dusuk_havuz["Etkilenen_Satir"])
    ).sort_values("_oncelik", ascending=False).drop(columns=["_oncelik"])
    dusuk = dusuk_havuz.head(ORNEK_SAYISI)

    if len(dusuk) < ORNEK_SAYISI:
        kalan = yuksek_havuz.sort_values("DB_Etiket_Olasiligi").head(
            ORNEK_SAYISI - len(dusuk))
        dusuk = pd.concat([dusuk, kalan])

    yuksek = yuksek_havuz.sort_values(
        "DB_Etiket_Olasiligi", ascending=False).head(ORNEK_SAYISI)

    excel_yaz(dusuk, DUSUK_DOSYA, "DUSUK guven (duzeltme adaylari)")
    excel_yaz(yuksek, YUKSEK_DOSYA, "YUKSEK guven (kontrol grubu)")

    ortak.nesne_kaydet(denetlenecek, TAM_DOSYA)
    print(f"   Tam sonuc (tum satirlar) -> {TAM_DOSYA.name}")

    # ---------------------------------------------------- 5) yonerge
    ortak.alt_baslik("ELLE INCELEME NASIL YAPILIR")
    print("""
  Iki dosyayi da inceleyin - sadece dusuk guvenlileri degil.

  Her satir bir BENZERSIZ VAKADIR, "Etkilenen_Satir" sutunu o vakanin
  veritabaninda kac satiri temsil ettigini gosterir. Ustteki satirlar
  hem modelin en guclu itiraz ettigi hem de en cok satiri etkileyen
  vakalardir - listeyi bastan asagi inceleyin, en cok kazanc basta.

  DUSUK guven dosyasi: model veritabani etiketine katilmiyor.
     Uc ihtimal var, KARAR sutununa yazin:
        DB_DOGRU     -> veritabani hakli, model yanilmis
        MODEL_DOGRU  -> model hakli, veritabani etiketi yanlis
        IKISI_DE_YANLIS -> dogru kodu DOGRU_NEDEN / DOGRU_HASAR'a yazin
        BELIRSIZ     -> aciklama karar vermeye yetmiyor

  YUKSEK guven dosyasi: model ve veritabani ayni seyi soyluyor.
     Burada da hata bulursaniz bu COK onemlidir: iki taraf da ayni
     sistematik yanlisi yapiyor demektir (orn. bir kategori surekli
     yanlis kullaniliyor). Rastgele 100 tanesine bakmak yeterli.

  SONUC NASIL KULLANILACAK
     - MODEL_DOGRU orani yuksekse: veritabani etiketleri gurultulu,
       model olcumleri oldugundan kotu gorunuyor demektir.
     - DB_DOGRU orani yuksekse: modelin gercek zayifligi buralarda,
       hangi kategorilerde yanildigina bakin.
     - BELIRSIZ orani yuksekse: sorun aciklamalarda, modelde degil.
       Saha tarafinda aciklama kalitesi calismasi gerekiyor.
""")


if __name__ == "__main__":
    main()
