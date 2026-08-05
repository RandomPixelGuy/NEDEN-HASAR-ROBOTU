import config
import ortak


def main():
    kisit = ortak.nesne_yukle(config.KATALOG_CIKTI)

    print("\nKATALOG.PKL ANAHTARLARI")
    print("-" * 50)
    for anahtar in sorted(kisit.keys()):
        print(anahtar)

    katalog_turleri = kisit.get("katalog_turleri", [])
    tur_ve_tip = kisit.get("tur_ve_tipe_gore_ciftler", {})
    turune_gore_tipler = kisit.get("katalog_turune_gore_tipler", {})
    tipe_gore = kisit.get("tipe_gore_ciftler", {})

    print("\nSAYILAR")
    print("-" * 50)
    print("Katalog türü sayısı:", len(katalog_turleri))
    print("Kod açıklaması sayısı:", len(tipe_gore))
    print(
        "Katalog türü + kod açıklaması kombinasyonu:",
        len(tur_ve_tip),
    )

    print("\nİLK KATALOG TÜRLERİ")
    print("-" * 50)
    for katalog_turu in katalog_turleri[:10]:
        print("-", katalog_turu)

    print("\nİLK HİYERARŞİ KAYITLARI")
    print("-" * 50)

    for sayac, anahtar in enumerate(tur_ve_tip, start=1):
        katalog_turu, kod_aciklamasi = anahtar
        ciftler = tur_ve_tip[anahtar]

        print("\nKatalog türü :", katalog_turu)
        print("Kod açıklaması:", kod_aciklamasi)
        print("Aday sayısı   :", len(ciftler))

        for neden, hasar in sorted(ciftler)[:5]:
            print("  ", neden, "->", hasar)

        if sayac >= 5:
            break

    print("\nKATALOG TÜRÜNE GÖRE KOD AÇIKLAMALARI")
    print("-" * 50)

    for katalog_turu in katalog_turleri[:5]:
        tipler = turune_gore_tipler.get(katalog_turu, [])
        print(katalog_turu, ":", tipler)


if __name__ == "__main__":
    main()