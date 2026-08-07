# -*- coding: utf-8 -*-
"""
ortak.py — TUM SCRIPT'LERIN PAYLASTIGI YARDIMCI FONKSIYONLAR
============================================================

Buradaki fonksiyonlar birden fazla asamada kullanildigi icin tek yerde
toplandi. Bir mantigi degistirmek istediginizde tek dosyada degistirirsiniz,
tum pipeline ayni sekilde davranir.

Bu dosyayi normalde ELLE DUZENLEMENIZ GEREKMEZ. Ayarlar config.py'de.
"""

import json
import pickle
import re
import sys
import unicodedata
from pathlib import Path

import pandas as pd

import config


# ==========================================================================
# 0) WINDOWS KONSOL DUZELTMESI
# ==========================================================================
def konsolu_hazirla():
    """
    Windows'ta komut satiri varsayilan olarak Turkce karakterleri
    yazdiramaz ve UnicodeEncodeError firlatir. Bu fonksiyon cikti
    kodlamasini UTF-8'e cevirir. Her script'in basinda cagrilir.
    """
    for akis in (sys.stdout, sys.stderr):
        try:
            akis.reconfigure(encoding="utf-8")
        except Exception:
            pass  # eski Python veya desteklemeyen ortam - sessizce gec


def baslik(metin):
    """Konsolda okunakli bolum basligi yazdirir."""
    cizgi = "=" * 74
    print("\n" + cizgi)
    print(metin)
    print(cizgi)


def alt_baslik(metin):
    print("\n--- " + metin + " " + "-" * max(0, 68 - len(metin)))


# ==========================================================================
# 1) TURKCE KARAKTER DUYARLI BUYUK/KUCUK HARF
# ==========================================================================
# Python'un standart .lower() ve .upper() metodlari Turkce'de HATALIDIR:
#   "İLETKEN".lower()  -> "i̇letken"  (noktali i + ayri bir nokta karakteri!)
#   "IŞIK".lower()     -> "işik"      ("ışık" olmali)
#   "iletken".upper()  -> "ILETKEN"   ("İLETKEN" olmali)
# Bu yuzden once ozel harfleri elle cevirip sonra standart metodu cagiriyoruz.

_KUCULT_HARITASI = str.maketrans({
    "İ": "i", "I": "ı", "Ş": "ş", "Ğ": "ğ",
    "Ü": "ü", "Ö": "ö", "Ç": "ç",
})

_BUYULT_HARITASI = str.maketrans({
    "i": "İ", "ı": "I", "ş": "Ş", "ğ": "Ğ",
    "ü": "Ü", "ö": "Ö", "ç": "Ç",
})


def tr_kucult(metin):
    """Turkce duyarli kucuk harfe cevirme."""
    if metin is None:
        return ""
    return str(metin).translate(_KUCULT_HARITASI).lower()


def tr_buyult(metin):
    """Turkce duyarli buyuk harfe cevirme."""
    if metin is None:
        return ""
    return str(metin).translate(_BUYULT_HARITASI).upper()


# ==========================================================================
# 2) KOD NORMALIZASYONU (Neden / Hasar eslesmesi icin)
# ==========================================================================
# Ayni kod farkli dosyalarda farkli yazilmis olabilir:
#   "3.ŞAHIS KAYNAKLI HASAR" / "3. ŞAHIS KAYNAKLI HASAR" / " 3.Şahis  Kaynakli Hasar "
# Eslestirme yaparken bu farklarin takilmamasi icin iki seviye anahtar uretiriz.

def kod_normalize(deger):
    """
    SEVIYE 1 - Gevsek normalizasyon.
    Bastaki/sondaki bosluklari atar, ic bosluklari teke indirir,
    Turkce duyarli buyuk harfe cevirir. Insan tarafindan okunabilir kalir.
    Kaydedilen ve gosterilen kod bu formattadir.
    """
    if deger is None:
        return ""
    metin = str(deger)
    if metin.strip().lower() in ("nan", "none", ""):
        return ""
    # Unicode birlestirme (ayni harf farkli byte dizisiyle yazilmis olabilir)
    metin = unicodedata.normalize("NFC", metin)
    metin = re.sub(r"\s+", " ", metin).strip()
    return tr_buyult(metin)


def kod_siki_anahtar(deger):
    """
    SEVIYE 2 - Siki normalizasyon (yalnizca ESLESTIRME icin kullanilir).
    Harf ve rakam disindaki her seyi siler: bosluk, nokta, tire, slash...
      "3. ŞAHIS MÜDAHALE"  -> "3SAHISMUDAHALE"
      "3.ŞAHIS MÜDAHALE"   -> "3SAHISMUDAHALE"   (ayni anahtar!)
    Ayrica Turkce harfleri ASCII karsiligina indirger ki
    "ARIZA"/"ARİZA" gibi farklar da eslessin.
    """
    metin = kod_normalize(deger)
    if not metin:
        return ""
    # Turkce harfleri ASCII'ye indirge
    ascii_harita = str.maketrans("ÇĞİIÖŞÜ", "CGIIOSU")
    metin = metin.translate(ascii_harita)
    # Harf/rakam disindaki her seyi at
    return re.sub(r"[^A-Z0-9]", "", metin)


