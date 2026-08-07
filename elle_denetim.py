# -*- coding: utf-8 -*-
"""
ELLE DENETIM — YENI ACIKLAMALARDA MODEL PERFORMANSI
===================================================

NE YAPAR
    Corpustan N aciklama ceker, her birini SAHADA OLABILECEK sekilde hafifce
    bozar (harf dusurme, komsu tus, Turkce karakter kaybi, kelime sirasi,
    dolgu kelime), modele sorar ve sonucu Excel'e yazar:

        bozulmus aciklama | sahanin girdigi kod | modelin tahmini | eslesti mi

    Amac otomatik metrik uretmek DEGIL - onu 09 zaten yapiyor. Amac, gozle
    bakip "model burada neden yanildi" diyebilecegin bir liste uretmek.

DURUST OLMAK ZORUNDA OLDUGUMUZ NOKTA
    09_fasttext_egit.py URETIM modelini TUM veriyle egitir. Yani bu
    script'in cektigi her satiri model daha once gordu. Cikan skor
    GERCEK SAHA PERFORMANSI DEGILDIR - bir UST SINIRDIR.

    Bunu gorunur kilmak icin iki sey var:

    1. BOZMA SEVIYESI (asagida ayarlanir). Seviye 0 saf ezberi olcer;
       seviye yukseldikce metin egitimde gordugunden uzaklasir. Ayni
       ornekleri farkli seviyelerde calistirip skorun nasil dustugune
       bakin - dusus ne kadar dikse model o kadar ezberci demektir.

    2. "Corpusta_Tekrar" sutunu: o metnin veride kac kez gectigi.
       Excel'de bu sutunu 1'e filtreleyin - tek kez gecen metinler
       ezberlenmeye en az musait olanlardir, gercek performansa en yakin
       tahmin oradan cikar.

    Kesin sonuc istiyorsaniz tek yol: modeli %80 ile egitip %20'yi hic
    gostermemek (09'daki OLCUM modeli bunu yapar ama diske kaydetmez).

CIKTI
    cikti/elle_denetim.xlsx
        Sayfa "Denetim" : satir satir inceleme listesi
        Sayfa "Ozet"    : eslesme oranlari ve bozma istatistikleri

CALISTIRMA
    python 10_elle_denetim.py
    python 10_elle_denetim.py 500          -> sadece 500 ornek (hizli deneme)
    python 10_elle_denetim.py 5000 0       -> bozma yok (saf ezber olcumu)
    python 10_elle_denetim.py 5000 3       -> agir bozma
"""

import random
import sys
import unicodedata

import pandas as pd

import config
import motor
import ortak

ortak.konsolu_hazirla()


# ==========================================================================
# AYARLAR
# ==========================================================================
ORNEK_SAYISI = 5000          # kac aciklama cekilecek
BOZMA_SEVIYESI = 1           # 0 = hic bozma, 1 = hafif, 2 = orta, 3 = agir
TOHUM = 20250807             # ayni ornekleri tekrar uretebilmek icin
GOSTERILECEK_ADAY = 5        # Excel'e kac aday yazilsin
MIN_KELIME = 3               # bundan kisa aciklamalari orneklemeye alma

CIKTI_DOSYASI = config.CIKTI_KLASORU / "elle_denetim.xlsx"


# ==========================================================================
# BOZMA (saha calisaninin yapabilecegi hatalar)
# ==========================================================================
# Turkce Q klavyede yan yana duran tuslar. Gercek yazim hatalari rastgele
# degil, parmagin hedefledigi tusun YANINA dusmesiyle olusur.
_KOMSU_TUS = {
    "a": "sq", "b": "vn", "c": "xv", "d": "sf", "e": "wr", "f": "dg",
    "g": "fh", "h": "gj", "i": "uo", "j": "hk", "k": "jl", "l": "kş",
    "m": "n", "n": "bm", "o": "ip", "p": "oğ", "r": "et", "s": "ad",
    "t": "rz", "u": "yı", "v": "cb", "y": "tu", "z": "tx",
    "ı": "uo", "ö": "çl", "ç": "öz", "ş": "li", "ğ": "pü", "ü": "ğp",
}

