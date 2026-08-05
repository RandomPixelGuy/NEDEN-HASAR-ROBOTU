# -*- coding: utf-8 -*-
"""
motor.py — TAHMIN MOTORU (KUTUPHANE)
====================================

Bu dosya dogrudan calistirilmaz; hem 04_tahmin.py (terminal testi) hem de
05_arayuz.py (kullanici ekrani) tarafindan ICERI AKTARILIR.

NOT: Python, adi rakamla baslayan bir dosyayi (04_tahmin.py) modul olarak
iceri aktaramaz. Bu yuzden motor mantigi ayri ve gecerli isimli bu dosyada
tutulur. Asamalarin numarali isimleri sadece CALISTIRMA SIRASINI gosterir.

ONEMLI TASARIM KARARLARI

    1) MODEL BIR KERE YUKLENIR
       Model dosyasi buyuk; her tahminde diskten okumak arayuzu yavaslatir.
       _MotorDurumu sinifi modeli tembel (lazy) yukler ve bellekte tutar.

    2) SIPARIS TIPI FILTRESI
       Siparis tipi biliniyorsa (orn. "YB BAĞLANTI"), 897 aday yerine sadece
       o tipin adaylari degerlendirilir. YB Baglanti'da 6 aday var - orada is
       neredeyse kendiliginden bitiyor. Bedava dogruluk kazanci.

    3) NISBI GUC
       894 sinifli bir problemde rastgele tahmin %0.11'dir. %0.5'lik bir
       tahmin aslinda rastgeleden 4.5 kat iyidir. Mutlak yuzdeye bakip
       "dusuk" demek yaniltici olur; bu yuzden olasiligi rastgele seviyesine
       bolerek olcuyoruz.

    4) KESIF (EXPLORATION) - GERI BESLEME DONGUSU KORUMASI
       Model hep en sik secileni onerirse, calisan onu secer, model daha da
       emin olur ve veri zamanla saha gerceginden kopar (kendi kendini
       dogrulayan kehanet). Bunu onlemek icin vakalarin kucuk bir yuzdesinde
       siralama bilincli olarak karistirilir; boylece bozulmamis, tarafsiz
       veri akmaya devam eder.  Ayar: config.KESIF_ORANI
"""


import csv
import datetime
import random

import numpy as np

import config
import duzeltme
import ortak
import semantik

ortak.konsolu_hazirla()


class _MotorDurumu:
    """Model, vektorlestirici ve kelime listelerini bellekte tutan tekil nesne."""

    def __init__(self):
        self.model = None
        self.vektorlestirici = None
        self.elenen = None
        self.korunan = None
        self.yazim = None
        self.kisit = None
        self.cift_kaynagi = {}
        self.duzeltici = None
        self.semantik = None
        self.rastgele = random.Random()

    def hazir_mi(self):
        return self.model is not None

    def yukle(self, zorla=False):
        """Diskten yukler. zorla=True ise onbellegi yok sayip yeniden okur."""
        if self.hazir_mi() and not zorla:
            return
        self.model = ortak.nesne_yukle(config.MODEL_DOSYASI)
        self.vektorlestirici = ortak.nesne_yukle(config.VEKTORLESTIRICI)
        self.elenen = ortak.elenen_kelimeleri_oku()
        self.korunan = ortak.korunan_kelimeleri_oku()
        self.yazim = ortak.yazim_duzeltmeleri_oku()
        try:
            self.kisit = ortak.nesne_yukle(config.KATALOG_CIKTI)
        except FileNotFoundError:
            self.kisit = None
        # Her ciftin kaynagi: "KATALOG" (resmi) veya "GOZLEMLENEN" (veriden)
        try:
            self.cift_kaynagi = ortak.nesne_yukle(
                config.CIKTI_KLASORU / "cift_kaynagi.pkl")
        except FileNotFoundError:
            self.cift_kaynagi = {}
        # Egitimde kullanilan duzeltici. Tahmin aninda AYNISI kullanilmali,
        # yoksa model egitimde gordugunden farkli bir metin gorur.
        self.duzeltici = (duzeltme.duzeltici_yukle(config.DUZELTICI_DOSYASI)
                          if config.AUTOCORRECT_AKTIF else None)
        # Ikinci katman (kaskad). Yoksa None kalir, sistem tek katmanla calisir.
        self.semantik = semantik.katman_yukle()


_MOTOR = _MotorDurumu()


