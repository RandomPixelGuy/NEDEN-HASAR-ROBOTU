# -*- coding: utf-8 -*-
"""
ASAMA 06 — KELIME YONETIMI
==========================

NE YAPAR
    Metin temizlemede kullanilan uc listeyi terminalden yonetir:

      1. ELENEN kelimeler   -> metinden tamamen silinir
                               ("yapildi", "ile", "gerekli"...)
      2. KORUNAN kelimeler  -> asla silinmez, kisa olsa bile
                               ("ag", "yg", "og", "nh", "tm"...)
      3. YAZIM duzeltmeleri -> yanlis yazim  ->  standart yazim
                               ("sıgorta" -> "sigorta")

    Ayrica veriye bakarak ELENMESI ONERILEN kelimeleri otomatik bulur.

NEDEN ELENEN KELIMELER ONEMLI
    "arıza" kelimesi 32 farkli Neden'de geciyor - hicbir seye isaret etmiyor,
    sadece sozlugu sisiriyor ve modelin dikkatini dagitiyor. Boyle kelimeleri
    atmak hem hizi hem dogrulugu artirir.

    AMA DIKKAT: bir kelimeyi elemek geri donusu olan bir karardir ama
    yanlis eleme sinyal kaybettirir. "sigorta" gibi ayirt edici bir kelimeyi
    yanlislikla elerseniz SIGORTA ARIZA sinifini kaybedersiniz. Bu yuzden
    ONERI listesine bakip karar verin, korumasiz eklemeyin.

DEGISIKLIK SONRASI
    Kelime listeleri degistiginde model YENIDEN EGITILMELIDIR:
        python 02_veri_hazirla.py
        python 03_model_egit.py

KULLANIM
    python 06_kelime_yonetimi.py                 -> menu
    python 06_kelime_yonetimi.py liste           -> tum listeleri goster
    python 06_kelime_yonetimi.py ekle yapildi ve -> elenen listesine ekle
    python 06_kelime_yonetimi.py cikar yapildi   -> elenen listesinden cikar
    python 06_kelime_yonetimi.py koru ag yg      -> korunan listesine ekle
    python 06_kelime_yonetimi.py duzelt sıgorta sigorta
    python 06_kelime_yonetimi.py oner            -> veriden oneri uret
"""

import sys
from collections import Counter, defaultdict

import pandas as pd

import config
import ortak

ortak.konsolu_hazirla()


# ==========================================================================
# LISTELEME
# ==========================================================================
def listele():
    ortak.baslik("MEVCUT KELIME LISTELERI")

    elenen = sorted(ortak.elenen_kelimeleri_oku())
    korunan = sorted(ortak.korunan_kelimeleri_oku())
    yazim = ortak.yazim_duzeltmeleri_oku()

    ortak.alt_baslik(f"ELENEN KELIMELER ({len(elenen)} adet)")
    print("Bu kelimeler metinden tamamen silinir.")
    _sutunlu_yaz(elenen)

    ortak.alt_baslik(f"KORUNAN KELIMELER ({len(korunan)} adet)")
    print(f"Bu kelimeler {config.MIN_KELIME_UZUNLUGU} karakter kuralindan muaftir.")
    _sutunlu_yaz(korunan)

    ortak.alt_baslik(f"YAZIM DUZELTMELERI ({len(yazim)} adet)")
    for yanlis, dogru in sorted(yazim.items()):
        print(f"   {yanlis:<24} ->  {dogru}")

    print()
    print("Dosyalar (elle de duzenlenebilir):")
    print(f"   {config.ELENEN_KELIMELER_DOSYASI}")
    print(f"   {config.KORUNAN_KELIMELER_DOSYASI}")
    print(f"   {config.YAZIM_DUZELTME_DOSYASI}")


def _sutunlu_yaz(kelimeler, sutun=5):
    """Uzun listeleri okunakli sutunlar halinde yazdirir."""
    if not kelimeler:
        print("   (bos)")
        return
    for i in range(0, len(kelimeler), sutun):
        parca = kelimeler[i:i + sutun]
        print("   " + "".join(f"{k:<18}" for k in parca))