_DOLGU_KELIMELER = [
    "ayrıca", "gerekli", "olarak", "tarafından", "ile", "sonra",
    "bilgi verildi", "kontrol edildi", "ekip yönlendirildi",
]


def _turkce_kaybi(kelime):
    """Turkce karakter kaybi: klavyede TR yoksa kullanici hep boyle yazar."""
    harita = str.maketrans("ıŞşĞğÜüÖöÇçİ", "iSsGgUuOoCci")
    return kelime.translate(harita)


def _harf_dusur(kelime, rnd):
    if len(kelime) < 5:
        return kelime
    yer = rnd.randrange(1, len(kelime) - 1)
    return kelime[:yer] + kelime[yer + 1:]


def _harf_ikile(kelime, rnd):
    if len(kelime) < 4:
        return kelime
    yer = rnd.randrange(1, len(kelime))
    return kelime[:yer] + kelime[yer] + kelime[yer:]


def _komsu_tus(kelime, rnd):
    yerler = [i for i, h in enumerate(kelime) if h.lower() in _KOMSU_TUS]
    if not yerler:
        return kelime
    yer = rnd.choice(yerler)
    secenekler = _KOMSU_TUS[kelime[yer].lower()]
    return kelime[:yer] + rnd.choice(secenekler) + kelime[yer + 1:]


def _harf_takas(kelime, rnd):
    """Iki komsu harfin yer degistirmesi - hizli yazarken cok olur."""
    if len(kelime) < 5:
        return kelime
    yer = rnd.randrange(1, len(kelime) - 2)
    return (kelime[:yer] + kelime[yer + 1] + kelime[yer]
            + kelime[yer + 2:])


_KELIME_BOZUCULAR = [
    ("harf_dusur", _harf_dusur),
    ("harf_ikile", _harf_ikile),
    ("komsu_tus", _komsu_tus),
    ("harf_takas", _harf_takas),
]


def boz(metin, seviye, rnd):
    """
    Aciklamayi sahada olabilecek sekilde bozar.

    Doner: (bozulmus_metin, uygulanan_degisiklikler_listesi)

    ONEMLI: aciklamanin ANLAMI korunur. Amac modeli kandirmak degil,
    ayni isi baska bir calisanin biraz farkli yazmasini taklit etmek.
    """
    if seviye <= 0:
        return metin, []

    kelimeler = str(metin).split()
    if not kelimeler:
        return metin, []

    yapilan = []
    # Seviye basina kac mudahale: 1->1-2, 2->2-4, 3->4-6
    adet = rnd.randint(seviye, seviye * 2)

    for _ in range(adet):
        secim = rnd.random()

        # --- kelime ici bozma (en sik gerceklesen) ---
        if secim < 0.55:
            adaylar = [i for i, k in enumerate(kelimeler) if len(k) >= 5]
            if not adaylar:
                continue
            yer = rnd.choice(adaylar)
            ad, islev = rnd.choice(_KELIME_BOZUCULAR)
            yeni = islev(kelimeler[yer], rnd)
            if yeni != kelimeler[yer]:
                yapilan.append(f"{ad}: {kelimeler[yer]} -> {yeni}")
                kelimeler[yer] = yeni

        # --- Turkce karakter kaybi ---
        elif secim < 0.72:
            adaylar = [i for i, k in enumerate(kelimeler)
                       if _turkce_kaybi(k) != k]
            if not adaylar:
                continue
            yer = rnd.choice(adaylar)
            yeni = _turkce_kaybi(kelimeler[yer])
            yapilan.append(f"tr_kaybi: {kelimeler[yer]} -> {yeni}")
            kelimeler[yer] = yeni

        # --- kelime sirasi degistir ---
        elif secim < 0.85:
            if len(kelimeler) < 4:
                continue
            i = rnd.randrange(len(kelimeler) - 1)
            kelimeler[i], kelimeler[i + 1] = kelimeler[i + 1], kelimeler[i]
            yapilan.append(f"sira: {kelimeler[i + 1]} <-> {kelimeler[i]}")

        # --- dolgu kelime ekle ---
        elif secim < 0.95:
            dolgu = rnd.choice(_DOLGU_KELIMELER)
            yer = rnd.randrange(len(kelimeler) + 1)
            kelimeler.insert(yer, dolgu)
            yapilan.append(f"dolgu_ekle: {dolgu}")

        # --- kelime dusur (en riskli - anlam kaybettirebilir) ---
        else:
            if len(kelimeler) <= MIN_KELIME:
                continue
            yer = rnd.randrange(len(kelimeler))
            yapilan.append(f"kelime_dusur: {kelimeler[yer]}")
            kelimeler.pop(yer)

    return " ".join(kelimeler), yapilan


