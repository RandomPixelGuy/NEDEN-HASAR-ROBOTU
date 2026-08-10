# -*- coding: utf-8 -*-

"""
jargon_sozlugu.py
=================

Saha açıklamalarındaki elektrik / dağıtım jargonlarını
teknik anlamlarıyla zenginleştirir.

Jargon bilgisi Python kodunun içinde tutulmaz.
Elektrik-elektronik alan bilgisiyle hazırlanmış JSON sözlüğü okunur.

Kaynak:
    kaynaklar/elektrik_ai_sozluk_bara_haric.json

Örnek
-----

    "MUF arızası"

    ->

    "MUF arızası
     Yeraltı Kablosu Donanımı
     Yeraltı Kablosu Ek Noktası"


    "karpuz yanmıyor"

    ->

    "karpuz yanmıyor
     Aydınlatma
     Yuvarlak tip sokak aydınlatma armatürü"


AMAÇ
----
Orijinal saha açıklaması SİLİNMEZ.

Bulunan jargonun teknik anlamı açıklamanın sonuna eklenir.

Böylece model hem saha jargonunu hem de daha açık teknik
karşılığını aynı anda görür.

ÖNEMLİ
------
Bu modül Neden / Hasar seçmez.

Yalnızca metni teknik anlam bakımından zenginleştirir.
"""

import json
import re
import unicodedata
from pathlib import Path


# ==========================================================================
# DOSYA YOLU
# ==========================================================================

PROJE_KLASORU = Path(__file__).resolve().parent

SOZLUK_DOSYASI = (
    PROJE_KLASORU
    / "kaynaklar"
    / "elektrik_ai_sozluk_bara_haric.json"
)


# ==========================================================================
# NORMALİZASYON
# ==========================================================================

def normalize(metin):
    """
    Büyük/küçük harf farkını kaldırır ve fazla boşlukları temizler.

    Türkçe karakterler korunur.
    """

    if metin is None:
        return ""

    metin = str(metin).casefold()

    metin = re.sub(
        r"\s+",
        " ",
        metin,
    )

    return metin.strip()


def ascii_normalize(metin):
    """
    Türkçe karakter kullanılmadan yazılmış saha metinlerini de
    yakalamaya yardımcı olur.

    Örnek:

        ARMATÜR -> armatur
        SİG     -> sig
        BUŞİNG  -> busing

    Bu işlem yalnızca EŞLEŞME aramak için kullanılır.
    Orijinal açıklama değiştirilmez.
    """

    metin = normalize(metin)

    metin = unicodedata.normalize(
        "NFKD",
        metin,
    )

    metin = "".join(
        karakter
        for karakter in metin
        if not unicodedata.combining(karakter)
    )

    ceviri = str.maketrans({
        "ı": "i",
        "ş": "s",
        "ğ": "g",
        "ü": "u",
        "ö": "o",
        "ç": "c",
    })

    return metin.translate(ceviri)


# ==========================================================================
# SÖZLÜĞÜ YÜKLE
# ==========================================================================

def sozluk_yukle():
    """
    Elektrik jargon JSON dosyasını yükler.
    """

    if not SOZLUK_DOSYASI.exists():

        raise FileNotFoundError(
            "\nElektrik jargon sözlüğü bulunamadı:\n"
            f"{SOZLUK_DOSYASI}\n\n"
            "Dosyanın kaynaklar/ klasöründe olduğundan emin olun."
        )

    with open(
        SOZLUK_DOSYASI,
        "r",
        encoding="utf-8",
    ) as f:

        veri = json.load(f)

    if not isinstance(veri, dict):

        raise ValueError(
            "Elektrik jargon sözlüğü JSON object/dict "
            "formatında olmalıdır."
        )

    temiz = {}

    for terim, aciklama in veri.items():

        terim = str(terim).strip()
        aciklama = str(aciklama).strip()

        if not terim or not aciklama:
            continue

        temiz[terim] = aciklama

    return temiz


# Program açıldığında bir kez yüklenir.
ELEKTRIK_SOZLUGU = sozluk_yukle()


# ==========================================================================
# ESKİ KODLARLA UYUMLULUK
# ==========================================================================

# Eski test dosyaları bu isimleri import ediyor olabilir.
# Artık aktif jargon bunlardan değil JSON'dan gelir.

NORMALIZASYON = {}
ANLAMSAL_ILISKILER = {}
BAGLAMSAL_ILISKILER = {}
ADAY_ESLEMELER = {}
KALIPLAR = {}

JARGON = ELEKTRIK_SOZLUGU


# ==========================================================================
# TEKNİK AÇIKLAMAYI MODELE UYGUN HALE GETİR
# ==========================================================================