# ==========================================================================
# EKLEME / CIKARMA
# ==========================================================================
def elenen_ekle(kelimeler):
    mevcut = ortak.elenen_kelimeleri_oku()
    korunan = ortak.korunan_kelimeleri_oku()
    eklenen, cakisan, zaten = [], [], []
    for kelime in kelimeler:
        k = ortak.tr_kucult(kelime).strip()
        if not k:
            continue
        if k in korunan:
            cakisan.append(k)      # hem koru hem ele olmaz
            continue
        if k in mevcut:
            zaten.append(k)
            continue
        mevcut.add(k)
        eklenen.append(k)
    ortak.elenen_kelimeleri_yaz(mevcut)

    if eklenen:
        print(f"[OK] Elenen listesine eklendi: {', '.join(eklenen)}")
    if zaten:
        print(f"[-]  Zaten listedeydi: {', '.join(zaten)}")
    if cakisan:
        print(f"[!]  KORUNAN listesinde oldugu icin eklenmedi: {', '.join(cakisan)}")
        print("     Once 'cikarkoru' ile korunan listesinden cikarin.")
    _yeniden_egit_hatirlat()


def elenen_cikar(kelimeler):
    mevcut = ortak.elenen_kelimeleri_oku()
    cikan, yok = [], []
    for kelime in kelimeler:
        k = ortak.tr_kucult(kelime).strip()
        if k in mevcut:
            mevcut.discard(k)
            cikan.append(k)
        else:
            yok.append(k)
    ortak.elenen_kelimeleri_yaz(mevcut)
    if cikan:
        print(f"[OK] Elenen listesinden cikarildi: {', '.join(cikan)}")
        print("     Bu kelimeler artik metinde kalacak.")
    if yok:
        print(f"[-]  Listede bulunamadi: {', '.join(yok)}")
    _yeniden_egit_hatirlat()


def korunan_ekle(kelimeler):
    mevcut = ortak.korunan_kelimeleri_oku()
    elenen = ortak.elenen_kelimeleri_oku()
    eklenen = []
    for kelime in kelimeler:
        k = ortak.tr_kucult(kelime).strip()
        if not k:
            continue
        mevcut.add(k)
        eklenen.append(k)
        if k in elenen:
            # Cakisma: korunan listesine giren kelime elenenden otomatik cikar
            elenen.discard(k)
            print(f"[i]  '{k}' elenen listesinden otomatik cikarildi (cakisma).")
    ortak.korunan_kelimeleri_yaz(mevcut)
    ortak.elenen_kelimeleri_yaz(elenen)
    if eklenen:
        print(f"[OK] Korunan listesine eklendi: {', '.join(eklenen)}")
    _yeniden_egit_hatirlat()


def korunan_cikar(kelimeler):
    mevcut = ortak.korunan_kelimeleri_oku()
    cikan = []
    for kelime in kelimeler:
        k = ortak.tr_kucult(kelime).strip()
        if k in mevcut:
            mevcut.discard(k)
            cikan.append(k)
    ortak.korunan_kelimeleri_yaz(mevcut)
    print(f"[OK] Korunan listesinden cikarildi: {', '.join(cikan) or '(yok)'}")
    _yeniden_egit_hatirlat()


def yazim_ekle(yanlis, dogru):
    sozluk = ortak.yazim_duzeltmeleri_oku()
    y = ortak.tr_kucult(yanlis).strip()
    d = ortak.tr_kucult(dogru).strip()
    if not y or not d:
        print("[!] Bos deger verilemez.")
        return
    sozluk[y] = d
    ortak.yazim_duzeltmeleri_yaz(sozluk)
    print(f"[OK] Yazim duzeltmesi eklendi: {y} -> {d}")
    _yeniden_egit_hatirlat()


