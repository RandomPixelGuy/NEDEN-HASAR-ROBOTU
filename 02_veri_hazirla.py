# -*- coding: utf-8 -*-
"""
ASAMA 02 — VERI HAZIRLAMA VE TEMIZLIK
=====================================

NE YAPAR (sirasiyla)
    1. Ana veriyi okur, sutunlari dogrular
    2. KATALOG HAKEMLIGINDE takas duzeltmesi:
         (Neden, Hasar) katalogda var mi?    -> DOGRU
         (Hasar, Neden) katalogda var mi?    -> TERS, duzeltilir
         Ikisi de yok                        -> KATALOG_DISI, ayrilir
    3. Otomatik atanan ciftleri eler (orn. SCADA + MANEVRA)
    4. Aciklama kalite filtresi
    5. Uzunluk filtresi (3 harften uzun olmalı)
    6. Metin temizleme (elenen kelimeler, yazim duzeltme)
    7. Nadir ciftleri eler
    8. Temiz veriyi ve sorunlu satirlari kaydeder

NEDEN TAKAS DUZELTMESI GEREKLI
    Birlestirilen kaynak dosyalarin bir kisminda Neden/Hasar sutun sirasi
    tersti. Bu yuzden ana veride ayni sutunda hem gercek Neden hem gercek
    Hasar degerleri karisik duruyor. Duzeltmeden egitilen her model,
    tanimsiz bir hedefi tahmin etmeye calisir.

GIRDI   veri/tablo1_birlesik.xlsx   (config.ANA_VERI_DOSYASI)
        cikti/katalog.pkl           (Asama 01 ciktisi)
CIKTI   cikti/veri_temiz.pkl
        cikti/sorunlu_satirlar.xlsx
        cikti/01_02_hazirlik_raporu.txt

CALISTIRMA
    python 02_veri_hazirla.py
"""

import pandas as pd

import config
import duzeltme
import ortak

ortak.konsolu_hazirla()


