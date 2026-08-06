# -*- coding: utf-8 -*-
"""
ASAMA 15 — CROSS-ENCODER EGITIM VERISI HAZIRLAMA
=================================================

NE YAPAR
    1. Doğru eğitim dosyasındaki tam kayıtları pozitif örnek yapar.
    2. Her pozitif kayıt için aynı katalog havuzundan zor negatifler üretir.
    3. EE ekibinin reddettiği açıklama-neden-hasar kayıtlarını, bağlamı
       bulunabildiği ölçüde gerçek negatif olarak ekler.
    4. Aynı açıklamanın eğitim ve test tarafına düşmesini engeller.
    5. Cross-Encoder eğitimi için iki metin + label biçiminde CSV üretir.

GIRDI
    veri/ai_egitim_verisi.xlsx
    veri/reddedilen_aciklama_eslesmeleri.xlsx
    cikti/katalog.pkl

CIKTI
    cikti/crossencoder_egitim.csv
    cikti/crossencoder_test.csv
    cikti/15_crossencoder_veri_raporu.txt
    cikti/15_crossencoder_eslesmeyen_redler.csv
    cikti/15_crossencoder_ornekler.xlsx

CALISTIRMA
    python3 15_crossencoder_veri_hazirla.py
"""

import random
import re
import unicodedata
from collections import defaultdict
from pathlib import Path

import pandas as pd
from sklearn.model_selection import GroupShuffleSplit

import config
import ortak
from semantik_v2 import SemantikV2


# --------------------------------------------------------------------------
# DOSYALAR
# --------------------------------------------------------------------------

DOGRU_DOSYA = config.ANA_VERI_DOSYASI
RED_DOSYA = (
    config.VERI_KLASORU
    / "reddedilen_aciklama_eslesmeleri.xlsx"
)

EGITIM_CSV = config.CIKTI_KLASORU / "crossencoder_egitim.csv"
TEST_CSV = config.CIKTI_KLASORU / "crossencoder_test.csv"
RAPOR_TXT = config.CIKTI_KLASORU / "15_crossencoder_veri_raporu.txt"
ESLESMEYEN_REDLER_CSV = (
    config.CIKTI_KLASORU
    / "15_crossencoder_eslesmeyen_redler.csv"
)
ORNEKLER_XLSX = (
    config.CIKTI_KLASORU
    / "15_crossencoder_ornekler.xlsx"
)


# --------------------------------------------------------------------------
# AYARLAR
# --------------------------------------------------------------------------

TEST_ORANI = getattr(config, "TEST_ORANI", 0.20)
RASTGELE_TOHUM = getattr(config, "RASTGELE_TOHUM", 42)

# Her doğru kayıt için üretilecek zor yanlış sayısı.
HARD_NEGATIF_SAYISI = 3

# Aynı açıklamanın çok fazla yinelenmesi varsa veri büyümesini sınırlar.
# None yapılırsa sınır uygulanmaz.
AYNI_SORGU_AZAMI = 20


# --------------------------------------------------------------------------
# METIN YARDIMCILARI
# --------------------------------------------------------------------------

def metni_temizle(deger):
    if pd.isna(deger):
        return ""

    metin = str(deger)
    metin = metin.replace("\n", " ").replace("\r", " ")
    metin = re.sub(r"\s+", " ", metin).strip()
    return metin


def metni_normalize_et(deger):
    """
    Grup ayırma ve eşleştirme için Türkçe karakterlerden bağımsız,
    küçük harfli karşılaştırma anahtarı üretir.
    """
    metin = metni_temizle(deger).casefold()
    metin = unicodedata.normalize("NFKD", metin)
    metin = "".join(
        karakter
        for karakter in metin
        if not unicodedata.combining(karakter)
    )
    metin = re.sub(r"[^a-z0-9]+", " ", metin)
    return re.sub(r"\s+", " ", metin).strip()