# ==========================================================================
# ANA AKIS
# ==========================================================================
def main():
    ornek_sayisi = ORNEK_SAYISI
    seviye = BOZMA_SEVIYESI
    if len(sys.argv) > 1:
        ornek_sayisi = int(sys.argv[1])
    if len(sys.argv) > 2:
        seviye = int(sys.argv[2])

    ortak.baslik("ELLE DENETIM - YENI ACIKLAMALARDA PERFORMANS")

    # ------------------------------------------------------------- veri
    df = ortak.tablo_oku(config.VERI_TEMIZ)
    print(f"Corpus: {len(df):,} satir, {df['Neden_Hasar'].nunique()} cift")

    # Ayni metnin veride kac kez gectigi - EZBER PAYININ OLCUSU.
    # Islenmis metin uzerinden sayiyoruz, cunku model onu gordu.
    tekrar = df["Aciklama_Islenmis"].value_counts()

    # Cok kisa aciklamalari disarida birak - onlarda zaten sinyal yok,
    # listeyi doldurup gercek hatalari gizlerler.
    kelime_sayisi = df["Aciklama"].astype(str).str.split().str.len()
    havuz = df[kelime_sayisi >= MIN_KELIME]
    print(f"Ornekleme havuzu: {len(havuz):,} satir "
          f"(en az {MIN_KELIME} kelime)")

    if len(havuz) == 0:
        raise ValueError("Ornekleme havuzu bos - MIN_KELIME degerini dusurun.")

    n = min(ornek_sayisi, len(havuz))
    ornek = havuz.sample(n=n, random_state=TOHUM).reset_index(drop=True)
    print(f"Cekilen ornek   : {n:,}")

    # ------------------------------------------------------------ motor
    durum = motor.motoru_yukle()
    motor_adi = durum.tur
    kaskad = (durum.semantik is not None
              and getattr(durum.semantik, "hazir", False)
              and config.SEMANTIK_KATMAN_AKTIF)
    print(f"Motor           : {motor_adi}  ({len(durum.siniflar)} cift)")
    print(f"Ikinci katman   : {'AKTIF' if kaskad else 'kapali'}")
    print(f"Bozma seviyesi  : {seviye}  "
          f"({'bozma yok - saf ezber olcumu' if seviye == 0 else 'hafif/orta/agir'})")

    if kaskad:
        print("\n[!] Ikinci katman acik. Tetiklenen her satirda gomme")
        print("    hesaplanir; 5000 satir birkac dakika surebilir.")

    ortak.alt_baslik("TAHMINLER")
    rnd = random.Random(TOHUM)
    satirlar = []

    for sayac, satir in ornek.iterrows():
        ham = str(satir["Aciklama"])
        bozulmus, degisiklikler = boz(ham, seviye, rnd)

        adaylar, bilgi = motor.tahmin_et(
            bozulmus,
            kac_aday=GOSTERILECEK_ADAY,
            kesif_uygula=False,      # kesif siralamayi karistirir - kapali
        )

        gercek = str(satir["Neden_Hasar"])
        tahmin_listesi = [f"{a['neden']} || {a['hasar']}" for a in adaylar]

        # Eslesme: dogru cevap kacinci sirada?
        if gercek in tahmin_listesi:
            sira = tahmin_listesi.index(gercek) + 1
            eslesme = "EVET" if sira == 1 else "HAYIR"
        else:
            sira = 0
            eslesme = "HAYIR"

        ilk = adaylar[0] if adaylar else {}
        kayit = {
            "Sira": sayac + 1,
            "Ham_Aciklama": ham,
            "Bozulmus_Aciklama": bozulmus,
            "Yapilan_Degisiklik": " | ".join(degisiklikler),
            "Modelin_Gordugu": bilgi.get("islenmis_metin", ""),
            "Saha_Neden": str(satir["Neden"]),
            "Saha_Hasar": str(satir["Hasar"]),
            "Model_Neden": ilk.get("neden", ""),
            "Model_Hasar": ilk.get("hasar", ""),
            "Eslesti": eslesme,
            "Dogru_Cevap_Sirasi": sira,          # 0 = listede yok
            "Ilk_5_Icinde": "EVET" if 1 <= sira <= 5 else "HAYIR",
            "Guven": round(ilk.get("guven", 0.0), 4),
            "Nisbi_Guc": round(ilk.get("nisbi_guc", 0.0), 1),
            "Kullanilan_Model": bilgi.get("katman", motor_adi.upper()),
            "Ikinci_Katman_Tetigi": bilgi.get("semantik_tetik", ""),
            "Bilinmeyen_Kelime_Orani": round(bilgi.get("bilinmeyen_oran", 0), 2),
            "Bilinmeyen_Kelimeler": ", ".join(
                bilgi.get("bilinmeyen_kelimeler", [])[:8]),
            "Corpusta_Tekrar": int(tekrar.get(satir["Aciklama_Islenmis"], 0)),
        }
        for k in range(2, GOSTERILECEK_ADAY + 1):
            kayit[f"Aday_{k}"] = (tahmin_listesi[k - 1]
                                  if len(tahmin_listesi) >= k else "")
        satirlar.append(kayit)

        if (sayac + 1) % 250 == 0:
            print(f"   {sayac + 1:,} / {n:,}")

    denetim = pd.DataFrame(satirlar)

    # ------------------------------------------------------------- ozet
    ortak.alt_baslik("SONUC")
    top1 = (denetim["Dogru_Cevap_Sirasi"] == 1).mean()
    top5 = (denetim["Ilk_5_Icinde"] == "EVET").mean()
    print(f"Top-1 eslesme : %{100 * top1:.1f}")
    print(f"Top-5 eslesme : %{100 * top5:.1f}")

    # Ezber payini gorunur kil: tek kez gecen metinler vs cok tekrar edenler
    tek = denetim[denetim["Corpusta_Tekrar"] <= 1]
    cok = denetim[denetim["Corpusta_Tekrar"] > 1]
    print("")
    print("EZBER PAYI (ayni metin corpusta kac kez geciyor)")
    print(f"{'kume':<26}{'satir':>8}{'Top-1':>9}{'Top-5':>9}")
    for ad, alt in (("tek kez gecen metin", tek),
                    ("birden fazla gecen", cok)):
        if len(alt) == 0:
            continue
        print(f"{ad:<26}{len(alt):>8,}"
              f"{100 * (alt['Dogru_Cevap_Sirasi'] == 1).mean():>8.1f}%"
              f"{100 * (alt['Ilk_5_Icinde'] == 'EVET').mean():>8.1f}%")
    print("")
    print("'tek kez gecen metin' satiri gercege en yakin olan. Aradaki")
    print("fark buyukse model genellemiyor, ezberliyor demektir.")

    ozet = pd.DataFrame([
        {"Olcu": "Ornek sayisi", "Deger": n},
        {"Olcu": "Kullanilan motor", "Deger": motor_adi},
        {"Olcu": "Ikinci katman", "Deger": "AKTIF" if kaskad else "kapali"},
        {"Olcu": "Bozma seviyesi", "Deger": seviye},
        {"Olcu": "Top-1 eslesme", "Deger": f"%{100 * top1:.1f}"},
        {"Olcu": "Top-5 eslesme", "Deger": f"%{100 * top5:.1f}"},
        {"Olcu": "Top-1 (tek kez gecen metin)",
         "Deger": (f"%{100 * (tek['Dogru_Cevap_Sirasi'] == 1).mean():.1f}"
                   if len(tek) else "-")},
        {"Olcu": "Top-5 (tek kez gecen metin)",
         "Deger": (f"%{100 * (tek['Ilk_5_Icinde'] == 'EVET').mean():.1f}"
                   if len(tek) else "-")},
        {"Olcu": "Ikinci katman tetiklenen satir",
         "Deger": int((denetim["Ikinci_Katman_Tetigi"] != "").sum())},
        {"Olcu": "Ortalama bilinmeyen kelime orani",
         "Deger": f"%{100 * denetim['Bilinmeyen_Kelime_Orani'].mean():.1f}"},
        {"Olcu": "Bozulan satir",
         "Deger": int((denetim["Yapilan_Degisiklik"] != "").sum())},
    ])

    # En cok karisan ciftler - taksonomi tartismasinin veri kaniti
    hatalar = denetim[denetim["Dogru_Cevap_Sirasi"] != 1]
    karisiklik = (hatalar.groupby(
        [hatalar["Saha_Neden"] + " || " + hatalar["Saha_Hasar"],
         hatalar["Model_Neden"] + " || " + hatalar["Model_Hasar"]])
        .size().reset_index(name="Adet")
        .sort_values("Adet", ascending=False).head(100))
    karisiklik.columns = ["Sahanin_Girdigi", "Modelin_Dedigi", "Adet"]

    # ----------------------------------------------------------- kaydet
    CIKTI_DOSYASI.parent.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(CIKTI_DOSYASI, engine="openpyxl") as yazici:
        denetim.to_excel(yazici, sheet_name="Denetim", index=False)
        ozet.to_excel(yazici, sheet_name="Ozet", index=False)
        karisiklik.to_excel(yazici, sheet_name="En_Cok_Karisanlar", index=False)

        # Okunabilirlik: sutun genisligi + baslik dondurma
        sayfa = yazici.sheets["Denetim"]
        sayfa.freeze_panes = "A2"
        genislikler = {
            "Ham_Aciklama": 55, "Bozulmus_Aciklama": 55,
            "Yapilan_Degisiklik": 35, "Modelin_Gordugu": 45,
            "Saha_Neden": 30, "Saha_Hasar": 30,
            "Model_Neden": 30, "Model_Hasar": 30,
            "Bilinmeyen_Kelimeler": 30, "Kullanilan_Model": 22,
        }
        for sutun_no, ad in enumerate(denetim.columns, start=1):
            harf = sayfa.cell(row=1, column=sutun_no).column_letter
            sayfa.column_dimensions[harf].width = genislikler.get(ad, 14)

    ortak.alt_baslik("KAYDEDILDI")
    print(f"   {CIKTI_DOSYASI}")
    print("")
    print("NASIL INCELENIR")
    print("   1. 'Eslesti' sutununu HAYIR'a filtreleyin")
    print("   2. 'Corpusta_Tekrar' = 1 olanlara oncelik verin - gercek")
    print("      genelleme hatalari orada")
    print("   3. 'Dogru_Cevap_Sirasi' = 0 olanlar en kotusu: dogru cevap")
    print("      ilk 5'te bile yok")
    print("   4. 'En_Cok_Karisanlar' sayfasi taksonomi sorunlarini gosterir -")
    print("      surekli birbirine karisan iki kod sahada da ayrilmiyordur")
    print("")
    print("Farkli bozma seviyeleriyle tekrar calistirip skorun nasil")
    print("dustugune bakin:  python 10_elle_denetim.py 5000 0")


if __name__ == "__main__":
    main()