def motoru_yukle(zorla=False):
    """Arayuz bunu cagirarak modeli onceden bellege alabilir."""
    _MOTOR.yukle(zorla=zorla)
    return _MOTOR


def kelime_listelerini_tazele():
    """
    Kelime listeleri arayuzden duzenlendiginde cagrilir; motorun bellekteki
    kopyasini gunceller. (Model yeniden egitilmez - bunun icin 02 ve 03
    yeniden calistirilmalidir. Arayuz kullaniciya bunu hatirlatir.)
    """
    _MOTOR.elenen = ortak.elenen_kelimeleri_oku()
    _MOTOR.korunan = ortak.korunan_kelimeleri_oku()
    _MOTOR.yazim = ortak.yazim_duzeltmeleri_oku()
    if _MOTOR.duzeltici is not None:
        _MOTOR.duzeltici.korunan = _MOTOR.korunan


def tahmin_et(
    aciklama,
    kac_aday=None,
    min_guven=None,
    katalog_turu=None,
    kod_aciklamasi=None,
    siparis_tipi=None,
    kesif_uygula=True,
):
    """
    ANA FONKSIYON.

    GIRDI
        aciklama (str)      : sahadaki calisanin yazdigi serbest metin
        kac_aday (int)      : kac aday dondurulecek (None -> config)
        min_guven (float)   : bu esigin altindaki adaylar gosterilmez
        katalog_turu (str)  : siparisin katalog turu
        kod_aciklamasi (str): siparisin kod aciklamasi
        siparis_tipi (str)  : eski kodla uyumluluk icin kod aciklamasi
        kesif_uygula (bool) : geri besleme dongusu korumasi devrede mi

    CIKTI
        (adaylar, bilgi) ikilisi.

        adaylar: sozluk listesi, guvene gore azalan sirada
            [{"neden": "...", "hasar": "...", "guven": 0.72, "sira": 1}, ...]

        bilgi: tahmin hakkinda meta veri
            {"islenmis_metin": "...",     # modelin gercekte gordugu metin
             "kesif_modu": False,          # siralama karistirildi mi
             "aday_havuzu": 897,           # kac aday degerlendirildi
             "en_yuksek_guven": 0.72}
    """
    _MOTOR.yukle()

    kac_aday = kac_aday or config.VARSAYILAN_ADAY_SAYISI
    min_guven = config.MIN_GUVEN_ESIGI if min_guven is None else min_guven

    bilgi = {"islenmis_metin": "", "temizlenmis_metin": "", "duzeltmeler": [],
             "kesif_modu": False, "aday_havuzu": 0, "en_yuksek_guven": 0.0,
             "en_yuksek_nisbi_guc": 0.0, "zayif_sinyal": True,
             "katman": "SGD", "semantik_tetiklendi": False}

    if not aciklama or not str(aciklama).strip():
        return [], bilgi

    # --- metni modelin gordugu hale getir (egitimdekiyle AYNI islem) ---
    temizlenmis = ortak.metin_temizle(
        aciklama, _MOTOR.elenen, _MOTOR.korunan, _MOTOR.yazim
    )
    bilgi["temizlenmis_metin"] = temizlenmis

    # Yazim duzeltme - egitimdekiyle BIREBIR ayni duzeltici
    if _MOTOR.duzeltici is not None:
        islenmis, duzeltmeler = _MOTOR.duzeltici.duzelt_metin(temizlenmis)
        bilgi["duzeltmeler"] = duzeltmeler
    else:
        islenmis, bilgi["duzeltmeler"] = temizlenmis, []

    bilgi["islenmis_metin"] = islenmis
    if not islenmis.strip():
        return [], bilgi

    # --- olasiliklari hesapla ---
    vektor = _MOTOR.vektorlestirici.transform([islenmis])
    olasiliklar = _MOTOR.model.predict_proba(vektor)[0]
    siniflar = _MOTOR.model.classes_

    # --- siparis tipi filtresi (varsa aday havuzunu daralt) ---
        # --- katalog turu + kod aciklamasi filtresi -------------------------
    # Eski arayuz siparis_tipi adini kullaniyordu.
    # Yeni kodda bu alan kod_aciklamasi olarak adlandiriliyor.
    if kod_aciklamasi is None and siparis_tipi is not None:
        kod_aciklamasi = siparis_tipi

    izinli = None
    filtre_turu = "FILTRE_YOK"

    if _MOTOR.kisit:
        katalog_anahtari = (
            ortak.kod_normalize(katalog_turu)
            if katalog_turu
            else None
        )
        kod_anahtari = (
            ortak.kod_normalize(kod_aciklamasi)
            if kod_aciklamasi
            else None
        )

        # En guclu filtre:
        # katalog turu + kod aciklamasi birlikte biliniyor.
        if (
            katalog_anahtari
            and kod_anahtari
            and "tur_ve_tipe_gore_ciftler" in _MOTOR.kisit
        ):
            ciftler = _MOTOR.kisit[
                "tur_ve_tipe_gore_ciftler"
            ].get(
                (katalog_anahtari, kod_anahtari)
            )

            if ciftler:
                izinli = {
                    f"{neden} || {hasar}"
                    for neden, hasar in ciftler
                }
                filtre_turu = "KATALOG_TURU_VE_KOD_ACIKLAMASI"

        # Katalog turu yoksa eski davranisa geri don:
        # yalnizca kod aciklamasina gore filtrele.
        if (
            izinli is None
            and kod_anahtari
            and "tipe_gore_ciftler" in _MOTOR.kisit
        ):
            ciftler = _MOTOR.kisit[
                "tipe_gore_ciftler"
            ].get(kod_anahtari)

            if ciftler:
                izinli = {
                    f"{neden} || {hasar}"
                    for neden, hasar in ciftler
                }
                filtre_turu = "SADECE_KOD_ACIKLAMASI"

    # Model yalnizca egitimde gordugu siniflari uretebilir.
    # Bu nedenle katalog havuzu ile model siniflarinin kesisimini aliyoruz.
    if izinli:
        maske = np.array(
            [str(sinif) in izinli for sinif in siniflar],
            dtype=bool,
        )

        if maske.any():
            olasiliklar = np.where(
                maske,
                olasiliklar,
                0.0,
            )

            toplam = olasiliklar.sum()
            if toplam > 0:
                olasiliklar = olasiliklar / toplam

            bilgi["aday_havuzu"] = int(maske.sum())
        else:
            # Secilen hiyerarside izinli cift var ama model
            # bu ciftlerden hicbirini egitimde gormemis.
            olasiliklar = np.zeros_like(olasiliklar)
            bilgi["aday_havuzu"] = 0
    else:
        maske = np.ones(len(siniflar), dtype=bool)
        bilgi["aday_havuzu"] = len(siniflar)

    bilgi["filtre_turu"] = filtre_turu
    bilgi["katalog_turu"] = katalog_turu
    bilgi["kod_aciklamasi"] = kod_aciklamasi

    # --- en iyi adaylari sec ---
    # ------------------------------------------------------------------
    # KASKAD: birinci katmanin guveni dusukse ikinci katman devreye girer
    # ------------------------------------------------------------------
    bilgi["katman"] = "SGD"
    if (_MOTOR.semantik is not None
            and getattr(_MOTOR.semantik, "hazir", False)
            and config.SEMANTIK_KATMAN_AKTIF):
        # Nisbi guc: olasiligi rastgele seviyesine bolerek olcuyoruz
        sinif_sayisi_gecici = max(1, bilgi["aday_havuzu"])
        en_yuksek_nisbi = float(olasiliklar.max()) * sinif_sayisi_gecici

        if en_yuksek_nisbi < config.SEMANTIK_TETIK_NISBI_GUC:
            # Semantik katman islenmis metni degil HAM metni gorur:
            # dolgu kelimeleri de anlam tasir, gomme modeli onlardan
            # yararlanir (SGD'nin aksine).
            sem_etiketler, sem_skorlar = _MOTOR.semantik.skorla(aciklama)
            if sem_skorlar is not None:
                olasiliklar = semantik.skorlari_birlestir(
                    siniflar, olasiliklar,
                    sem_etiketler, sem_skorlar,
                    config.SEMANTIK_AGIRLIK,
                )
                                # Semantik katman filtre disindaki siniflara yeniden
                # puan vermis olabilir. Hiyerarsi maskesini tekrar uygula.
                if izinli is not None:
                    olasiliklar = np.where(
                        maske,
                        olasiliklar,
                        0.0,
                    )

                    toplam = olasiliklar.sum()
                    if toplam > 0:
                        olasiliklar = olasiliklar / toplam
                bilgi["katman"] = "SGD + SEMANTIK"
                bilgi["semantik_tetiklendi"] = True
                bilgi["tetik_nisbi_guc"] = en_yuksek_nisbi
        if bilgi["aday_havuzu"] == 0 or olasiliklar.sum() <= 0:
            bilgi["filtre_sonucu"] = (
            "Secilen katalog turu ve kod aciklamasi altinda "
            "modelin egitimde gordugu bir neden-hasar cifti yok."
        )
        return [], bilgi
        # Filtre uygulandiktan sonra modelin bildigi hicbir izinli sinif
    # kalmadiysa rastgele/ilgisiz aday gostermeyelim.
    if bilgi["aday_havuzu"] == 0 or float(olasiliklar.sum()) <= 0:
        bilgi["filtre_sonucu"] = (
            "Secilen katalog turu ve kod aciklamasi altinda "
            "modelin egitimde gordugu bir neden-hasar cifti yok."
        )
        bilgi["zayif_sinyal"] = True
        return [], bilgi

    kac = min(kac_aday, len(siniflar))
    en_iyi = np.argsort(-olasiliklar)[:kac]

    # NISBI GUC: olasiligi rastgele seviyesine bolerek olcuyoruz.
    # 894 sinifta rastgele = %0.11. %5'lik bir tahmin rastgeleden 45 kat iyi.
    # Mutlak yuzdeye bakip "dusuk" demek bu yuzden yaniltici olur.
    sinif_sayisi = max(1, bilgi["aday_havuzu"])

    adaylar = []
    for sayac, indeks in enumerate(en_iyi):
        guven = float(olasiliklar[indeks])
        # Esigi gecemeyen adaylari at - AMA ekrani bos birakma.
        if (guven < min_guven
                and sayac >= config.HER_ZAMAN_GOSTERILECEK_ADAY):
            continue
        etiket = str(siniflar[indeks])
        if " || " in etiket:
            neden, hasar = etiket.split(" || ", 1)
        else:
            neden, hasar = etiket, ""
        adaylar.append({
            "neden": neden,
            "hasar": hasar,
            "guven": guven,
            "nisbi_guc": guven * sinif_sayisi,
            # "KATALOG"    -> resmi katalogda var
            # "GOZLEMLENEN"-> katalogda yok, sahada duzenli kullanilmis
            "kaynak": _MOTOR.cift_kaynagi.get(etiket, "KATALOG"),
        })

    if adaylar:
        bilgi["en_yuksek_guven"] = adaylar[0]["guven"]
        bilgi["en_yuksek_nisbi_guc"] = adaylar[0]["nisbi_guc"]
        bilgi["zayif_sinyal"] = (
            adaylar[0]["nisbi_guc"] < config.DUSUK_GUVEN_UYARISI_NISBI
        )

    # --- kesif: geri besleme dongusu korumasi ---
    if (kesif_uygula and config.KESIF_ORANI > 0
            and len(adaylar) > 1
            and _MOTOR.rastgele.random() < config.KESIF_ORANI):
        _MOTOR.rastgele.shuffle(adaylar)
        bilgi["kesif_modu"] = True

    for sira, aday in enumerate(adaylar, start=1):
        aday["sira"] = sira

    return adaylar, bilgi