def wfm_on_ekini_kaldir(deger):
    """
    Veri dosyasındaki 'WFM -' önekini kaldırır.

    Örnek:
        WFM -YA- BİNA   -> YA- BİNA
        WFM -YP- PLANLI KESİNTİ -> YP- PLANLI KESİNTİ
    """
    metin = metni_temizle(deger)
    metin = re.sub(
        r"^\s*WFM\s*[-–—:]*\s*",
        "",
        metin,
        flags=re.IGNORECASE,
    )
    return metin


def kod_normalize_et(deger):
    """
    Kod açıklamalarını karşılaştırma anahtarına çevirir.

    WFM önekini, boşlukları ve noktalama farklarını kaldırır.
    """
    metin = wfm_on_ekini_kaldir(deger)
    return metni_normalize_et(metin).upper().replace(" ", "")


def katalog_turu_normalize_et(deger):
    """
    Katalog türlerini karşılaştırma anahtarına çevirir.

    Örnek:
        WFM -YA- BİNA
        YA- BİNA
        YA-BİNA
    üçü de YABINA olur.
    """
    metin = wfm_on_ekini_kaldir(deger)
    return metni_normalize_et(metin).upper().replace(" ", "")


def sorgu_metni_olustur(aciklama, kod_aciklamasi, katalog_turu):
    return (
        f"Kod açıklaması: {metni_temizle(kod_aciklamasi)}. "
        f"Katalog türü: {metni_temizle(katalog_turu)}. "
        f"Saha açıklaması: {metni_temizle(aciklama)}."
    )


def aday_metni_olustur(neden, hasar):
    """
    Semantik V2'de tanımlanan doğal dil açıklamalarını kullanır.
    """
    neden_metni = SemantikV2.neden_metni(metni_temizle(neden))
    hasar_metni = SemantikV2.hasar_metni(metni_temizle(hasar))
    return f"{neden_metni} {hasar_metni}"


def cift_anahtari(neden, hasar):
    return (
        kod_normalize_et(neden),
        kod_normalize_et(hasar),
    )


KOD_AILELERI = ("YA", "YB", "YK", "YL", "YP", "YY")


def kod_ailesi_bul(*degerler):
    """
    WFM metinlerinden veya katalog adlarından ana kod ailesini çıkarır.

    Örnek:
        WFM -YA- BİNA                         -> YA
        WFM -YP- PLANLI KESİNTİ              -> YP
        WFM - YR-YS-YT- BAKIM                -> None
        YY- SCADA VE ŞEBEKE YÖNETİM          -> YY

    YR/YS/YT/YN katalog.pkl içinde aday havuzu bulunmadığı için burada
    bilinçli olarak eşlenmez.
    """
    for deger in degerler:
        metin = wfm_on_ekini_kaldir(deger).upper()
        metin = unicodedata.normalize("NFKD", metin)
        metin = "".join(
            karakter
            for karakter in metin
            if not unicodedata.combining(karakter)
        )

        eslesme = re.search(
            r"(?:^|[^A-Z0-9])(YA|YB|YK|YL|YP|YY)(?:[^A-Z0-9]|$)",
            metin,
        )

        if eslesme:
            return eslesme.group(1)

    return None


# --------------------------------------------------------------------------
# KATALOG HAVUZU
# --------------------------------------------------------------------------