def yazim_cikar(yanlis):
    sozluk = ortak.yazim_duzeltmeleri_oku()
    y = ortak.tr_kucult(yanlis).strip()
    if y in sozluk:
        del sozluk[y]
        ortak.yazim_duzeltmeleri_yaz(sozluk)
        print(f"[OK] Yazim duzeltmesi silindi: {y}")
    else:
        print(f"[-] Bulunamadi: {y}")
    _yeniden_egit_hatirlat()


def _yeniden_egit_hatirlat():
    print()
    print("HATIRLATMA: kelime listesi degisti. Etkili olmasi icin:")
    print("   python 02_veri_hazirla.py")
    print("   python 03_model_egit.py")


# ==========================================================================
# VERIDEN OTOMATIK ONERI
# ==========================================================================
def oner(ust_sinir=60):
    """
    Temiz veriyi tarayip elenmeye ADAY kelimeleri bulur.

    OLCU: bir kelime kac farkli Neden-Hasar cifti icinde geciyor?
      - Cok sayida ciftte geciyorsa   -> ayirt edici degil, elenebilir
      - Az sayida ciftte geciyorsa    -> degerli sinyal, SAKIN elemeyin

    Ek olarak "yogunlasma" (konsantrasyon) hesaplanir: kelimenin
    gectigi satirlarin ne kadari tek bir cifte ait? Yuksekse kelime
    o cifte guclu isaret ediyor demektir - elenmemeli.
    """
    ortak.baslik("VERIDEN ELENECEK KELIME ONERILERI")

    try:
        df = ortak.tablo_oku(config.VERI_TEMIZ)
    except FileNotFoundError:
        print("[!] cikti/veri_temiz.pkl bulunamadi.")
        print("    Once calistirin: python 01_katalog_hazirla.py")
        print("                     python 02_veri_hazirla.py")
        return

    print(f"Taranan satir: {len(df):,}")

    elenen = ortak.elenen_kelimeleri_oku()
    korunan = ortak.korunan_kelimeleri_oku()

    kelime_ciftleri = defaultdict(Counter)   # kelime -> {cift: adet}
    kelime_toplam = Counter()

    for metin, cift in zip(df["Aciklama_Islenmis"], df["Neden_Hasar"]):
        for kelime in set(str(metin).split()):   # ayni satirda tekrari sayma
            kelime_ciftleri[kelime][cift] += 1
            kelime_toplam[kelime] += 1

    toplam_cift = df["Neden_Hasar"].nunique()

    satirlar = []
    for kelime, dagilim in kelime_ciftleri.items():
        gecen_cift = len(dagilim)
        toplam = kelime_toplam[kelime]
        if toplam < 20:            # cok nadir kelime - karar vermek icin az veri
            continue
        en_yogun = dagilim.most_common(1)[0][1]
        satirlar.append({
            "kelime": kelime,
            "toplam_gecis": toplam,
            "kac_ciftte": gecen_cift,
            "cift_yayilimi": gecen_cift / toplam_cift,
            "yogunlasma": en_yogun / toplam,
            "durum": ("ZATEN ELENIYOR" if kelime in elenen else
                      "KORUNUYOR" if kelime in korunan else ""),
        })

    if not satirlar:
        print("[!] Yeterli veri yok.")
        return

    tablo = pd.DataFrame(satirlar)

    # ONERI KURALI:
    #   cok yayilmis (cok ciftte geciyor) VE yogunlasmasi dusuk
    #   -> hicbir cifte ozel degil -> elenebilir
    tablo["oneri"] = ""
    aday = (tablo["cift_yayilimi"] > 0.25) & (tablo["yogunlasma"] < 0.05)
    tablo.loc[aday & (tablo["durum"] == ""), "oneri"] = "ELENEBILIR"

    degerli = (tablo["yogunlasma"] > 0.50)
    tablo.loc[degerli, "oneri"] = "DEGERLI - ELEMEYIN"

    tablo = tablo.sort_values(["cift_yayilimi", "toplam_gecis"], ascending=False)

    ortak.alt_baslik("ELENMESI ONERILEN KELIMELER")
    print("(Cok sayida farkli cifte yayilmis, hicbirine ozel olmayan kelimeler)")
    print(f"{'kelime':<22}{'gecis':>9}{'cift':>7}{'yayilim':>10}{'yogunl.':>10}")
    onerilenler = tablo[tablo["oneri"] == "ELENEBILIR"].head(ust_sinir)
    for _, s in onerilenler.iterrows():
        print(f"{s['kelime']:<22}{s['toplam_gecis']:>9,}{s['kac_ciftte']:>7}"
              f"{s['cift_yayilimi']:>9.1%}{s['yogunlasma']:>10.1%}")
    if onerilenler.empty:
        print("   (oneri yok - listeniz zaten iyi durumda)")

    ortak.alt_baslik("SAKIN ELEMEYIN - DEGERLI KELIMELER")
    print("(Gectigi satirlarin yarisindan fazlasi tek bir cifte ait)")
    for _, s in tablo[tablo["oneri"] == "DEGERLI - ELEMEYIN"].head(20).iterrows():
        print(f"{s['kelime']:<22}{s['toplam_gecis']:>9,}"
              f"   yogunlasma: {s['yogunlasma']:.1%}")

    ortak.tablo_yaz(tablo, config.KELIME_ONERI_EXCEL)
    print()
    print(f"Tam liste kaydedildi: {config.KELIME_ONERI_EXCEL}")
    print("Excel'de inceleyip karar verin, sonra:")
    print("   python 06_kelime_yonetimi.py ekle <kelime1> <kelime2> ...")