def teknik_aciklamayi_temizle(aciklama):
    """
    JSON'daki açıklamayı daha düz bir metne dönüştürür.

    Örnek:

        "Kesici (Breaker - Devre Kesici)"

    ->

        "Kesici Breaker Devre Kesici"
    """

    if not aciklama:
        return ""

    metin = str(aciklama)

    # Parantez içeriğini koru, sadece sembolleri kaldır.
    metin = re.sub(
        r"[()\[\]{}]",
        " ",
        metin,
    )

    # Teknik ayırıcıları boşluk yap.
    metin = re.sub(
        r"[/|;,]",
        " ",
        metin,
    )

    metin = re.sub(
        r"\s*-\s*",
        " ",
        metin,
    )

    metin = re.sub(
        r"\s+",
        " ",
        metin,
    )

    return metin.strip()


# ==========================================================================
# TERİM EŞLEŞMESİ
# ==========================================================================

def _bagimsiz_ifade_var_mi(metin, terim):
    """
    Bir terimin bağımsız olarak geçip geçmediğini kontrol eder.

    Örnek:
        TR  -> "TR arızası" içinde bulunur.
        TR  -> "TRT binası" içinden yanlışlıkla bulunmaz.

        EK  -> "kablo ek arızası" içinde bulunur.
        EK  -> başka kelimenin içinden yakalanmaz.
    """

    if not metin or not terim:
        return False

    desen = (
        r"(?<![0-9A-Za-zÇĞİÖŞÜçğıöşü])"
        + re.escape(terim)
        + r"(?![0-9A-Za-zÇĞİÖŞÜçğıöşü])"
    )

    return bool(
        re.search(
            desen,
            metin,
            flags=re.IGNORECASE,
        )
    )


def terim_var_mi(metin, terim):
    """
    Türkçe karakterli ve ASCII yazılmış biçimleri kontrol eder.

    Örneğin:
        BUŞİNG
        BUSING

    ikisi de sözlükteki BUŞİNG'e ulaşabilir.
    """

    if not metin or not terim:
        return False

    metin_norm = normalize(metin)
    terim_norm = normalize(terim)

    # Önce Türkçe biçimi.
    if _bagimsiz_ifade_var_mi(
        metin_norm,
        terim_norm,
    ):
        return True

    # Sonra Türkçe karaktersiz biçimi.
    metin_ascii = ascii_normalize(metin)
    terim_ascii = ascii_normalize(terim)

    if (
        terim_ascii
        and _bagimsiz_ifade_var_mi(
            metin_ascii,
            terim_ascii,
        )
    ):
        return True

    return False


# ==========================================================================
# AYNI EK BİRDEN FAZLA EKLENMESİN
# ==========================================================================

def _ekle(eklenecekler, ifade):
    """
    Aynı teknik açıklamanın birden fazla kez eklenmesini önler.
    """

    ifade = str(ifade).strip()

    if (
        ifade
        and ifade not in eklenecekler
    ):
        eklenecekler.append(
            ifade
        )


# ==========================================================================
# ANA FONKSİYON
# ==========================================================================

def jargon_zenginlestir(
    metin,
    anlamsal=True,
    baglamsal=False,
):
    """
    Saha açıklamasını EE jargon sözlüğündeki teknik bilgilerle zenginleştirir.

    anlamsal ve baglamsal parametreleri eski kodlarla uyumluluk için
    korunmaktadır.

    Aktif kaynak:
        ELEKTRIK_SOZLUGU
    """

    if metin is None:
        return ""

    metin = str(metin).strip()

    if not metin:
        return metin

    eklenecekler = []

    for terim, teknik_aciklama in ELEKTRIK_SOZLUGU.items():

        if not terim_var_mi(
            metin,
            terim,
        ):
            continue

        temiz_aciklama = (
            teknik_aciklamayi_temizle(
                teknik_aciklama
            )
        )

        if not temiz_aciklama:
            continue

        _ekle(
            eklenecekler,
            temiz_aciklama,
        )

    if not eklenecekler:
        return metin

    return (
        metin
        + " "
        + " ".join(eklenecekler)
    )


# ==========================================================================
# BİLGİ / DEBUG
# ==========================================================================

def sozluk_ozeti():
    """
    Testlerde hızlı bilgi verir.
    """

    return {
        "dosya": str(SOZLUK_DOSYASI),
        "terim_sayisi": len(ELEKTRIK_SOZLUGU),
    }


def bulunan_jargonlar(metin):
    """
    Bir açıklamada hangi jargonların yakalandığını döndürür.
    """

    bulunan = []

    if not metin:
        return bulunan

    for terim, teknik_aciklama in ELEKTRIK_SOZLUGU.items():

        if terim_var_mi(
            metin,
            terim,
        ):

            bulunan.append({
                "terim": terim,
                "teknik_aciklama": teknik_aciklama,
            })

    return bulunan