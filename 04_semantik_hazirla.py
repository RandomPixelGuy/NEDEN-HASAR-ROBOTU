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

    # Etiketler SECILI MOTORDAN alinir (config.MOTOR_TURU). Semantik katman
    # SADECE bu etiketler uzerinde calisir, boylece katalog kisiti asla
    # delinmez.
    #
    # DIKKAT: motoru degistirirseniz (orn. fasttext -> sgd) etiket kumesi de
    # degisebilir; bu asamayi YENIDEN calistirin, yoksa ikinci katman
    # birincinin bilmedigi etiketlere puan dagitir.
    import motor as motor_modulu
    etiketler = motor_modulu.etiketleri_getir()
    print(f"Secili motor: {config.MOTOR_TURU}")
    print(f"Motorun bildigi cift sayisi: {len(etiketler):,}")

    print(f"\nGomme modeli yukleniyor: {config.SEMANTIK_MODEL}")
    print("(Ilk calistirmada internetten indirilir, birkac dakika surebilir.)")

    aciklamalar = ortak.kod_aciklamalari_oku()
    print(f"Es anlamli tanimlanan kod sayisi: {len(aciklamalar)}")
    print(f"   ({config.KOD_ACIKLAMALARI_DOSYASI})")
    print("   Bu dosya bu katmanin en onemli ayaridir: sahada kullanilan")
    print("   kelime katalogdakinden farkliysa (calinti / hirsizlik) bagi")
    print("   kuran sey buradaki es anlamlilardir.")

    katman = semantik.SemantikKatman(model_adi=config.SEMANTIK_MODEL)
    katman.kur(etiketler, aciklamalar)

    if not katman.hazir:
        print("\n[!] Semantik katman hazirlanamadi:")
        print("   " + str(katman.hata))
        print("\nSistem bu katman olmadan calismaya devam eder.")
        print("Kurmak icin:  pip install sentence-transformers")
        return

    ortak.nesne_kaydet(katman, config.SEMANTIK_DOSYASI)

    print(f"\n[OK] Hazir. {len(etiketler):,} cift gomuldu.")
    print(f"Kaydedildi: {config.SEMANTIK_DOSYASI}")

    # --- gercekte NE gomuldu: es anlamlilar uygulanmis mi? ---
    ortak.alt_baslik("GOMULEN METINLERDEN ORNEKLER")
    print("Model kod adini degil asagidaki metni gordu. Es anlamli")
    print("ekledikleriniz burada gorunmuyorsa kod adi yazimi tutmamistir.")
    zenginlesmis = [
        (e, m) for e, m in zip(katman.etiketler, katman.gomulen_metinler)
        if any(a in ortak.kod_normalize(e).split(" || ")
               for a in aciklamalar)
    ]
    for etiket, metin in (zenginlesmis or
                          list(zip(katman.etiketler,
                                   katman.gomulen_metinler)))[:5]:
        print(f"   {etiket}")
        print(f"      -> {metin[:110]}")

    # --- hizli akil saglamasi ---
    ortak.alt_baslik("HIZLI TEST")
    print("Sifir-atis eslestirme: bu cumlelerin egitim verisinde")
    print("karsiligi olmasa bile kod adlariyla eslesebilmeli.\n")

    # Bu cumlelerdeki "calinti / calinmis / soktuler" kelimeleri tablo-1'de
    # ya hic gecmiyor ya cok nadir. Birinci katman bunlari okuyamaz; bu
    # katmanin isi tam olarak burasi.
    ornekler = [
        "kablo calinmis",
        "trafo panosundan calinti var",
        "iletkenleri soktuler goturmusler",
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

    print("Yukaridaki ornekler HIRSIZLIK ile eslesmiyorsa:")
    print(f"   -> {config.KOD_ACIKLAMALARI_DOSYASI.name} icine ilgili kodun")
    print("      es anlamlilarini ekleyip bu asamayi TEKRAR calistirin.")
    print("      (Model yeniden egitilmez, sadece gommeler hesaplanir -")
    print("       saniyeler surer. Istediginiz kadar deneyebilirsiniz.)")
    print()
    print("SIRADAKI ADIM: streamlit run 05_arayuz.py")


if __name__ == "__main__":
    main()