def katalog_havuzlarini_hazirla(kisit):
    """
    Üç seviyeli aday havuzu oluşturur:

    1. hiyerarsi:
       katalog türü + kod açıklaması

    2. tipe_gore:
       yalnızca kod açıklaması

    3. aileye_gore:
       YA, YB, YK, YL, YP veya YY kod ailesi

    Kod ailesi geri dönüşü, veri dosyasındaki WFM isimleri katalogdaki
    başlıklarla birebir aynı olmadığında kullanılır.
    """
    hiyerarsi_havuzlari = {}
    tipe_gore_havuzlar = {}
    aileye_gore_kumeler = defaultdict(set)

    ham_hiyerarsi = kisit.get("tur_ve_tipe_gore_ciftler", {})

    for anahtar, ciftler in ham_hiyerarsi.items():
        if not isinstance(anahtar, tuple) or len(anahtar) != 2:
            continue

        katalog_turu, kod_aciklamasi = anahtar

        temiz_ciftler = {
            (metni_temizle(neden), metni_temizle(hasar))
            for neden, hasar in ciftler
            if metni_temizle(neden) and metni_temizle(hasar)
        }

        norm_anahtar = (
            katalog_turu_normalize_et(katalog_turu),
            kod_normalize_et(kod_aciklamasi),
        )

        hiyerarsi_havuzlari[norm_anahtar] = sorted(temiz_ciftler)

        aile = kod_ailesi_bul(
            katalog_turu,
            kod_aciklamasi,
        )
        if aile:
            aileye_gore_kumeler[aile].update(temiz_ciftler)

    ham_tipe_gore = kisit.get("tipe_gore_ciftler", {})

    for kod_aciklamasi, ciftler in ham_tipe_gore.items():
        temiz_ciftler = {
            (metni_temizle(neden), metni_temizle(hasar))
            for neden, hasar in ciftler
            if metni_temizle(neden) and metni_temizle(hasar)
        }

        tipe_gore_havuzlar[
            kod_normalize_et(kod_aciklamasi)
        ] = sorted(temiz_ciftler)

        aile = kod_ailesi_bul(kod_aciklamasi)
        if aile:
            aileye_gore_kumeler[aile].update(temiz_ciftler)

    aileye_gore_havuzlar = {
        aile: sorted(ciftler)
        for aile, ciftler in aileye_gore_kumeler.items()
    }

    return {
        "hiyerarsi": hiyerarsi_havuzlari,
        "tipe_gore": tipe_gore_havuzlar,
        "aileye_gore": aileye_gore_havuzlar,
    }


def aday_havuzu_bul(
    havuzlar,
    katalog_turu,
    kod_aciklamasi,
):
    """
    Aday havuzunu öncelik sırasıyla bulur:

    1. Katalog türü + kod açıklaması
    2. Yalnızca kod açıklaması
    3. YA/YB/YK/YL/YP/YY kod ailesi

    Dönüş:
        (aday_listesi, eslesme_yontemi)
    """
    tur_anahtari = katalog_turu_normalize_et(katalog_turu)
    kod_anahtari = kod_normalize_et(kod_aciklamasi)

    adaylar = havuzlar["hiyerarsi"].get(
        (tur_anahtari, kod_anahtari)
    )

    if adaylar:
        return list(adaylar), "hiyerarsi"

    adaylar = havuzlar["tipe_gore"].get(kod_anahtari)

    if adaylar:
        return list(adaylar), "kod_aciklamasi"

    aile = kod_ailesi_bul(
        kod_aciklamasi,
        katalog_turu,
    )

    if aile:
        adaylar = havuzlar["aileye_gore"].get(aile)

        if adaylar:
            return list(adaylar), f"kod_ailesi_{aile}"

    return [], "bulunamadi"


# --------------------------------------------------------------------------
# HARD NEGATIVE URETIMI
# --------------------------------------------------------------------------

