# -*- coding: utf-8 -*-
"""
ASAMA 01 — KATALOG HAZIRLAMA
============================

NE YAPAR
    Gecerli Neden-Hasar ciftlerinin resmi listesini okur, temizler,
    tekrarlari ayiklar ve sonraki asamalarin kullanacagi bir "kisit
    nesnesi" uretir.

NEDEN ONEMLI
    Katalog bu projenin anayasasidir. Model sadece bu listedeki
    ciftlerden birini onerebilir; disina cikamaz. Ayrica Asama 02'de
    veri setindeki takas olmus (Neden <-> Hasar) satirlari duzeltmek
    icin HAKEM olarak kullanilir.

GIRDI   veri/Dataset.xlsx  (sayfa: Neden_Hasar_Mevcut)
CIKTI   cikti/katalog.pkl        -> sonraki asamalar okur
        cikti/katalog_ozet.xlsx  -> siz gozle inceleyin

CALISTIRMA
    python 01_katalog_hazirla.py
"""

import collections

import pandas as pd

import config
import ortak

ortak.konsolu_hazirla()


def main():
    ortak.klasorleri_hazirla()
    rapor = []

    def yaz(satir=""):
        print(satir)
        rapor.append(satir)

    ortak.baslik("ASAMA 01 - KATALOG HAZIRLAMA")

    # ---------------------------------------------------------------- oku
    yaz(f"Katalog dosyasi : {config.KATALOG_DOSYASI}")
    yaz(f"Sayfa           : {config.KATALOG_SAYFASI}")

    try:
        ham = pd.read_excel(config.KATALOG_DOSYASI,
                            sheet_name=config.KATALOG_SAYFASI)
    except FileNotFoundError:
        raise FileNotFoundError(
            f"\nKatalog dosyasi bulunamadi: {config.KATALOG_DOSYASI}\n"
            f"-> Dataset.xlsx dosyasini 'veri' klasorune kopyalayin."
        )
    except ValueError:
        # Sayfa adi yanlissa hangi sayfalarin oldugunu goster
        mevcut = pd.ExcelFile(config.KATALOG_DOSYASI).sheet_names
        raise ValueError(
            f"\n'{config.KATALOG_SAYFASI}' adinda bir sayfa yok.\n"
            f"Dosyadaki sayfalar: {mevcut}\n"
            f"-> config.py icindeki KATALOG_SAYFASI ayarini duzeltin."
        )

    ortak.sutun_kontrol(
        ham,
        [config.KAT_SUTUN_NEDEN, config.KAT_SUTUN_HASAR],
        "Katalog",
    )
    yaz(f"Ham katalog satiri : {len(ham):,}")

    # ------------------------------------------------------- normalize et
    # Ayni kod farkli yerlerde farkli yazilmis olabilir; tek forma getiriyoruz.
    kat = pd.DataFrame({
        "Neden": ham[config.KAT_SUTUN_NEDEN].map(ortak.kod_normalize),
        "Hasar": ham[config.KAT_SUTUN_HASAR].map(ortak.kod_normalize),
    })

    # Istege bagli hiyerarsi sutunlari (varsa tasi)
    for kaynak, hedef in ((config.KAT_SUTUN_TUR, "Katalog_Turu"),
                          (config.KAT_SUTUN_KOD, "Siparis_Tipi")):
        if kaynak in ham.columns:
            kat[hedef] = ham[kaynak].map(ortak.kod_normalize)

    # Bos satirlari at
    onceki = len(kat)
    kat = kat[(kat["Neden"] != "") & (kat["Hasar"] != "")]
    if onceki != len(kat):
        yaz(f"Bos Neden/Hasar iceren satir atildi : {onceki - len(kat):,}")

    # ------------------------------------------------------ tekrarlari at
    # Ayni Neden-Hasar cifti farkli katalog turu veya kod aciklamasi
    # altinda bulunabilir. Bu nedenle yalnizca Neden-Hasar'a gore
    # tekillestirmek hiyerarsi bilgisini kaybettirir.
    tekillik_sutunlari = [
        sutun
        for sutun in ("Katalog_Turu", "Siparis_Tipi", "Neden", "Hasar")
        if sutun in kat.columns
    ]

    kat_tekil = (
        kat.drop_duplicates(subset=tekillik_sutunlari)
        .reset_index(drop=True)
    )

    yaz(f"Tekrar eden satir  : {len(kat) - len(kat_tekil):,}")

    kat_tekil["Cift"] = kat_tekil["Neden"] + " || " + kat_tekil["Hasar"]

    # ------------------------------------------------------------ ozetle
    ortak.alt_baslik("KATALOG OZETI")
    yaz(f"Benzersiz Neden-Hasar cifti : {len(kat_tekil):,}")
    yaz(f"Farkli Neden sayisi         : {kat_tekil['Neden'].nunique()}")
    yaz(f"Farkli Hasar sayisi         : {kat_tekil['Hasar'].nunique()}")

    teorik = kat_tekil["Neden"].nunique() * kat_tekil["Hasar"].nunique()
    yaz(f"Teorik kombinasyon sayisi   : {teorik:,}")
    yaz(f"Katalogun izin verdigi oran : %{100 * len(kat_tekil) / teorik:.1f}")
    yaz("  (Katalog gercek bir kisit: mumkun kombinasyonlarin sadece")
    yaz("   bu kadarina izin veriyor. Model geri kalanini asla oneremez.)")

    # ------------------------------------ siparis tipine gore aday sayisi
    if "Siparis_Tipi" in kat_tekil.columns:
        ortak.alt_baslik("SIPARIS TIPINE GORE ADAY SAYISI")
        yaz("Siparis tipi kayit aninda biliniyorsa, model 897 aday yerine")
        yaz("sadece o tipin adaylari arasindan secer. Bedava dogruluk kazanci:")
        sayim = (kat_tekil.groupby("Siparis_Tipi")["Cift"]
                 .nunique().sort_values(ascending=False))
        for tip, adet in sayim.items():
            yaz(f"   {tip:<32} {adet:>5} aday")

    # ------------------------------------------- iki yonlu belirsiz cifler
    # Hem (A,B) hem (B,A) katalogda geceriyse, Asama 02'deki takas
    # duzeltmesi bu satirlarda karar veremez. Onceden tespit edip uyaralim.
    ciftler = set(zip(kat_tekil["Neden"], kat_tekil["Hasar"]))
    belirsiz = {(a, b) for (a, b) in ciftler if (b, a) in ciftler}
    ortak.alt_baslik("IKI YONLU (BELIRSIZ) CIFTLER")
    if belirsiz:
        yaz(f"{len(belirsiz)} adet cift hem duz hem ters yonde gecerli.")
        yaz("Bu satirlarda takas duzeltmesi karar veremez, oldugu gibi birakilir:")
        for a, b in sorted(belirsiz)[:20]:
            yaz(f"   {a}  <->  {b}")
    else:
        yaz("Yok. Takas duzeltmesi her satirda tek bir karara varabilir.")

    # --------------------------------------------- en zengin/fakir nedenler
    ortak.alt_baslik("NEDEN BASINA HASAR SAYISI")
    neden_sayim = collections.Counter(n for n, _ in ciftler)
    ortalama = sum(neden_sayim.values()) / len(neden_sayim)
    yaz(f"Ortalama: {ortalama:.1f} hasar/neden")
    yaz("En genis 5 neden (en zor ayrim yapilacaklar):")
    for neden, adet in neden_sayim.most_common(5):
        yaz(f"   {neden:<40} {adet:>3} hasar")

    # ------------------------------------------------------------ kaydet
    kisit = {
        "ciftler": ciftler,
        "ciftler_siki": {
            (
                ortak.kod_siki_anahtar(n),
                ortak.kod_siki_anahtar(h),
            ): (n, h)
            for n, h in ciftler
        },
        "belirsiz_ciftler": belirsiz,
        "nedenler": sorted(kat_tekil["Neden"].unique()),
        "hasarlar": sorted(kat_tekil["Hasar"].unique()),
        "tablo": kat_tekil,
    }

    # ------------------------------------------------ hiyerarsik aday havuzlari

    # Eski sistemle uyumluluk:
    # Yalnizca kod aciklamasina gore izinli ciftler.
    if "Siparis_Tipi" in kat_tekil.columns:
        tip_dolu = kat_tekil[
            kat_tekil["Siparis_Tipi"] != ""
        ]

        kisit["tipe_gore_ciftler"] = {
            tip: set(zip(alt["Neden"], alt["Hasar"]))
            for tip, alt in tip_dolu.groupby("Siparis_Tipi")
        }

    # Yeni sistem:
    # Katalog turu + kod aciklamasi birlikte kullanilir.
    if (
        "Katalog_Turu" in kat_tekil.columns
        and "Siparis_Tipi" in kat_tekil.columns
    ):
        hiyerarsi = kat_tekil[
            (kat_tekil["Katalog_Turu"] != "")
            & (kat_tekil["Siparis_Tipi"] != "")
        ].copy()

        # (Katalog turu, kod aciklamasi)
        # -> izinli neden-hasar ciftleri
        kisit["tur_ve_tipe_gore_ciftler"] = {
            (katalog_turu, siparis_tipi): set(
                zip(alt["Neden"], alt["Hasar"])
            )
            for (katalog_turu, siparis_tipi), alt
            in hiyerarsi.groupby(
                ["Katalog_Turu", "Siparis_Tipi"]
            )
        }

        # Arayuzde ilk secim icin katalog turleri
        kisit["katalog_turleri"] = sorted(
            hiyerarsi["Katalog_Turu"].unique()
        )

        # Bir katalog turu secildiginde yalnizca ona ait
        # kod aciklamalarini gostermek icin
        kisit["katalog_turune_gore_tipler"] = {
            katalog_turu: sorted(
                alt["Siparis_Tipi"].unique()
            )
            for katalog_turu, alt
            in hiyerarsi.groupby("Katalog_Turu")
        }

    # Kaydetme islemleri her durumda calismali.
    ortak.nesne_kaydet(kisit, config.KATALOG_CIKTI)
    ortak.tablo_yaz(
        kat_tekil.drop(columns=["Cift"]),
        config.KATALOG_EXCEL,
    )

    ortak.alt_baslik("KAYDEDILDI")
    yaz(
        f"   {config.KATALOG_CIKTI}   "
        "(sonraki asamalar okur)"
    )
    yaz(
        f"   {config.KATALOG_EXCEL}   "
        "(gozle inceleyin)"
    )
    yaz("")
    yaz("SIRADAKI ADIM: python 02_veri_hazirla.py")

    ortak.rapor_yaz(
        config.CIKTI_KLASORU / "01_katalog_raporu.txt",
        rapor,
    )


if __name__ == "__main__":
    main()