# ==========================================================================
# 3) DUZENLENEBILIR KELIME LISTELERI
# ==========================================================================
# Uc liste var. Hepsi JSON dosyasi olarak ayarlar/ klasorunde tutulur ve
# hem elle (metin editoru), hem 06_kelime_yonetimi.py ile, hem de arayuzun
# "Kelime yonetimi" sekmesinden duzenlenebilir.
#
#   elenen_kelimeler.json   -> metinden tamamen silinecek kelimeler
#   korunan_kelimeler.json  -> asla silinmeyecek kelimeler (kisa olsa bile)
#   yazim_duzeltme.json     -> yanlis yazim -> dogru yazim eslesmeleri

VARSAYILAN_ELENEN = [
    # Genel dolgu kelimeleri - hicbir kategoriye isaret etmez
    "ile", "icin", "için", "ve", "veya", "olarak", "olan", "olup",
    "gibi", "kadar", "sonra", "once", "önce", "ayrica", "ayrıca",
    "dolayi", "dolayı", "uzere", "üzere", "tarafindan", "tarafından",
    # Her kayitta gecen, ayirt edici olmayan is jargonu
    "yapildi", "yapıldı", "yapilmis", "yapılmış", "yapilmistir",
    "edildi", "edilmis", "edilmiş", "verildi", "alindi", "alındı",
    "bilgi", "ekip", "ekibi", "ekibine", "gerekli", "mevcut", "durum",
    "tamam", "tamamlandi", "tamamlandı", "bitti", "bitmistir",
]

VARSAYILAN_KORUNAN = [
    # Kisa ama kritik teknik kisaltmalar.
    # MIN_KELIME_UZUNLUGU kuralindan MUAF tutulurlar.
    "ag", "yg", "og", "ac", "dc", "nh", "tm", "nt", "ybh",
    "mth", "sdk", "gkc", "ya", "yl", "yp", "yb", "yk", "yy",
    "kv", "kva", "kw", "sya", "dsya", "tms", "tmş",
]

VARSAYILAN_YAZIM = {
    # Sahada sik yapilan yazim hatalari -> standart yazim
    "sigortasi": "sigorta",
    "sıgorta": "sigorta",
    "sigortta": "sigorta",
    "kablosu": "kablo",
    "kablonun": "kablo",
    "direge": "direk",
    "direği": "direk",
    "diregi": "direk",
    "trafosu": "trafo",
    "trafonun": "trafo",
    "arizasi": "ariza",
    "arızası": "ariza",
    "arıza": "ariza",
    "agac": "agac",
    "ağaç": "agac",
}


def _json_oku(yol, varsayilan):
    """
    JSON dosyasini okur. Dosya yoksa varsayilan icerikle olusturur.
    Boylece proje ilk calistirildiginda ayar dosyalari kendiliginden dogar.
    """
    yol = Path(yol)
    if not yol.exists():
        yol.parent.mkdir(parents=True, exist_ok=True)
        _json_yaz(yol, varsayilan)
        return varsayilan
    try:
        with open(yol, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError) as hata:
        print(f"[!] {yol.name} okunamadi ({hata}). Varsayilan liste kullaniliyor.")
        return varsayilan


def _json_yaz(yol, icerik):
    yol = Path(yol)
    yol.parent.mkdir(parents=True, exist_ok=True)
    with open(yol, "w", encoding="utf-8") as f:
        json.dump(icerik, f, ensure_ascii=False, indent=2, sort_keys=True)


def elenen_kelimeleri_oku():
    """Metinden silinecek kelimeler (kucuk harfli kume olarak doner)."""
    liste = _json_oku(config.ELENEN_KELIMELER_DOSYASI, VARSAYILAN_ELENEN)
    return {tr_kucult(k) for k in liste if str(k).strip()}


def elenen_kelimeleri_yaz(kelimeler):
    _json_yaz(config.ELENEN_KELIMELER_DOSYASI, sorted({tr_kucult(k) for k in kelimeler if str(k).strip()}))


def korunan_kelimeleri_oku():
    liste = _json_oku(config.KORUNAN_KELIMELER_DOSYASI, VARSAYILAN_KORUNAN)
    return {tr_kucult(k) for k in liste if str(k).strip()}