def main():
    ortak.klasorleri_hazirla()
    rapor = []

    def yaz(satir=""):
        print(satir)
        rapor.append(satir)

    ortak.baslik("ASAMA 02 - VERI HAZIRLAMA")

    # ============================================================ 1) OKU
    kisit = ortak.nesne_yukle(config.KATALOG_CIKTI)
    gecerli_ciftler = kisit["ciftler"]
    gecerli_siki = kisit["ciftler_siki"]
    yaz(f"Katalog yuklendi: {len(gecerli_ciftler):,} gecerli cift")

    yaz(f"Ana veri okunuyor: {config.ANA_VERI_DOSYASI}")
    yaz("(900 bin satirlik Excel'in okunmasi birkac dakika surebilir.)")
    df = ortak.tablo_oku(config.ANA_VERI_DOSYASI)
    baslangic = len(df)
    yaz(f"Ham satir sayisi: {baslangic:,}")

    ortak.sutun_kontrol(
        df,
        [config.SUTUN_ACIKLAMA, config.SUTUN_NEDEN, config.SUTUN_HASAR],
        "Ana veri",
    )

    # Sadece ihtiyacimiz olan sutunlari tut (bellek icin)
    tutulacak = [config.SUTUN_ACIKLAMA, config.SUTUN_NEDEN, config.SUTUN_HASAR]
    for opsiyonel in (config.SUTUN_KALITE, config.SUTUN_SIPARIS_NO,
                      config.SUTUN_KAYNAK_DOSYA, config.SUTUN_SIPARIS_TIPI):
        if opsiyonel and opsiyonel in df.columns:
            tutulacak.append(opsiyonel)
    df = df[tutulacak].copy()

    # Standart ic isimlere cevir (kod bundan sonra sabit isim kullanir)
    yeniden_adlandir = {
        config.SUTUN_ACIKLAMA: "Aciklama",
        config.SUTUN_NEDEN: "Neden_Ham",
        config.SUTUN_HASAR: "Hasar_Ham",
    }
    if config.SUTUN_KALITE and config.SUTUN_KALITE in df.columns:
        yeniden_adlandir[config.SUTUN_KALITE] = "Kalite"
    if config.SUTUN_SIPARIS_NO and config.SUTUN_SIPARIS_NO in df.columns:
        yeniden_adlandir[config.SUTUN_SIPARIS_NO] = "Siparis_No"
    if config.SUTUN_KAYNAK_DOSYA and config.SUTUN_KAYNAK_DOSYA in df.columns:
        yeniden_adlandir[config.SUTUN_KAYNAK_DOSYA] = "Kaynak_Dosya"
    if config.SUTUN_SIPARIS_TIPI and config.SUTUN_SIPARIS_TIPI in df.columns:
        yeniden_adlandir[config.SUTUN_SIPARIS_TIPI] = "Siparis_Tipi"
    df = df.rename(columns=yeniden_adlandir)

    # ================================================== 2) BOS SATIRLARI AT
    ortak.alt_baslik("BOS ALAN ELEMESI")
    onceki = len(df)
    df = df[df["Aciklama"].notna() & df["Neden_Ham"].notna() & df["Hasar_Ham"].notna()]
    yaz(f"Bos Aciklama/Neden/Hasar iceren satir atildi : {onceki - len(df):,}")
    yaz(f"Kalan: {len(df):,}")

    # ================================================ 3) TAKAS DUZELTMESI
    ortak.alt_baslik("KATALOG HAKEMLIGINDE TAKAS DUZELTMESI")

    neden_n = df["Neden_Ham"].map(ortak.kod_normalize)
    hasar_n = df["Hasar_Ham"].map(ortak.kod_normalize)
    neden_s = df["Neden_Ham"].map(ortak.kod_siki_anahtar)
    hasar_s = df["Hasar_Ham"].map(ortak.kod_siki_anahtar)

    def karar_ver(n_norm, h_norm, n_siki, h_siki):
        """
        Tek bir satir icin karar.
        Once gevsek eslesme denenir (hizli ve kesin),
        tutmazsa siki eslesme (nokta/bosluk farklarini tolere eder).
        Doner: (neden, hasar, durum)
        """
        # --- gevsek eslesme
        if (n_norm, h_norm) in gecerli_ciftler:
            return n_norm, h_norm, "DOGRU"
        if (h_norm, n_norm) in gecerli_ciftler:
            return h_norm, n_norm, "TERS_DUZELTILDI"
        # --- siki eslesme (yazim/bosluk farki toleransi)
        bulgu = gecerli_siki.get((n_siki, h_siki))
        if bulgu:
            return bulgu[0], bulgu[1], "DOGRU_YAZIM_DUZELTILDI"
        bulgu = gecerli_siki.get((h_siki, n_siki))
        if bulgu:
            return bulgu[0], bulgu[1], "TERS_DUZELTILDI"
        return n_norm, h_norm, "KATALOG_DISI"

    kararlar = [karar_ver(a, b, c, d)
                for a, b, c, d in zip(neden_n, hasar_n, neden_s, hasar_s)]

    df["Neden"] = [k[0] for k in kararlar]
    df["Hasar"] = [k[1] for k in kararlar]
    df["Katalog_Durumu"] = [k[2] for k in kararlar]

    dagilim = df["Katalog_Durumu"].value_counts()
    for durum, adet in dagilim.items():
        yaz(f"   {durum:<26} {adet:>10,}   (%{100*adet/len(df):.1f})")

    ters_sayisi = int(dagilim.get("TERS_DUZELTILDI", 0))
    if ters_sayisi > 0:
        yaz("")
        yaz(f"[!] {ters_sayisi:,} satirda Neden/Hasar TAKAS OLMUS ve duzeltildi.")
        if "Kaynak_Dosya" in df.columns:
            yaz("    Takasin hangi kaynak dosyalardan geldigi:")
            kaynak_dagilim = (df[df["Katalog_Durumu"] == "TERS_DUZELTILDI"]
                              ["Kaynak_Dosya"].value_counts().head(10))
            for dosya, adet in kaynak_dagilim.items():
                yaz(f"       {dosya}: {adet:,}")
            yaz("    -> Bu dosyalarin sutun sirasi ters. Kaynakta duzeltilmeli.")

    # Sorunlu satirlari ayri kaydet (elle incelemek icin)
    sorunlu = df[df["Katalog_Durumu"] == "KATALOG_DISI"]
    if len(sorunlu) > 0:
        # Excel'in satir siniri var; en sik gorulen sorunlu kodlari kaydediyoruz
        ozet = (sorunlu.groupby(["Neden", "Hasar"])
                .size().reset_index(name="Adet")
                .sort_values("Adet", ascending=False))
        ortak.tablo_yaz(ozet.head(50000), config.VERI_SORUNLU_EXCEL)
        yaz(f"    Katalog disi kod ciftleri kaydedildi: {config.VERI_SORUNLU_EXCEL}")
        yaz(f"    ({len(ozet):,} farkli cift) - gozle inceleyin, cogu yazim")
        yaz("    farki veya artik kullanilmayan eski kod olabilir.")

    # ------------------------------------------------------------------
    # GENISLETILMIS KATALOG
    # Katalog tum sirketleri kapsamiyor. Katalogda olmayan ama sahada
    # duzenli kullanilan ciftleri atmak yerine "GOZLEMLENEN" olarak
    # isaretleyip kabul ediyoruz. Arayuz bunlari ayri rozetle gosterir.
    # Geri almak icin: config.KATALOG_DISI_SATIRLARI_AT = True
    # ------------------------------------------------------------------
    gozlemlenen_ciftler = set()

    if config.KATALOG_DISI_SATIRLARI_AT:
        onceki = len(df)
        df = df[df["Katalog_Durumu"] != "KATALOG_DISI"]
        yaz(f"    Katalog disi satirlar egitimden cikarildi: {onceki - len(df):,}")
        yaz("    (KATALOG_DISI_SATIRLARI_AT = True - kati katalog kisiti)")
    else:
        yaz("")
        yaz("    KATALOG_DISI_SATIRLARI_AT = False")
        yaz("    -> Katalog disi ciftler atilmiyor, degerlendiriliyor.")

        disi = df[df["Katalog_Durumu"] == "KATALOG_DISI"]
        if len(disi) > 0:
            cift_sayim = disi.groupby(["Neden", "Hasar"]).size()

            # --- cogunluk yonune cevirme --------------------------------
            # Ayni ikili hem (A,B) hem (B,A) olarak goruluyorsa, hangisi
            # daha sik yazilmissa dogru yon odur; digeri ona cevrilir.
            yon_haritasi = {}
            if config.GOZLEMLENEN_COGUNLUK_YONUNE_CEVIR:
                gorulen = dict(cift_sayim)
                for (a, b), adet in gorulen.items():
                    ters_adet = gorulen.get((b, a), 0)
                    if ters_adet > adet:
                        yon_haritasi[(a, b)] = (b, a)   # azinlik -> cogunluk

                if yon_haritasi:
                    yaz(f"    Iki yonde de gorulen cift: {len(yon_haritasi)} adet")
                    yaz("    Azinlik yonu cogunluk yonune cevrildi. Ornekler:")
                    for (a, b), (c, d) in list(yon_haritasi.items())[:5]:
                        yaz(f"       {a} || {b}   ->   {c} || {d}")

                    maske = df["Katalog_Durumu"] == "KATALOG_DISI"
                    ciftler_seri = list(zip(df["Neden"], df["Hasar"]))
                    yeni_neden, yeni_hasar = [], []
                    for (n, h), disi_mi in zip(ciftler_seri, maske):
                        if disi_mi and (n, h) in yon_haritasi:
                            n, h = yon_haritasi[(n, h)]
                        yeni_neden.append(n)
                        yeni_hasar.append(h)
                    df["Neden"] = yeni_neden
                    df["Hasar"] = yeni_hasar

                    disi = df[df["Katalog_Durumu"] == "KATALOG_DISI"]
                    cift_sayim = disi.groupby(["Neden", "Hasar"]).size()

            # --- yeterince sik gecen ciftleri kabul et -------------------
            kabul = cift_sayim[cift_sayim >= config.GOZLEMLENEN_MIN_ORNEK]
            gozlemlenen_ciftler = set(kabul.index)

            yaz(f"    Katalog disi farkli cift sayisi : {len(cift_sayim):,}")
            yaz(f"    Kabul esigi                     : en az "
                f"{config.GOZLEMLENEN_MIN_ORNEK} ornek")
            yaz(f"    GOZLEMLENEN olarak kabul edilen : {len(gozlemlenen_ciftler):,} cift")
            yaz(f"    Kurtarilan satir sayisi         : {int(kabul.sum()):,}")

            if gozlemlenen_ciftler:
                yaz("    En sik gozlemlenen ciftler:")
                for (n, h), adet in kabul.sort_values(ascending=False).head(8).items():
                    yaz(f"       {adet:>8,}  {n} || {h}")

            # Esigi gecemeyenler yine atilir (veri girisi hatasi olabilir)
            kabul_edilen_maske = (
                (df["Katalog_Durumu"] != "KATALOG_DISI")
                | df.set_index(["Neden", "Hasar"]).index.isin(gozlemlenen_ciftler)
            )
            onceki = len(df)
            df = df[kabul_edilen_maske]
            yaz(f"    Esigi gecemeyip atilan satir    : {onceki - len(df):,}")

            df.loc[df["Katalog_Durumu"] == "KATALOG_DISI", "Katalog_Durumu"] = "GOZLEMLENEN"

    # Genisletilmis katalogu kaydet: her cift icin kaynagi (KATALOG / GOZLEMLENEN)
    cift_kaynagi = {f"{n} || {h}": "KATALOG" for n, h in gecerli_ciftler}
    for n, h in gozlemlenen_ciftler:
        cift_kaynagi.setdefault(f"{n} || {h}", "GOZLEMLENEN")
    ortak.nesne_kaydet(cift_kaynagi, config.CIKTI_KLASORU / "cift_kaynagi.pkl")
    yaz(f"    Genisletilmis katalog: {len(cift_kaynagi):,} cift "
        f"({len(gozlemlenen_ciftler):,} tanesi gozlemlenen)")

    if not config.KATALOG_ILE_TAKAS_DUZELT:
        # Kullanici duzeltmeyi kapatmissa ham degerleri geri koy
        df["Neden"] = neden_n[df.index]
        df["Hasar"] = hasar_n[df.index]
        yaz("    [!] KATALOG_ILE_TAKAS_DUZELT=False - duzeltme uygulanmadi.")

    yaz(f"Kalan: {len(df):,}")

    # ============================================ 4) OTOMATIK CIFT ELEMESI
    ortak.alt_baslik("OTOMATIK ATANAN CIFT ELEMESI")
    yaz("Bu ciftler sistem tarafindan aciklamaya bakilmadan atanir;")
    yaz("metin ile kod arasinda gercek bir bag yok, modele verilmez.")
    for neden, hasar in config.OTOMATIK_CIFTLER:
        n = ortak.kod_normalize(neden)
        h = ortak.kod_normalize(hasar)
        maske = (df["Neden"] == n) & (df["Hasar"] == h)
        yaz(f"   {n} + {h}: {int(maske.sum()):,} satir elendi")
        df = df[~maske]
    yaz(f"Kalan: {len(df):,}")

    # ================================================== 5) KALITE FILTRESI
    ortak.alt_baslik("ACIKLAMA KALITE FILTRESI")
    if "Kalite" in df.columns:
        mevcut = df["Kalite"].astype(str).map(ortak.kod_normalize)
        yaz("Veride gorulen kalite siniflari:")
        for deger, adet in mevcut.value_counts().items():
            yaz(f"   {deger:<20} {adet:>10,}")
        kabul = {ortak.kod_normalize(k) for k in config.KABUL_EDILEN_KALITE}
        onceki = len(df)
        df = df[mevcut.isin(kabul)]
        yaz(f"Kabul edilen: {sorted(kabul)}")
        yaz(f"Elenen satir: {onceki - len(df):,}")
        if len(df) == 0:
            raise ValueError(
                "\nKalite filtresi TUM satirlari eledi!\n"
                "-> Yukaridaki 'veride gorulen kalite siniflari' listesine bakip\n"
                "   config.py icindeki KABUL_EDILEN_KALITE degerlerini birebir yazin."
            )
    else:
        yaz("Kalite sutunu tanimli degil (config.SUTUN_KALITE = None) - atlandi.")
    yaz(f"Kalan: {len(df):,}")

    # ================================================= 6) UZUNLUK FILTRESI
    ortak.alt_baslik("ACIKLAMA UZUNLUK FILTRESI")
    if config.MIN_ACIKLAMA_KARAKTER > 0:
        onceki = len(df)
        df = df[df["Aciklama"].astype(str).str.len() >= config.MIN_ACIKLAMA_KARAKTER]
        yaz(f"{config.MIN_ACIKLAMA_KARAKTER} karakterden kisa: {onceki - len(df):,} elendi")
    else:
        yaz("Karakter filtresi kapali (MIN_ACIKLAMA_KARAKTER = 0).")
        yaz("Dogru tercih: kisa ama gecerli aciklamalari kaybetmemek icin.")
    yaz(f"Kalan: {len(df):,}")

    # ================================================== 7) METIN TEMIZLEME
    ortak.alt_baslik("METIN TEMIZLEME")
    # Kelime listelerini BIR KERE oku (900 bin satirda tekrar okumak cok yavas)
    elenen = ortak.elenen_kelimeleri_oku()
    korunan = ortak.korunan_kelimeleri_oku()
    yazim = ortak.yazim_duzeltmeleri_oku()
    yaz(f"Elenen kelime sayisi   : {len(elenen)}   ({config.ELENEN_KELIMELER_DOSYASI.name})")
    yaz(f"Korunan kelime sayisi  : {len(korunan)}  ({config.KORUNAN_KELIMELER_DOSYASI.name})")
    yaz(f"Yazim duzeltme sayisi  : {len(yazim)}   ({config.YAZIM_DUZELTME_DOSYASI.name})")
    yaz("Bu listeleri duzenlemek icin: python 06_kelime_yonetimi.py")

    # --- GECIS 1: standart temizlik ---
    df["Aciklama_Islenmis"] = [
        ortak.metin_temizle(m, elenen, korunan, yazim)
        for m in df["Aciklama"]
    ]

    # --- GECIS 2: yazim duzeltme (autocorrect) ---
    # Sozluk verinin kendisinden uretilir, bu yuzden once temizlik yapilip
    # sonra kelime frekanslari sayilir, sonra duzeltme uygulanir.
    if config.AUTOCORRECT_AKTIF:
        ortak.alt_baslik("YAZIM DUZELTME (AUTOCORRECT)")
        yaz("Sozluk TDK'dan degil, VERININ KENDISINDEN uretiliyor.")
        yaz("Sebep: saha metninin buyuk kismi TDK'da olmayan kisaltmalar")
        yaz("(tee412, ybh, nt, sdk) - genel sozluk bunlari bozardi.")

        frekanslar = duzeltme.token_frekanslari_hesapla(df["Aciklama_Islenmis"])
        yaz(f"Corpustaki farkli kelime sayisi : {len(frekanslar):,}")

        duzeltici = duzeltme.Duzeltici(
            min_kelime_uzunlugu=config.AUTOCORRECT_MIN_KELIME_UZUNLUGU,
            min_aday_frekansi=config.AUTOCORRECT_MIN_ADAY_FREKANSI,
            koruma_frekansi=config.AUTOCORRECT_KORUMA_FREKANSI,
            min_frekans_orani=config.AUTOCORRECT_MIN_FREKANS_ORANI,
            spatial_esik=config.AUTOCORRECT_SPATIAL_ESIK,
            spatial_zorunlu=config.AUTOCORRECT_SPATIAL_ZORUNLU,
            katlama_korumayi_asar=config.AUTOCORRECT_KATLAMA_KORUMAYI_ASAR,
        ).sozluk_kur(frekanslar, korunan)

        ozet = duzeltici.ozet()
        yaz(f"Sozluk boyutu                   : {ozet['sozluk_boyutu']:,}")
        yaz(f"KORUMALI kelime (dokunulmaz)    : {ozet['korumali_kelime']:,}")
        yaz(f"   (corpusta en az {config.AUTOCORRECT_KORUMA_FREKANSI} kez gecenler)")
        yaz(f"Duzeltme hedefi olabilecek      : {ozet['hedef_olabilecek']:,}")
        yaz(f"Spatial model zorunlu           : {ozet['spatial_zorunlu']}")
        yaz("")
        yaz("Bir duzeltmenin uygulanmasi icin UC KOSUL birden saglanmali:")
        yaz(f"   1. kaynak kelime {config.AUTOCORRECT_KORUMA_FREKANSI} kezden az gecmis olmali")
        yaz(f"   2. hedef, kaynaktan en az {config.AUTOCORRECT_MIN_FREKANS_ORANI:.0f} kat sik olmali")
        yaz("   3. hata klavye geometrisiyle aciklanabilmeli")

        duzeltilmis, tum_degisiklikler = [], []
        for metin in df["Aciklama_Islenmis"]:
            yeni_metin, degisiklikler = duzeltici.duzelt_metin(metin)
            duzeltilmis.append(yeni_metin)
            tum_degisiklikler.extend(degisiklikler)
        df["Aciklama_Islenmis"] = duzeltilmis

        yaz(f"Toplam duzeltilen kelime        : {len(tum_degisiklikler):,}")
        if tum_degisiklikler:
            sayim = pd.DataFrame(tum_degisiklikler).value_counts().reset_index(
                name="Adet").sort_values("Adet", ascending=False)
            yaz("\nEn sik yapilan duzeltmeler:")
            for _, satir in sayim.head(15).iterrows():
                yaz(f"   {satir['Adet']:>7,}  {satir['eski']:<22} -> "
                    f"{satir['yeni']:<22} ({satir['sebep']})")
            ortak.tablo_yaz(sayim, config.DUZELTME_RAPORU)
            yaz(f"\nTam liste: {config.DUZELTME_RAPORU}")
            yaz("Bu dosyayi gozle inceleyin: yanlis bir duzeltme gorurseniz")
            yaz("o kelimeyi KORUNAN listesine ekleyin, bir daha dokunulmaz.")

        # Tahmin aninda AYNI duzelticinin kullanilmasi sart, kaydediyoruz
        ortak.nesne_kaydet(duzeltici, config.DUZELTICI_DOSYASI)
        yaz(f"Duzeltici kaydedildi: {config.DUZELTICI_DOSYASI}")
    else:
        yaz("\nAutocorrect kapali (config.AUTOCORRECT_AKTIF = False).")

    onceki = len(df)
    kelime_sayisi = df["Aciklama_Islenmis"].str.split().str.len().fillna(0)
    df = df[kelime_sayisi >= config.MIN_ACIKLAMA_KELIME]
    yaz(f"Temizlik sonrasi {config.MIN_ACIKLAMA_KELIME} kelimeden az kalan: "
        f"{onceki - len(df):,} elendi")

    yaz("\nOrnek donusum (ilk 3 satir):")
    for _, satir in df.head(3).iterrows():
        yaz(f"   HAM      : {str(satir['Aciklama'])[:70]}")
        yaz(f"   ISLENMIS : {satir['Aciklama_Islenmis'][:70]}")
        yaz("")

    # ================================================== 8) NADIR CIFT ELEME
    ortak.alt_baslik("NADIR CIFT ELEMESI")
    df["Neden_Hasar"] = df["Neden"] + " || " + df["Hasar"]
    sayim = df["Neden_Hasar"].value_counts()
    gecerli = sayim[sayim >= config.MIN_ORNEK_SAYISI].index
    onceki_cift = df["Neden_Hasar"].nunique()
    onceki = len(df)
    df = df[df["Neden_Hasar"].isin(gecerli)]
    yaz(f"Esik: en az {config.MIN_ORNEK_SAYISI} ornek")
    yaz(f"Elenen cift sayisi  : {onceki_cift - df['Neden_Hasar'].nunique()}")
    yaz(f"Elenen satir sayisi : {onceki - len(df):,}")

    # ========================================================= 9) OZET
    ortak.alt_baslik("SONUC")
    yaz(f"Baslangic satir : {baslangic:,}")
    yaz(f"Final satir     : {len(df):,}   (%{100*len(df)/baslangic:.1f} korundu)")
    yaz(f"Final cift      : {df['Neden_Hasar'].nunique()}")
    yaz(f"Farkli Neden    : {df['Neden'].nunique()}")
    yaz(f"Farkli Hasar    : {df['Hasar'].nunique()}")

    if len(df) == 0:
        raise ValueError(
            "\nTemizlik sonrasi hic satir kalmadi!\n"
            "-> Yukaridaki adimlarda hangi filtrenin her seyi eledigini bulun\n"
            "   ve config.py'de o esigi gevsetin."
        )

    yaz("\nEn sik 10 cift:")
    for cift, adet in df["Neden_Hasar"].value_counts().head(10).items():
        yaz(f"   {adet:>8,}  {cift}")

    kaydedilecek = ["Aciklama", "Aciklama_Islenmis", "Neden", "Hasar",
                    "Neden_Hasar", "Katalog_Durumu"]
    for opsiyonel in ("Siparis_No", "Siparis_Tipi", "Kaynak_Dosya"):
        if opsiyonel in df.columns:
            kaydedilecek.append(opsiyonel)

    ortak.tablo_yaz(df[kaydedilecek].reset_index(drop=True), config.VERI_TEMIZ)
    ortak.alt_baslik("KAYDEDILDI")
    yaz(f"   {config.VERI_TEMIZ}")
    yaz("")
    yaz("SIRADAKI ADIM: python 03_model_egit.py")

    ortak.rapor_yaz(config.HAZIRLIK_RAPORU, rapor)


if __name__ == "__main__":
    main()