def hard_negatifleri_sec(
    dogru_neden,
    dogru_hasar,
    aday_havuzu,
    rastgele_ureteci,
    adet=3,
):
    """
    Öncelik sırası:
        1. Aynı hasar + farklı neden
        2. Aynı neden + farklı hasar
        3. Tamamen farklı katalog adayı
    """
    dogru_anahtar = cift_anahtari(dogru_neden, dogru_hasar)

    gecerli_adaylar = [
        (neden, hasar)
        for neden, hasar in aday_havuzu
        if cift_anahtari(neden, hasar) != dogru_anahtar
    ]

    if not gecerli_adaylar:
        return []

    ayni_hasar = [
        (neden, hasar)
        for neden, hasar in gecerli_adaylar
        if kod_normalize_et(hasar) == kod_normalize_et(dogru_hasar)
    ]

    ayni_neden = [
        (neden, hasar)
        for neden, hasar in gecerli_adaylar
        if kod_normalize_et(neden) == kod_normalize_et(dogru_neden)
    ]

    diger = [
        (neden, hasar)
        for neden, hasar in gecerli_adaylar
        if (neden, hasar) not in ayni_hasar
        and (neden, hasar) not in ayni_neden
    ]

    secilenler = []

    for grup in (ayni_hasar, ayni_neden, diger):
        if grup and len(secilenler) < adet:
            rastgele_ureteci.shuffle(grup)
            secilenler.append(grup[0])

    kalan_adet = adet - len(secilenler)

    if kalan_adet > 0:
        kalanlar = [
            aday
            for aday in gecerli_adaylar
            if aday not in secilenler
        ]
        rastgele_ureteci.shuffle(kalanlar)
        secilenler.extend(kalanlar[:kalan_adet])

    # Aynı adayın iki kez gelmesini engelle.
    benzersiz = []
    gorulen = set()

    for neden, hasar in secilenler:
        anahtar = cift_anahtari(neden, hasar)
        if anahtar in gorulen:
            continue
        gorulen.add(anahtar)
        benzersiz.append((neden, hasar))

    return benzersiz[:adet]


# --------------------------------------------------------------------------
# VERI HAZIRLAMA
# --------------------------------------------------------------------------

def dogru_veriyi_oku():
    df = pd.read_excel(DOGRU_DOSYA)

    gerekli = [
        "Açıklama",
        "NEDEN",
        "HASAR",
        "Katalog türü",
        "Kod açıklaması",
    ]

    ortak.sutun_kontrol(
        df,
        gerekli,
        "Doğru Cross-Encoder verisi",
    )

    df = df.dropna(subset=gerekli).copy()

    for sutun in gerekli:
        df[sutun] = df[sutun].map(metni_temizle)

    df = df[
        (df["Açıklama"] != "")
        & (df["NEDEN"] != "")
        & (df["HASAR"] != "")
        & (df["Katalog türü"] != "")
        & (df["Kod açıklaması"] != "")
    ].copy()

    df["Aciklama_Grubu"] = df["Açıklama"].map(
        metni_normalize_et
    )

    # Tam aynı kayıtları kaldır.
    df = df.drop_duplicates(
        subset=[
            "Aciklama_Grubu",
            "NEDEN",
            "HASAR",
            "Katalog türü",
            "Kod açıklaması",
        ]
    ).reset_index(drop=True)

    return df


def red_veriyi_oku():
    df = pd.read_excel(RED_DOSYA)

    gerekli = ["Aciklama", "Neden", "Hasar"]

    ortak.sutun_kontrol(
        df,
        gerekli,
        "Reddedilen Cross-Encoder verisi",
    )

    df = df.dropna(subset=gerekli).copy()

    for sutun in gerekli:
        df[sutun] = df[sutun].map(metni_temizle)

    df = df[
        (df["Aciklama"] != "")
        & (df["Neden"] != "")
        & (df["Hasar"] != "")
    ].copy()

    df["Aciklama_Grubu"] = df["Aciklama"].map(
        metni_normalize_et
    )

    df = df.drop_duplicates(
        subset=["Aciklama_Grubu", "Neden", "Hasar"]
    ).reset_index(drop=True)

    return df


def aciklama_baglam_haritasi_olustur(dogru_df):
    """
    Reddedilen dosyada katalog türü ve kod açıklaması bulunmadığı için,
    aynı açıklamanın doğru dosyadaki bağlamını kullanır.
    """
    harita = defaultdict(list)

    for _, satir in dogru_df.iterrows():
        harita[satir["Aciklama_Grubu"]].append({
            "Aciklama": satir["Açıklama"],
            "Katalog_Turu": satir["Katalog türü"],
            "Kod_Aciklamasi": satir["Kod açıklaması"],
            "Dogru_Neden": satir["NEDEN"],
            "Dogru_Hasar": satir["HASAR"],
        })

    return harita


