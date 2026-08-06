# -*- coding: utf-8 -*-
"""
ASAMA 07 — SEMANTIK KATMAN HAZIRLAMA  (ISTEGE BAGLI)
====================================================

NE YAPAR
    Modelin uretebildigi tum Neden-Hasar ciftlerinin ADLARINI bir Turkce
    gomme modeliyle vektore cevirir ve diske kaydeder. Bu, kaskadin ikinci
    katmaninin bir kerelik hazirligidir.

NE ZAMAN CALISTIRILIR
    03_model_egit.py'den SONRA, ve yalnizca
    config.SEMANTIK_KATMAN_AKTIF = True ise.

    Bu asamayi hic calistirmazsaniz sistem eskisi gibi calisir; kaskad
    devre disi kalir, 00-06 hattina hicbir sey olmaz.

BAGIMLILIK
    pip install sentence-transformers

    Ilk calistirmada model internetten indirilir (birkac yuz MB).
    Sonraki calistirmalarda yerel onbellekten okunur, internet gerekmez.

CALISTIRMA
    python 07_semantik_hazirla.py
"""

import config
import ortak
import semantik

ortak.konsolu_hazirla()


def main():
    ortak.baslik("ASAMA 07 - SEMANTIK KATMAN HAZIRLAMA")

    if not config.SEMANTIK_KATMAN_AKTIF:
        print("config.SEMANTIK_KATMAN_AKTIF = False")
        print("Semantik katman kapali. Acmak icin config.py'yi duzenleyin.")
        print("Sistem bu katman olmadan da tam calisir.")
        return

    # Semantik katman klasik modelin bildigi siniflarla sinirli kalmasin.
    # Katalogdaki tum gecerli Neden-Hasar ciftlerinin adlarini gomuyoruz.
    kisit = ortak.nesne_yukle(config.KATALOG_CIKTI)

    etiketler = sorted(
        {
            f"{neden} || {hasar}"
            for neden, hasar in kisit["ciftler"]
        }
    )

    print(f"Katalogdaki semantik aday sayisi: {len(etiketler):,}")

    print(f"\nGomme modeli yukleniyor: {config.SEMANTIK_MODEL}")
    print("(Ilk calistirmada internetten indirilir, birkac dakika surebilir.)")

    katman = semantik.SemantikKatman(model_adi=config.SEMANTIK_MODEL)
    katman.kur(etiketler)

    if not katman.hazir:
        print("\n[!] Semantik katman hazirlanamadi:")
        print("   " + str(katman.hata))
        print("\nSistem bu katman olmadan calismaya devam eder.")
        print("Kurmak icin:  pip install sentence-transformers")
        return

    ortak.nesne_kaydet(katman, config.SEMANTIK_DOSYASI)

    print(f"\n[OK] Hazir. {len(etiketler):,} cift gomuldu.")
    print(f"Kaydedildi: {config.SEMANTIK_DOSYASI}")

    # --- hizli akil saglamasi ---
    ortak.alt_baslik("HIZLI TEST")
    print("Sifir-atis eslestirme: bu cumlelerin egitim verisinde")
    print("karsiligi olmasa bile kod adlariyla eslesebilmeli.\n")

    ornekler = [
        "kablo calinmis hirsizlik supheli",
        "firtina nedeniyle direk devrildi",
        "agac dali hatta temas etti",
    ]
    for ornek in ornekler:
        etiketler_, skorlar = katman.skorla(ornek)
        if skorlar is None:
            print(f"   {ornek}  ->  (skor uretilemedi)")
            continue
        en_iyi = sorted(zip(etiketler_, skorlar), key=lambda x: -x[1])[:3]
        print(f"   {ornek}")
        for etiket, skor in en_iyi:
            print(f"      {skor:.4f}  {etiket}")
        print()

    print("SIRADAKI ADIM: streamlit run 05_arayuz.py")


if __name__ == "__main__":
    main()
