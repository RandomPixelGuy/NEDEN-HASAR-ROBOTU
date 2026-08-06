# -*- coding: utf-8 -*-
import config
import ortak
from semantik_v2 import SemantikV2

SEMANTIK_V2_DOSYASI = config.CIKTI_KLASORU / "semantik_v2.pkl"
SEMANTIK_V2_RAPORU = config.CIKTI_KLASORU / "13_semantik_v2_raporu.txt"


def uygun_adaylari_getir(kisit, kod_aciklamasi, katalog_turu):
    kod = ortak.kod_normalize(kod_aciklamasi)
    tur = ortak.kod_normalize(katalog_turu)

    adaylar = kisit.get("tur_ve_tipe_gore_ciftler", {}).get((tur, kod), set())
    if adaylar:
        return sorted(adaylar)

    return sorted(kisit.get("tipe_gore_ciftler", {}).get(kod, set()))


def test_yaz(semantik, aciklama, kod_aciklamasi, katalog_turu, adaylar, rapor):
    rapor.extend([
        "",
        "=" * 80,
        f"Kod açıklaması : {kod_aciklamasi}",
        f"Katalog türü   : {katalog_turu}",
        f"Açıklama       : {aciklama}",
        f"Aday sayısı    : {len(adaylar)}",
        "-" * 80,
    ])

    if not adaylar:
        rapor.append("Bu seçim için aday bulunamadı.")
        return

    sonuclar = semantik.adaylari_sirala(
        aciklama=aciklama,
        aday_ciftler=adaylar,
        kod_aciklamasi=kod_aciklamasi,
        katalog_turu=katalog_turu,
        kac_aday=10,
    )

    for sonuc in sonuclar:
        rapor.append(
            f"{sonuc['sira']:>2}. "
            f"{sonuc['neden']} -> {sonuc['hasar']} | "
            f"toplam={sonuc['toplam_skor']:.4f} | "
            f"neden={sonuc['neden_semantik']:.4f} | "
            f"hasar={sonuc['hasar_semantik']:.4f} | "
            f"neden_bonus={sonuc['neden_bonus']:.2f} | "
            f"hasar_bonus={sonuc['hasar_bonus']:.2f}"
        )
        if sonuc["neden_eslesen_ipuclari"]:
            rapor.append("    neden ipucu: " + ", ".join(
                sonuc["neden_eslesen_ipuclari"]
            ))
        if sonuc["hasar_eslesen_ipuclari"]:
            rapor.append("    hasar ipucu: " + ", ".join(
                sonuc["hasar_eslesen_ipuclari"]
            ))


def main():
    ortak.klasorleri_hazirla()
    ortak.baslik("ASAMA 13 - SEMANTIK V2 HAZIRLAMA")

    kisit = ortak.nesne_yukle(config.KATALOG_CIKTI)
    ciftler = sorted(kisit["ciftler"])

    print(f"Katalog çifti : {len(ciftler):,}")

    semantik = SemantikV2(model_adi=config.SEMANTIK_MODEL)
    print("Neden ve hasar adları ayrı ayrı gömülüyor...")
    semantik.kur(ciftler)

    ortak.nesne_kaydet(semantik, SEMANTIK_V2_DOSYASI)

    rapor = [
        "SEMANTIK V2 HAZIRLAMA RAPORU",
        "=" * 80,
        f"Model       : {semantik.model_adi}",
        f"Neden sayısı: {len(semantik.nedenler)}",
        f"Hasar sayısı: {len(semantik.hasarlar)}",
        f"Çift sayısı : {len(ciftler)}",
    ]

    testler = [
        {
            "kod_aciklamasi": "YA ARIZA",
            "katalog_turu": "YA-BİNA",
            "aciklama": "Dal girmiş kontaktörde arıza var",
        },
        {
            "kod_aciklamasi": "YA ARIZA",
            "katalog_turu": "YA-HAVAİ",
            "aciklama": "Araç çarpması sonucu direk kırılmış",
        },
        {
            "kod_aciklamasi": "YA ARIZA",
            "katalog_turu": "YA-HAVAİ",
            "aciklama": "Kablo çalınmış ve yerinde bulunamamış",
        },
    ]

    for test in testler:
        adaylar = uygun_adaylari_getir(
            kisit,
            test["kod_aciklamasi"],
            test["katalog_turu"],
        )
        test_yaz(
            semantik,
            test["aciklama"],
            test["kod_aciklamasi"],
            test["katalog_turu"],
            adaylar,
            rapor,
        )

    SEMANTIK_V2_RAPORU.write_text(
        "\n".join(rapor),
        encoding="utf-8",
    )

    print(f"Kaydedildi: {SEMANTIK_V2_DOSYASI}")
    print(f"Rapor      : {SEMANTIK_V2_RAPORU}")
    print()
    print("\n".join(rapor[-35:]))


if __name__ == "__main__":
    main()