def ornek_ekle(
    liste,
    sorgu,
    aday,
    label,
    kaynak,
    aciklama_grubu,
    aciklama,
    kod_aciklamasi,
    katalog_turu,
    neden,
    hasar,
):
    liste.append({
        "sorgu": sorgu,
        "aday": aday,
        "label": int(label),
        "kaynak": kaynak,
        "aciklama_grubu": aciklama_grubu,
        "aciklama": aciklama,
        "kod_aciklamasi": kod_aciklamasi,
        "katalog_turu": katalog_turu,
        "neden": neden,
        "hasar": hasar,
    })


def veri_setini_olustur(
    dogru_df,
    red_df,
    katalog_havuzlari,
):
    rastgele_ureteci = random.Random(RASTGELE_TOHUM)
    ornekler = []

    # Aynı sorgunun aşırı çoğalmasını denetlemek için sayaç.
    sorgu_sayaci = defaultdict(int)

    hard_negatif_uretilemeyen = 0
    katalog_havuzu_bulunamayan = 0
    havuz_eslesme_yontemleri = defaultdict(int)

    # -------------------------------------------------------------- pozitifler
    for _, satir in dogru_df.iterrows():
        grup = satir["Aciklama_Grubu"]

        if (
            AYNI_SORGU_AZAMI is not None
            and sorgu_sayaci[grup] >= AYNI_SORGU_AZAMI
        ):
            continue

        sorgu = sorgu_metni_olustur(
            satir["Açıklama"],
            satir["Kod açıklaması"],
            satir["Katalog türü"],
        )

        pozitif_aday = aday_metni_olustur(
            satir["NEDEN"],
            satir["HASAR"],
        )

        ornek_ekle(
            ornekler,
            sorgu,
            pozitif_aday,
            1,
            "dogru",
            grup,
            satir["Açıklama"],
            satir["Kod açıklaması"],
            satir["Katalog türü"],
            satir["NEDEN"],
            satir["HASAR"],
        )

        sorgu_sayaci[grup] += 1

        aday_havuzu, eslesme_yontemi = aday_havuzu_bul(
            katalog_havuzlari,
            satir["Katalog türü"],
            satir["Kod açıklaması"],
        )

        havuz_eslesme_yontemleri[eslesme_yontemi] += 1

        if not aday_havuzu:
            katalog_havuzu_bulunamayan += 1
            continue

        negatifler = hard_negatifleri_sec(
            satir["NEDEN"],
            satir["HASAR"],
            aday_havuzu,
            rastgele_ureteci,
            adet=HARD_NEGATIF_SAYISI,
        )

        if not negatifler:
            hard_negatif_uretilemeyen += 1
            continue

        for negatif_neden, negatif_hasar in negatifler:
            negatif_aday = aday_metni_olustur(
                negatif_neden,
                negatif_hasar,
            )

            ornek_ekle(
                ornekler,
                sorgu,
                negatif_aday,
                0,
                "hard_negative",
                grup,
                satir["Açıklama"],
                satir["Kod açıklaması"],
                satir["Katalog türü"],
                negatif_neden,
                negatif_hasar,
            )

    # ---------------------------------------------------------- EE red kayıtlar
    baglam_haritasi = aciklama_baglam_haritasi_olustur(
        dogru_df
    )

    eslesmeyen_redler = []
    eklenen_ee_red = 0
    celiskili_red = 0

    for _, red_satir in red_df.iterrows():
        grup = red_satir["Aciklama_Grubu"]
        baglamlar = baglam_haritasi.get(grup, [])

        if not baglamlar:
            eslesmeyen_redler.append(
                red_satir.to_dict()
            )
            continue

        # Aynı açıklama birden fazla bağlamda varsa ilk benzersiz bağlamı kullan.
        gorulen_baglam = set()

        for baglam in baglamlar:
            baglam_anahtari = (
                baglam["Katalog_Turu"],
                baglam["Kod_Aciklamasi"],
            )

            if baglam_anahtari in gorulen_baglam:
                continue

            gorulen_baglam.add(baglam_anahtari)

            # Reddedilen çift aynı açıklamanın bilinen doğru çiftlerinden biriyse
            # çelişkili kayıt olarak dışarıda bırak.
            ayni_aciklamanin_dogru_ciftleri = {
                cift_anahtari(
                    b["Dogru_Neden"],
                    b["Dogru_Hasar"],
                )
                for b in baglamlar
            }

            red_cifti = cift_anahtari(
                red_satir["Neden"],
                red_satir["Hasar"],
            )

            if red_cifti in ayni_aciklamanin_dogru_ciftleri:
                celiskili_red += 1
                continue

            sorgu = sorgu_metni_olustur(
                baglam["Aciklama"],
                baglam["Kod_Aciklamasi"],
                baglam["Katalog_Turu"],
            )

            aday = aday_metni_olustur(
                red_satir["Neden"],
                red_satir["Hasar"],
            )

            ornek_ekle(
                ornekler,
                sorgu,
                aday,
                0,
                "ee_red",
                grup,
                baglam["Aciklama"],
                baglam["Kod_Aciklamasi"],
                baglam["Katalog_Turu"],
                red_satir["Neden"],
                red_satir["Hasar"],
            )

            eklenen_ee_red += 1
            break

    veri = pd.DataFrame(ornekler)

    # Aynı sorgu + aynı aday + aynı label tekrarlarını kaldır.
    veri = veri.drop_duplicates(
        subset=["sorgu", "aday", "label"]
    ).reset_index(drop=True)

    istatistik = {
        "hard_negatif_uretilemeyen": hard_negatif_uretilemeyen,
        "katalog_havuzu_bulunamayan": katalog_havuzu_bulunamayan,
        "eklenen_ee_red": eklenen_ee_red,
        "eslesmeyen_ee_red": len(eslesmeyen_redler),
        "celiskili_ee_red": celiskili_red,
        "havuz_eslesme_yontemleri": dict(havuz_eslesme_yontemleri),
    }

    eslesmeyen_df = pd.DataFrame(eslesmeyen_redler)

    return veri, eslesmeyen_df, istatistik