def secimi_kaydet(aciklama, adaylar, secilen_sira, secilen_neden,
                  secilen_hasar, kesif_modu=False):
    """
    Calisanin hangi oneriyi sectigini gunluge yazar.

    NEDEN ONEMLI
        Bu, projenin en degerli verisidir:
          - modelin GERCEK saha performansinin en durust olcusu
            (test setinden daha gercekci)
          - dogrulanmis yeni egitim verisi
          - dagilim kaymasini izleme imkani
        Sistem sahada calistikca model kendi kendini iyilestirebilir.
    """
    if not config.SECIMLERI_KAYDET:
        return
    yol = config.SECIM_GUNLUGU
    yol.parent.mkdir(parents=True, exist_ok=True)
    yeni_dosya = not yol.exists()
    with open(yol, "a", newline="", encoding="utf-8-sig") as f:
        yazici = csv.writer(f)
        if yeni_dosya:
            yazici.writerow([
                "zaman", "aciklama", "secilen_sira", "secilen_neden",
                "secilen_hasar", "model_1_neden", "model_1_hasar",
                "model_1_guven", "kesif_modu",
            ])
        ilk = adaylar[0] if adaylar else {}
        yazici.writerow([
            datetime.datetime.now().isoformat(timespec="seconds"),
            aciklama,
            secilen_sira,
            secilen_neden,
            secilen_hasar,
            ilk.get("neden", ""),
            ilk.get("hasar", ""),
            f"{ilk.get('guven', 0):.4f}",
            int(bool(kesif_modu)),
        ])


