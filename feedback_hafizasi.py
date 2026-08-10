# -*- coding: utf-8 -*-

"""
feedback_hafizasi.py
====================

Kullanıcının daha önce doğruladığı seçimlerden yararlanır.

AMAÇ
----
Aynı veya çok benzer bir açıklama yeniden geldiğinde,
geçmiş insan doğrulamalarını tahmin motoruna destek sinyali
olarak vermek.

ÖNEMLİ
------
Bu katman modeli yeniden eğitmez.

Kaynak:
    kayit/secim_gunlugu.csv

Feedback türleri aynı güvenilirlikte kabul edilmez:

    1) MANUEL
       secilen_sira == 0

       Kullanıcı doğru cevap Top-K'de olmadığı için
       Neden ve Hasar'ı kendisi seçmiştir.

       En güçlü feedback türüdür.

    2) TOP_K
       Kullanıcı modelin önerdiği seçeneklerden birini seçmiştir.

       Değerlidir ancak kullanıcı sadece öneriyi kabul etmiş olabilir.

    3) TOP_K_KESIF
       Keşif modunda önerilerin sırası bilinçli karıştırılmıştır.

       En düşük ağırlıklı feedback türüdür.
"""

from difflib import SequenceMatcher

import numpy as np
import pandas as pd

import config
import ortak


# ==========================================================================
# AYARLAR
# ==========================================================================

MIN_BENZERLIK = getattr(config, "FEEDBACK_MIN_BENZERLIK", 0.72)
GUCLU_BENZERLIK = getattr(config, "FEEDBACK_GUCLU_BENZERLIK", 0.90)

# Bir etiketi destekleyen minimum geçmiş kayıt.
MIN_DESTEK = 1


# ==========================================================================
# FEEDBACK KAYNAK AĞIRLIKLARI
# ==========================================================================

# Top-K'de bulunmayan cevabın kullanıcı tarafından elle seçilmesi
# en değerli geri bildirimdir.
AGIRLIK_MANUEL = 1.00

# Normal Top-K seçimi.
AGIRLIK_TOP_K = 0.45

# Keşif modundaki Top-K seçimi.
AGIRLIK_TOP_K_KESIF = 0.25


# ==========================================================================
# NORMALİZASYON
# ==========================================================================

def normalize(metin):
    """
    Açıklamaları karşılaştırılabilir hale getirir.

    Tahmin pipeline'ındaki temizlemeye mümkün olduğunca yakın
    davranmaya çalışır.
    """

    if metin is None:
        return ""

    metin = ortak.tr_kucult(str(metin))

    try:
        metin = ortak.metin_temizle(metin)
    except Exception:
        # Temizleme herhangi bir sebeple çalışmazsa
        # feedback mekanizması tamamen kırılmasın.
        pass

    return " ".join(
        str(metin).split()
    )


# ==========================================================================
# GÜVENLİ SAYI DÖNÜŞÜMLERİ
# ==========================================================================

def _int_guvenli(deger, varsayilan=0):
    try:
        if pd.isna(deger):
            return varsayilan

        return int(float(deger))

    except (ValueError, TypeError):
        return varsayilan


# ==========================================================================
# FEEDBACK TÜRÜ
# ==========================================================================

def feedback_turu_ve_agirligi(satir):
    """
    Bir günlük satırının ne kadar güvenilir olduğunu belirler.

    Döner:
        (secim_tipi, kaynak_agirligi)
    """

    secilen_sira = _int_guvenli(
        satir.get("secilen_sira", -1),
        varsayilan=-1,
    )

    kesif_modu = _int_guvenli(
        satir.get("kesif_modu", 0),
        varsayilan=0,
    )

    # --------------------------------------------------------------
    # MANUEL
    # --------------------------------------------------------------
    if secilen_sira == 0:
        return "MANUEL", AGIRLIK_MANUEL

    # --------------------------------------------------------------
    # TOP-K / KEŞİF
    # --------------------------------------------------------------
    if kesif_modu == 1:
        return "TOP_K_KESIF", AGIRLIK_TOP_K_KESIF

    return "TOP_K", AGIRLIK_TOP_K