def korunan_kelimeleri_yaz(kelimeler):
    _json_yaz(config.KORUNAN_KELIMELER_DOSYASI, sorted({tr_kucult(k) for k in kelimeler if str(k).strip()}))


def yazim_duzeltmeleri_oku():
    sozluk = _json_oku(config.YAZIM_DUZELTME_DOSYASI, VARSAYILAN_YAZIM)
    return {tr_kucult(y): tr_kucult(d) for y, d in sozluk.items()}


def yazim_duzeltmeleri_yaz(sozluk):
    _json_yaz(config.YAZIM_DUZELTME_DOSYASI,
              {tr_kucult(y): tr_kucult(d) for y, d in sozluk.items()})


# ==========================================================================
# 3b) KOD ACIKLAMALARI / ES ANLAMLILAR  (ikinci katman icin)
# ==========================================================================
# Ikinci katman (BERTurk gomme modeli) kod ADINI okur ve calisanin
# cumlesiyle anlam benzerligine bakar. Kod adi tek kelimeyse anlam agi dar
# olur; es anlamlilar eklenince cok genisler.
#
#   "HIRSIZLIK"  tek basina  -> "kablo calinmis" ile orta duzeyde eslesir
#   "hirsizlik, calinma, calinti, kablo calindi, trafo sokuldu"
#                            -> ayni cumleyle cok daha guclu eslesir
#
# ANAHTAR: tek bir kod adi (Neden VEYA Hasar). Cift degil.
# DEGER  : dogal Turkce, virgulle ayrilmis es anlamli/aciklama metni.
#
# Buraya kod EKLEMEK zorunlu degildir; yazmadiginiz kodlar icin kodun kendi
# adi kullanilir. Sadece "sahada bambaska kelimelerle anlatiliyor" dediginiz
# kodlari yazmaniz yeter - kazanc oradan gelir.
VARSAYILAN_KOD_ACIKLAMALARI = {
    "HIRSIZLIK": "hirsizlik, calinma, calinti, calindi, kablo calinmasi, "
                 "trafo calinmasi, iletken sokulup goturulmesi, sirkat",
    "OLUMSUZ HAVA SARTLARI": "olumsuz hava sartlari, firtina, siddetli ruzgar, "
                             "kar, buzlanma, yildirim, dolu, saganak yagmur",
    "AGAC VE DIS ETKENLER": "agac ve dis etkenler, agac dali, dal temasi, "
                            "agac devrilmesi, bitki ortusu, hayvan temasi, kus",
    "3. SAHIS KAYNAKLI HASAR": "ucuncu sahis kaynakli hasar, kepce carpmasi, "
                               "is makinesi, kazi calismasi, arac carpmasi, "
                               "insaat firmasi hatasi",
    "DOGAL AFET": "dogal afet, deprem, sel, heyelan, yangin, cig",
}


def kod_aciklamalari_oku():
    """
    Kod adi -> aciklama metni. Anahtarlar kod_normalize edilmis halde doner
    ki katalogdaki yazimla birebir eslessin.
    """
    sozluk = _json_oku(config.KOD_ACIKLAMALARI_DOSYASI,
                       VARSAYILAN_KOD_ACIKLAMALARI)
    return {kod_normalize(k): str(v).strip()
            for k, v in sozluk.items() if str(v).strip()}


def kod_aciklamalari_yaz(sozluk):
    _json_yaz(config.KOD_ACIKLAMALARI_DOSYASI,
              {kod_normalize(k): str(v).strip() for k, v in sozluk.items()})


# ==========================================================================
# 4) METIN TEMIZLEME
# ==========================================================================
_SAYI_DESENI = re.compile(r"\b\d[\d.,/-]*\b")
_NOKTALAMA_DESENI = re.compile(r"[^\w\s]", flags=re.UNICODE)
_COKLU_BOSLUK = re.compile(r"\s+")


