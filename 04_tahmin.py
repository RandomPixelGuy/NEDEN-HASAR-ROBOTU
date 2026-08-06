# -*- coding: utf-8 -*-
"""
ASAMA 04 — TAHMIN MOTORU TESTI (TERMINAL)
=========================================

NE YAPAR
    Egitilmis modeli terminalden hizlica dener. Asil mantik motor.py
    dosyasindadir; bu dosya sadece onu cagirir ve sonucu okunakli basar.

NEDEN AYRI DOSYA
    Model dogru calisiyor mu diye her seferinde arayuzu acmak yavastir.
    Burada birkac ornek cumleyle saniyeler icinde kontrol edebilirsiniz.

KULLANIM
    python 04_tahmin.py                      -> hazir ornek cumlelerle test
    python 04_tahmin.py "kendi cumleniz"     -> kendi metninizle test
    python 04_tahmin.py "cumle 1" "cumle 2"  -> birden fazla metin
"""

import sys

import config
import motor
import ortak

ortak.konsolu_hazirla()


ORNEK_METINLER = [
    "tee412 cemal gursel mah bir adet demir direk duzeltildi agac dallari kesildi",
    "kablo kopmasi tespit edildi trafo bolgesinde onarim yapildi",
    "sigorta atmis yenilendi aboneden teyit alindi enerji normal",
    "yikimdan kesme icin kablo yeri isaretlendi",
    "kapisuyu mh mobil aydinlatma ihbari kablosu kopan bir adet armaturun tamiri yapildi",
]


def main():
    ortak.baslik("ASAMA 04 - TAHMIN MOTORU TESTI")

    metinler = sys.argv[1:] if len(sys.argv) > 1 else ORNEK_METINLER

    motor.motoru_yukle()
    print(f"Model yuklendi. Toplam aday: {len(motor.motoru_yukle().model.classes_)} cift\n")

    for metin in metinler:
        adaylar, bilgi = motor.tahmin_et(metin, kesif_uygula=False)
        print(
            "BERT doğrulayıcı:",
            bilgi.get("bert_dogrulayici_aktif")
        )

        if bilgi.get("bert_dogrulayici_hata"):
            print(
                "BERT hata:",
                bilgi["bert_dogrulayici_hata"]
            )
        print("-" * 74)
        print(f"ACIKLAMA  : {metin}")
        if bilgi.get("duzeltmeler"):
            print("DUZELTILDI :", ", ".join(
                f"{d['eski']} -> {d['yeni']} ({d['sebep']})"
                for d in bilgi["duzeltmeler"]))
        print(f"MODEL GORDU: {bilgi['islenmis_metin']}")
        if bilgi.get("semantik_tetiklendi"):
            print(f"KATMAN     : {bilgi['katman']}  (guven dusuktu, ikinci "
                  f"katman devreye girdi)")
        if not adaylar:
            print("   (guven esigini gecen aday yok - aciklama cok kisa olabilir)")
            continue
        for aday in adaylar:
            cubuk = "#" * min(30, int(aday["nisbi_guc"]))
            print(f"   {aday['sira']}. %{aday['guven']*100:5.2f}"
                  f"  (rastgeleden {aday['nisbi_guc']:.0f}x iyi) {cubuk}")
            print(f"      {aday['neden']}  ->  {aday['hasar']}")
            if aday.get("bert_uyum_puani") is not None:
                print(
                    f"      BERT uyum: "
                    f"%{aday['bert_uyum_puani'] * 100:.2f}"
                )
        if bilgi["zayif_sinyal"]:
            print("   [!] Sinyal zayif - aciklama detaylandirilmali.")
        print()

    print("-" * 74)
    print("SIRADAKI ADIM: streamlit run 05_arayuz.py")


if __name__ == "__main__":
    main()
