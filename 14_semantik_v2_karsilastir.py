# -*- coding: utf-8 -*-
"""
ASAMA 14 — SEMANTIK V2 KONTROLLU TEST
=====================================

Hazırlanmış semantik_v2.pkl modelini kullanarak yeni cümleleri test eder.

KULLANIM
    Hazır örnekler:
        python3 14_semantik_v2_karsilastir.py

    Kendi açıklaman:
        python3 14_semantik_v2_karsilastir.py \
            "Dal girmiş kontaktörde arıza var" \
            "YA ARIZA" \
            "YA-BİNA"
"""

import sys

import config
import ortak


SEMANTIK_V2_DOSYASI = config.CIKTI_KLASORU / "semantik_v2.pkl"


def uygun_adaylari_getir(kisit, kod_aciklamasi, katalog_turu):
    kod = ortak.kod_normalize(kod_aciklamasi)
    tur = ortak.kod_normalize(katalog_turu)

    adaylar = kisit.get(
        "tur_ve_tipe_gore_ciftler",
        {},
    ).get((tur, kod), set())

    if adaylar:
        return sorted(adaylar)

    return sorted(
        kisit.get("tipe_gore_ciftler", {}).get(kod, set())
    )


def test_et(semantik, kisit, aciklama, kod_aciklamasi, katalog_turu):
    adaylar = uygun_adaylari_getir(
        kisit,
        kod_aciklamasi,
        katalog_turu,
    )

    print()
    print("=" * 90)
    print("KOD AÇIKLAMASI :", kod_aciklamasi)
    print("KATALOG TÜRÜ   :", katalog_turu)
    print("AÇIKLAMA       :", aciklama)
    print("ADAY SAYISI    :", len(adaylar))
    print("-" * 90)

    sonuclar = semantik.adaylari_sirala(
        aciklama=aciklama,
        aday_ciftler=adaylar,
        kod_aciklamasi=kod_aciklamasi,
        katalog_turu=katalog_turu,
        kac_aday=10,
    )

    for sonuc in sonuclar:
        print(
            f"{sonuc['sira']:>2}. "
            f"{sonuc['neden']} -> {sonuc['hasar']}"
        )
        print(
            f"    toplam={sonuc['toplam_skor']:.4f} | "
            f"neden={sonuc['neden_semantik']:.4f} | "
            f"hasar={sonuc['hasar_semantik']:.4f} | "
            f"neden_bonus={sonuc['neden_bonus']:.2f} | "
            f"hasar_bonus={sonuc['hasar_bonus']:.2f}"
        )

        if sonuc["neden_eslesen_ipuclari"]:
            print(
                "    neden eşleşmesi: "
                + ", ".join(sonuc["neden_eslesen_ipuclari"])
            )

        if sonuc["hasar_eslesen_ipuclari"]:
            print(
                "    hasar eşleşmesi: "
                + ", ".join(sonuc["hasar_eslesen_ipuclari"])
            )


def main():
    kisit = ortak.nesne_yukle(config.KATALOG_CIKTI)
    semantik = ortak.nesne_yukle(SEMANTIK_V2_DOSYASI)

    if len(sys.argv) >= 4:
        testler = [
            {
                "aciklama": sys.argv[1],
                "kod_aciklamasi": sys.argv[2],
                "katalog_turu": sys.argv[3],
            }
        ]
    else:
        testler = [
            {
                "aciklama": "Dal girmiş kontaktörde arıza var",
                "kod_aciklamasi": "YA ARIZA",
                "katalog_turu": "YA-BİNA",
            },
            {
                "aciklama": "Kablo çalınmış ve yerinde bulunamamış",
                "kod_aciklamasi": "YA ARIZA",
                "katalog_turu": "YA-HAVAİ",
            },
            {
                "aciklama": "Araç çarpması sonucu direk kırılmış",
                "kod_aciklamasi": "YA ARIZA",
                "katalog_turu": "YA-HAVAİ",
            },
        ]

    for test in testler:
        test_et(
            semantik,
            kisit,
            test["aciklama"],
            test["kod_aciklamasi"],
            test["katalog_turu"],
        )


if __name__ == "__main__":
    main()