# ==========================================================================
# GÜNLÜĞÜ OKU
# ==========================================================================

def feedback_oku():
    """
    secim_gunlugu.csv dosyasını okur ve analiz için hazırlar.
    """

    yol = config.SECIM_GUNLUGU

    if not yol.exists():
        return pd.DataFrame()

    try:
        df = pd.read_csv(yol)

    except (
        pd.errors.EmptyDataError,
        OSError,
        UnicodeDecodeError,
    ):
        return pd.DataFrame()

    gerekli = {
        "aciklama",
        "secilen_neden",
        "secilen_hasar",
    }

    if not gerekli.issubset(df.columns):
        return pd.DataFrame()

    df = df.copy()

    # --------------------------------------------------------------
    # Boş kayıtları çıkar
    # --------------------------------------------------------------
    df = df[
        df["aciklama"].notna()
        & df["secilen_neden"].notna()
        & df["secilen_hasar"].notna()
    ].copy()

    if df.empty:
        return df

    # --------------------------------------------------------------
    # Etiketleri temizle
    # --------------------------------------------------------------
    df["secilen_neden"] = (
        df["secilen_neden"]
        .astype(str)
        .str.strip()
    )

    df["secilen_hasar"] = (
        df["secilen_hasar"]
        .astype(str)
        .str.strip()
    )

    df = df[
        (df["secilen_neden"] != "")
        & (df["secilen_hasar"] != "")
    ].copy()

    if df.empty:
        return df

    # --------------------------------------------------------------
    # Normalize açıklama
    # --------------------------------------------------------------
    df["_norm"] = (
        df["aciklama"]
        .map(normalize)
    )

    df = df[
        df["_norm"] != ""
    ].copy()

    # --------------------------------------------------------------
    # Neden-Hasar etiketi
    # --------------------------------------------------------------
    df["etiket"] = (
        df["secilen_neden"].astype(str)
        + " || "
        + df["secilen_hasar"].astype(str)
    )

    return df


# ==========================================================================
# BENZERLİK
# ==========================================================================

def metin_benzerligi(a, b):
    """
    İki açıklama arasındaki yüzey benzerliği.

    1.0 = birebir aynı
    0.0 = tamamen farklı
    """

    a = normalize(a)
    b = normalize(b)

    if not a or not b:
        return 0.0

    if a == b:
        return 1.0

    return SequenceMatcher(
        None,
        a,
        b,
    ).ratio()


# ==========================================================================
# EN İYİ FEEDBACK
# ==========================================================================

