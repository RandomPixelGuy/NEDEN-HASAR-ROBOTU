# -*- coding: utf-8 -*-
"""
ASAMA 00 — TEST VERISI URETICI  (ISTEGE BAGLI)
==============================================

NE ICIN VAR
    Gercek 900 bin satirlik veriniz elinizde olmadan da tum pipeline'i
    bastan sona calistirip hatasiz oldugunu gorebilmeniz icin, katalogdan
    turetilmis SAHTE bir veri seti uretir.

    Uretilen veride bilincli olarak su sorunlar vardir (pipeline'in
    bunlari yakaladigini gormeniz icin):
      - satirlarin bir kisminda Neden/Hasar TAKAS EDILMIS
      - bazi satirlar katalogda olmayan uydurma kodlar tasiyor
      - SCADA + MANEVRA otomatik ciftinden bol miktarda satir var
      - farkli kalite siniflari, bos aciklamalar, cok kisa aciklamalar

GERCEK VERINIZI KULLANIRKEN BU DOSYAYI CALISTIRMAYIN.
    Gercek dosyanizi veri/ klasorune koyup config.ANA_VERI_DOSYASI
    ayarini ona yonlendirmeniz yeterli.

CALISTIRMA
    python 00_test_verisi_uret.py
"""

import random

import pandas as pd

import config
import ortak

ortak.konsolu_hazirla()

# Her kod cifti icin gercekci saha cumleleri uretmekte kullanilan parcalar
YER = ["tee412 cemal gursel mah", "bbn10 a kolu", "ted767 bolgesi",
       "kusallanni mh thu 149", "magaracik mh tee266 c kolu",
       "5105tm belediye", "2737tm e depari", "tee577 c kolu"]
FIIL = ["tespit edildi", "onarimi yapildi", "yenilendi", "kontrol edildi",
        "tamir edildi", "degistirildi", "muudahale edildi"]
SONUC = ["enerji normal", "abone teyidi alindi", "sebeke normale dondu",
         "ekip bolgeden ayrildi", "is tamamlandi"]


def cumle_uret(neden, hasar, rastgele):
    """Kod cifti ile iliskili, dogal gorunumlu bir aciklama uretir."""
    ipuclari = [k for k in ortak.tr_kucult(neden + " " + hasar).split() if len(k) > 4]
    rastgele.shuffle(ipuclari)
    govde = " ".join(ipuclari[:3])
    return (f"{rastgele.choice(YER)} {govde} {rastgele.choice(FIIL)} "
            f"{rastgele.choice(SONUC)}")


def main():
    ortak.klasorleri_hazirla()
    rastgele = random.Random(7)

    kat = pd.read_excel(config.KATALOG_DOSYASI, sheet_name=config.KATALOG_SAYFASI)
    ciftler = list({(ortak.kod_normalize(n), ortak.kod_normalize(h))
                    for n, h in zip(kat[config.KAT_SUTUN_NEDEN],
                                    kat[config.KAT_SUTUN_HASAR])
                    if ortak.kod_normalize(n) and ortak.kod_normalize(h)})

    satirlar = []
    kalite_secenekleri = ["YÜKSEK", "ORTA", "DÜŞÜK"]

    # 1) Normal satirlar: her cift icin 40-70 ornek
    for neden, hasar in ciftler:
        for _ in range(rastgele.randint(40, 70)):
            takas = rastgele.random() < 0.22          # %22 satir takas olsun
            satirlar.append({
                "Siparis_No": rastgele.randint(10**8, 10**9),
                "Aciklama": cumle_uret(neden, hasar, rastgele),
                "Neden": hasar if takas else neden,   # takasli satir
                "Hasar": neden if takas else hasar,
                "Aciklama_Kalite_Sinifi": rastgele.choices(
                    kalite_secenekleri, weights=[45, 40, 15])[0],
                "Kaynak_Dosya": "ters_dosya.xlsx" if takas else "duz_dosya.xlsx",
            })

    # 2) SCADA + MANEVRA otomatik cifti (bol miktarda, elenmeli)
    for _ in range(4000):
        satirlar.append({
            "Siparis_No": rastgele.randint(10**8, 10**9),
            "Aciklama": rastgele.choice([
                "otomatik kayit", "manevra", "", "scada uzerinden islem",
                "14776 tm den 14778 yonu nt birakildi manevra yapildi"]),
            "Neden": "SCADA",
            "Hasar": "MANEVRA",
            "Aciklama_Kalite_Sinifi": "DÜŞÜK",
            "Kaynak_Dosya": "duz_dosya.xlsx",
        })

    # 3) Katalog disi uydurma kodlar (ayiklanmali)
    for _ in range(700):
        satirlar.append({
            "Siparis_No": rastgele.randint(10**8, 10**9),
            "Aciklama": "eski sistemden aktarilan kayit",
            "Neden": "ESKI KOD X",
            "Hasar": "TANIMSIZ",
            "Aciklama_Kalite_Sinifi": "ORTA",
            "Kaynak_Dosya": "arsiv.xlsx",
        })

    # 4) Bos ve cok kisa aciklamalar (elenmeli)
    for _ in range(500):
        neden, hasar = rastgele.choice(ciftler)
        satirlar.append({
            "Siparis_No": rastgele.randint(10**8, 10**9),
            "Aciklama": rastgele.choice([None, "", "ok", "-", "tamam"]),
            "Neden": neden,
            "Hasar": hasar,
            "Aciklama_Kalite_Sinifi": "DÜŞÜK",
            "Kaynak_Dosya": "duz_dosya.xlsx",
        })

    df = pd.DataFrame(satirlar).sample(frac=1, random_state=7).reset_index(drop=True)
    ortak.tablo_yaz(df, config.ANA_VERI_DOSYASI)

    ortak.baslik("TEST VERISI URETILDI")
    print(f"Satir sayisi : {len(df):,}")
    print(f"Kaydedildi   : {config.ANA_VERI_DOSYASI}")
    print("\nDIKKAT: Bu SAHTE veridir. Gercek verinizle calisirken bu")
    print("script'i calistirmayin, kendi dosyanizi veri/ klasorune koyun.")
    print("\nSIRADAKI ADIM: python 01_katalog_hazirla.py")


if __name__ == "__main__":
    main()