def grup_bazli_bol(veri):
    """
    Aynı açıklama grubunun hem eğitim hem test tarafına düşmesini engeller.
    """
    ayirici = GroupShuffleSplit(
        n_splits=1,
        test_size=TEST_ORANI,
        random_state=RASTGELE_TOHUM,
    )

    indeks_egitim, indeks_test = next(
        ayirici.split(
            veri,
            y=veri["label"],
            groups=veri["aciklama_grubu"],
        )
    )

    egitim = veri.iloc[indeks_egitim].copy()
    test = veri.iloc[indeks_test].copy()

    return (
        egitim.reset_index(drop=True),
        test.reset_index(drop=True),
    )


# --------------------------------------------------------------------------
# MAIN
# --------------------------------------------------------------------------

def main():
    ortak.klasorleri_hazirla()
    ortak.baslik("ASAMA 15 - CROSS-ENCODER VERISI HAZIRLAMA")

    print(f"Doğru dosya     : {DOGRU_DOSYA}")
    print(f"Reddedilen dosya: {RED_DOSYA}")

    dogru_df = dogru_veriyi_oku()
    red_df = red_veriyi_oku()

    print(f"\nTam doğru kayıt : {len(dogru_df):,}")
    print(f"Temiz red kayıt : {len(red_df):,}")

    kisit = ortak.nesne_yukle(
        config.KATALOG_CIKTI
    )
    katalog_havuzlari = katalog_havuzlarini_hazirla(
        kisit
    )

    veri, eslesmeyen_redler, istatistik = veri_setini_olustur(
        dogru_df,
        red_df,
        katalog_havuzlari,
    )

    egitim, test = grup_bazli_bol(veri)

    # Cross-Encoder eğitiminde gerekli temel sütunlar ilk sırada.
    temel_sutunlar = [
        "sorgu",
        "aday",
        "label",
        "kaynak",
        "aciklama_grubu",
        "aciklama",
        "kod_aciklamasi",
        "katalog_turu",
        "neden",
        "hasar",
    ]

    egitim = egitim[temel_sutunlar]
    test = test[temel_sutunlar]

    egitim.to_csv(
        EGITIM_CSV,
        index=False,
        encoding="utf-8-sig",
    )
    test.to_csv(
        TEST_CSV,
        index=False,
        encoding="utf-8-sig",
    )

    eslesmeyen_redler.to_csv(
        ESLESMEYEN_REDLER_CSV,
        index=False,
        encoding="utf-8-sig",
    )

    # Görsel inceleme için küçük örnek Excel.
    with pd.ExcelWriter(
        ORNEKLER_XLSX,
        engine="openpyxl",
    ) as yazici:
        egitim.head(250).to_excel(
            yazici,
            sheet_name="Egitim_Ornekleri",
            index=False,
        )
        test.head(250).to_excel(
            yazici,
            sheet_name="Test_Ornekleri",
            index=False,
        )
        eslesmeyen_redler.head(250).to_excel(
            yazici,
            sheet_name="Eslesmeyen_Redler",
            index=False,
        )

    egitim_gruplari = set(
        egitim["aciklama_grubu"]
    )
    test_gruplari = set(
        test["aciklama_grubu"]
    )
    grup_kesisimi = egitim_gruplari & test_gruplari

    rapor = [
        "CROSS-ENCODER VERI HAZIRLAMA RAPORU",
        "=" * 75,
        "",
        f"Doğru tam kayıt              : {len(dogru_df):,}",
        f"Temiz reddedilen kayıt       : {len(red_df):,}",
        f"Toplam üretilen örnek        : {len(veri):,}",
        f"Eğitim örneği                : {len(egitim):,}",
        f"Test örneği                  : {len(test):,}",
        "",
        f"Pozitif örnek                : {(veri['label'] == 1).sum():,}",
        f"Negatif örnek                : {(veri['label'] == 0).sum():,}",
        f"Hard negative                : {(veri['kaynak'] == 'hard_negative').sum():,}",
        f"EE reddedilen                : {(veri['kaynak'] == 'ee_red').sum():,}",
        "",
        f"Bağlamı bulunamayan EE red   : {istatistik['eslesmeyen_ee_red']:,}",
        f"Çelişkili olduğu için dışlanan: {istatistik['celiskili_ee_red']:,}",
        f"Katalog havuzu bulunamayan   : {istatistik['katalog_havuzu_bulunamayan']:,}",
        f"Negatif üretilemeyen kayıt   : {istatistik['hard_negatif_uretilemeyen']:,}",
        "",
        "Aday havuzu eşleşme yöntemleri:",
        pd.Series(
            istatistik["havuz_eslesme_yontemleri"],
            dtype="int64",
        ).sort_values(ascending=False).to_string(),
        "",
        f"Eğitim açıklama grubu        : {len(egitim_gruplari):,}",
        f"Test açıklama grubu          : {len(test_gruplari):,}",
        f"Grup kesişimi                : {len(grup_kesisimi):,}",
        "",
        "Kaynak dağılımı:",
        veri["kaynak"].value_counts().to_string(),
        "",
        "Label dağılımı:",
        veri["label"].value_counts().sort_index().to_string(),
        "",
        f"Eğitim CSV: {EGITIM_CSV}",
        f"Test CSV   : {TEST_CSV}",
        f"Red raporu : {ESLESMEYEN_REDLER_CSV}",
        f"Örnek Excel: {ORNEKLER_XLSX}",
    ]

    RAPOR_TXT.write_text(
        "\n".join(rapor),
        encoding="utf-8",
    )

    print()
    print("\n".join(rapor))


if __name__ == "__main__":
    main()