def feedback_bul(aciklama):
    """
    Yeni açıklamaya benzeyen geçmiş doğrulamaları arar.

    Dönen sözlük örneği:

    {
        "etiket": "ARIZA MANEVRASI || MANEVRA",
        "neden": "ARIZA MANEVRASI",
        "hasar": "MANEVRA",

        "destek": 3,
        "agirlikli_destek": 1.70,

        "manuel_destek": 1,
        "topk_destek": 1,
        "kesif_destek": 1,

        "en_yuksek_benzerlik": 0.96,
        "ortalama_benzerlik": 0.91,

        "puan": ...
    }
    """

    df = feedback_oku()

    if df.empty:
        return None

    hedef = normalize(aciklama)

    if not hedef:
        return None

    skorlar = []

    # ======================================================================
    # 1) BENZER GEÇMİŞ KAYITLARI BUL
    # ======================================================================

    for _, satir in df.iterrows():

        eski = satir["_norm"]

        if hedef == eski:
            benzerlik = 1.0

        else:
            benzerlik = SequenceMatcher(
                None,
                hedef,
                eski,
            ).ratio()

        if benzerlik < MIN_BENZERLIK:
            continue

        secim_tipi, kaynak_agirligi = (
            feedback_turu_ve_agirligi(
                satir
            )
        )

        skorlar.append({
            "etiket":
                satir["etiket"],

            "neden":
                satir["secilen_neden"],

            "hasar":
                satir["secilen_hasar"],

            "benzerlik":
                float(benzerlik),

            "kaynak_agirligi":
                float(kaynak_agirligi),

            "secim_tipi":
                secim_tipi,

            "eski_aciklama":
                satir["aciklama"],
        })

    if not skorlar:
        return None

    aday_df = pd.DataFrame(
        skorlar
    )

    # ======================================================================
    # 2) AYNI ETİKETE GİDEN FEEDBACK'LERİ BİRLEŞTİR
    # ======================================================================

    gruplar = []

    for etiket, alt in aday_df.groupby(
        "etiket"
    ):

        alt = alt.copy()

        # --------------------------------------------------------------
        # Asıl insan kanıtı:
        #
        # metin benzerliği × feedback kaynağının güvenilirliği
        #
        # Örnek:
        #
        # %95 benzer manuel kayıt:
        #     0.95 × 1.00 = 0.95
        #
        # %95 benzer normal Top-K:
        #     0.95 × 0.45 = 0.4275
        # --------------------------------------------------------------
        alt["agirlikli_kanit"] = (
            alt["benzerlik"]
            * alt["kaynak_agirligi"]
        )

        manuel_sayi = int(
            (
                alt["secim_tipi"]
                == "MANUEL"
            ).sum()
        )

        topk_sayi = int(
            (
                alt["secim_tipi"]
                == "TOP_K"
            ).sum()
        )

        kesif_sayi = int(
            (
                alt["secim_tipi"]
                == "TOP_K_KESIF"
            ).sum()
        )

        en_guclu_idx = (
            alt["agirlikli_kanit"]
            .idxmax()
        )

        gruplar.append({
            "etiket":
                etiket,

            "neden":
                alt.iloc[0]["neden"],

            "hasar":
                alt.iloc[0]["hasar"],

            # Ham kayıt sayısı
            "destek":
                int(len(alt)),

            # Asıl kullanacağımız güvenli destek
            "agirlikli_destek":
                float(
                    alt[
                        "agirlikli_kanit"
                    ].sum()
                ),

            "manuel_destek":
                manuel_sayi,

            "topk_destek":
                topk_sayi,

            "kesif_destek":
                kesif_sayi,

            "en_yuksek_benzerlik":
                float(
                    alt[
                        "benzerlik"
                    ].max()
                ),

            "ortalama_benzerlik":
                float(
                    alt[
                        "benzerlik"
                    ].mean()
                ),

            "ornek_aciklama":
                alt.loc[
                    en_guclu_idx,
                    "eski_aciklama",
                ],
        })

    sonuc = pd.DataFrame(
        gruplar
    )

    if sonuc.empty:
        return None

    # ======================================================================
    # 3) SON PUAN
    # ======================================================================

    # Ağırlıklı desteği 1.0 üzerinde sınırsız büyütmüyoruz.
    #
    # Buradaki amaç:
    # tekrar edilen insan doğrulamasını ödüllendirmek,
    # ama çok sayıda tıklamanın tek başına sistemi ele geçirmesini önlemek.
    destek_sinyali = np.minimum(
        1.0,
        sonuc[
            "agirlikli_destek"
        ].astype(float),
    )

    sonuc["puan"] = (
        0.55
        * sonuc[
            "en_yuksek_benzerlik"
        ]
        +
        0.20
        * sonuc[
            "ortalama_benzerlik"
        ]
        +
        0.25
        * destek_sinyali
    )

    sonuc = sonuc.sort_values(
        [
            "puan",
            "manuel_destek",
            "agirlikli_destek",
            "destek",
        ],
        ascending=[
            False,
            False,
            False,
            False,
        ],
    )

    en_iyi = (
        sonuc
        .iloc[0]
        .to_dict()
    )

    if int(
        en_iyi["destek"]
    ) < MIN_DESTEK:
        return None

    return en_iyi