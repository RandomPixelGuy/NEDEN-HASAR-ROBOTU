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
import ortak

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


def tahmin_et(aciklama, kac_aday=None, min_guven=None,
              siparis_tipi=None, kesif_uygula=True):
    """
    ANA FONKSIYON.

    GIRDI
        aciklama (str)      : sahadaki calisanin yazdigi serbest metin
        kac_aday (int)      : kac aday dondurulecek (None -> config)
        min_guven (float)   : bu esigin altindaki adaylar gosterilmez
        siparis_tipi (str)  : biliniyorsa aday havuzunu daraltir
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

    bilgi = {"islenmis_metin": "", "kesif_modu": False, "aday_havuzu": 0,
             "en_yuksek_guven": 0.0, "en_yuksek_nisbi_guc": 0.0,
             "zayif_sinyal": True}

    if not aciklama or not str(aciklama).strip():
        return [], bilgi

    # --- metni modelin gordugu hale getir (egitimdekiyle AYNI islem) ---
    islenmis = ortak.metin_temizle(
        aciklama, _MOTOR.elenen, _MOTOR.korunan, _MOTOR.yazim
    )
    bilgi["islenmis_metin"] = islenmis
    if not islenmis.strip():
        return [], bilgi

    # --- olasiliklari hesapla ---
    vektor = _MOTOR.vektorlestirici.transform([islenmis])
    olasiliklar = _MOTOR.model.predict_proba(vektor)[0]
    siniflar = _MOTOR.model.classes_

    # --- siparis tipi filtresi (varsa aday havuzunu daralt) ---
    izinli = None
    if siparis_tipi and _MOTOR.kisit and "tipe_gore_ciftler" in _MOTOR.kisit:
        tip_anahtari = ortak.kod_normalize(siparis_tipi)
        tip_ciftleri = _MOTOR.kisit["tipe_gore_ciftler"].get(tip_anahtari)
        if tip_ciftleri:
            izinli = {f"{n} || {h}" for n, h in tip_ciftleri}

    if izinli:
        maske = np.array([s in izinli for s in siniflar])
        if maske.any():
            olasiliklar = np.where(maske, olasiliklar, 0.0)
            toplam = olasiliklar.sum()
            if toplam > 0:
                olasiliklar = olasiliklar / toplam   # yeniden normalize et
            bilgi["aday_havuzu"] = int(maske.sum())
        else:
            bilgi["aday_havuzu"] = len(siniflar)
    else:
        bilgi["aday_havuzu"] = len(siniflar)

    # --- en iyi adaylari sec ---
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