def metin_temizle(metin, elenen=None, korunan=None, yazim=None):
    """
    Ham aciklamayi modele verilecek hale getirir.

    Adimlar (sirasi onemli):
      1. Turkce duyarli kucuk harf
      2. Sayilari tek isarete indirge   ("5105TM" -> "<sayi>tm")
      3. Noktalamayi boslukla degistir
      4. Kelimelere ayir
      5. Yazim duzeltmesi uygula
      6. Elenen kelimeleri at
      7. Cok kisa kelimeleri at (korunan listesindekiler haric)

    Parametreler None birakilirsa ayar dosyalarindan okunur. Toplu islemde
    (900 bin satir) her satirda dosya okumamak icin listeleri BIR KERE
    okuyup fonksiyona parametre olarak gecirin.
    """
    if elenen is None:
        elenen = elenen_kelimeleri_oku()
    if korunan is None:
        korunan = korunan_kelimeleri_oku()
    if yazim is None:
        yazim = yazim_duzeltmeleri_oku()

    if metin is None:
        return ""
    metin = tr_kucult(metin)
    if not metin.strip():
        return ""

    if config.SAYILARI_SADELESTIR:
        metin = _SAYI_DESENI.sub(config.SAYI_ISARETI, metin)

    if config.NOKTALAMA_TEMIZLE:
        # "<sayi>" isaretindeki < > karakterlerini korumak icin gecici takas
        metin = metin.replace("<sayi>", " SAYIISARETI ")
        metin = _NOKTALAMA_DESENI.sub(" ", metin)
        metin = metin.replace("SAYIISARETI", "sayiisareti")

    kelimeler = _COKLU_BOSLUK.sub(" ", metin).strip().split()

    sonuc = []
    for kelime in kelimeler:
        kelime = yazim.get(kelime, kelime)      # yazim duzeltmesi
        if kelime in elenen:                     # elenen kelime
            continue
        if kelime in korunan:                    # korunan: uzunluk kurali muaf
            sonuc.append(kelime)
            continue
        if len(kelime) < config.MIN_KELIME_UZUNLUGU:
            continue
        sonuc.append(kelime)

    return " ".join(sonuc)


# ==========================================================================
# 5) DOSYA OKUMA / YAZMA
# ==========================================================================
def tablo_oku(yol):
    """
    Uzantiya gore uygun okuyucuyu secer.
    .pkl -> pickle (hizli, ic kullanim)
    .xlsx/.xlsm -> Excel
    .csv -> CSV
    """
    yol = Path(yol)
    if not yol.exists():
        raise FileNotFoundError(
            f"Dosya bulunamadi: {yol}\n"
            f"    -> Onceki asamayi calistirdiginizdan emin olun, veya\n"
            f"    -> config.py icindeki dosya yolunu kontrol edin."
        )
    uzanti = yol.suffix.lower()
    if uzanti == ".pkl":
        with open(yol, "rb") as f:
            return pickle.load(f)
    if uzanti in (".xlsx", ".xlsm"):
        return pd.read_excel(yol)
    if uzanti == ".csv":
        return pd.read_csv(yol)
    raise ValueError(f"Desteklenmeyen dosya turu: {uzanti}")


def tablo_yaz(df, yol):
    """DataFrame'i uzantiya gore kaydeder. Klasor yoksa olusturur."""
    yol = Path(yol)
    yol.parent.mkdir(parents=True, exist_ok=True)
    uzanti = yol.suffix.lower()
    if uzanti == ".pkl":
        with open(yol, "wb") as f:
            pickle.dump(df, f, protocol=4)
    elif uzanti == ".xlsx":
        df.to_excel(yol, index=False)
    elif uzanti == ".csv":
        df.to_csv(yol, index=False, encoding="utf-8-sig")
    else:
        raise ValueError(f"Desteklenmeyen dosya turu: {uzanti}")
    return yol


def nesne_kaydet(nesne, yol):
    """Model/vektorlestirici gibi Python nesnelerini diske yazar."""
    yol = Path(yol)
    yol.parent.mkdir(parents=True, exist_ok=True)
    with open(yol, "wb") as f:
        pickle.dump(nesne, f, protocol=4)
    return yol


def nesne_yukle(yol):
    yol = Path(yol)
    if not yol.exists():
        raise FileNotFoundError(
            f"Dosya bulunamadi: {yol}\n"
            f"    -> Once 03_model_egit.py calistirilmali."
        )
    with open(yol, "rb") as f:
        return pickle.load(f)


def rapor_yaz(yol, satirlar):
    """Konsola basilan ozeti ayni anda bir metin dosyasina da kaydeder."""
    yol = Path(yol)
    yol.parent.mkdir(parents=True, exist_ok=True)
    with open(yol, "w", encoding="utf-8") as f:
        f.write("\n".join(str(s) for s in satirlar))
    return yol


def klasorleri_hazirla():
    """Proje klasorlerini olusturur (yoksa)."""
    for klasor in (config.VERI_KLASORU, config.CIKTI_KLASORU,
                   config.AYAR_KLASORU, config.KAYIT_KLASORU):
        Path(klasor).mkdir(parents=True, exist_ok=True)


def sutun_kontrol(df, sutunlar, dosya_adi):
    """
    Beklenen sutunlarin veride olup olmadigini kontrol eder.
    Eksikse ANLASILIR bir hata mesaji verir - ham KeyError yerine.
    """
    eksik = [s for s in sutunlar if s and s not in df.columns]
    if eksik:
        raise KeyError(
            f"\n{dosya_adi} dosyasinda su sutun(lar) bulunamadi: {eksik}\n"
            f"Dosyadaki mevcut sutunlar:\n  {list(df.columns)}\n"
            f"-> config.py icindeki SUTUN_* ayarlarini bunlara gore duzeltin."
        )