# ==========================================================================
# MENU
# ==========================================================================
def menu():
    ortak.baslik("KELIME YONETIMI")
    print("""
  1  Listeleri goster
  2  Elenen listesine kelime EKLE
  3  Elenen listesinden kelime CIKAR
  4  Korunan listesine kelime ekle
  5  Korunan listesinden cikar
  6  Yazim duzeltmesi ekle
  7  Yazim duzeltmesi sil
  8  Veriden oneri uret
  0  Cikis
""")
    while True:
        try:
            secim = input("Secim: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return
        if secim == "0":
            return
        elif secim == "1":
            listele()
        elif secim == "2":
            elenen_ekle(input("Eklenecek kelimeler (bosluklu): ").split())
        elif secim == "3":
            elenen_cikar(input("Cikarilacak kelimeler: ").split())
        elif secim == "4":
            korunan_ekle(input("Korunacak kelimeler: ").split())
        elif secim == "5":
            korunan_cikar(input("Cikarilacak kelimeler: ").split())
        elif secim == "6":
            yazim_ekle(input("Yanlis yazim: "), input("Dogru yazim: "))
        elif secim == "7":
            yazim_cikar(input("Silinecek yanlis yazim: "))
        elif secim == "8":
            oner()
        else:
            print("Gecersiz secim.")
        print()


def main():
    if len(sys.argv) == 1:
        menu()
        return

    komut = sys.argv[1].lower()
    argumanlar = sys.argv[2:]

    if komut in ("liste", "listele"):
        listele()
    elif komut == "ekle":
        elenen_ekle(argumanlar)
    elif komut in ("cikar", "sil"):
        elenen_cikar(argumanlar)
    elif komut in ("koru", "korunan"):
        korunan_ekle(argumanlar)
    elif komut == "cikarkoru":
        korunan_cikar(argumanlar)
    elif komut == "duzelt":
        if len(argumanlar) < 2:
            print("Kullanim: python 06_kelime_yonetimi.py duzelt <yanlis> <dogru>")
        else:
            yazim_ekle(argumanlar[0], argumanlar[1])
    elif komut == "duzeltsil":
        yazim_cikar(argumanlar[0] if argumanlar else "")
    elif komut in ("oner", "oneri"):
        oner()
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
