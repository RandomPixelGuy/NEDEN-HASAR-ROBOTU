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
        self.model = None                # SGD modeli
        self.vektorlestirici = None
        self.fasttext_modeli = None      # fastText modeli
        self.fasttext_etiketleri = None
        self.siniflar = None             # her iki motorda ortak etiket dizisi
        self.elenen = None
        self.korunan = None
        self.yazim = None
        self.kisit = None
        self.cift_kaynagi = {}
        self.duzeltici = None
        self.semantik = None
        self.rastgele = random.Random()

    def hazir_mi(self):
        if config.MOTOR_TURU == "fasttext":
            return self.fasttext_modeli is not None
        return self.model is not None

    def yukle(self, zorla=False):
        """Diskten yukler. zorla=True ise onbellegi yok sayip yeniden okur."""
        if self.hazir_mi() and not zorla:
            return
        if config.MOTOR_TURU == "fasttext":
            self._fasttext_yukle()
        else:
            self.model = ortak.nesne_yukle(config.MODEL_DOSYASI)
            self.vektorlestirici = ortak.nesne_yukle(config.VEKTORLESTIRICI)
            self.siniflar = np.asarray(self.model.classes_)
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


    def _fasttext_yukle(self):
        """
        fastText modelini yukler.

        fastText kendi ikili bicimini kullanir (pickle degil), bu yuzden
        ayri bir yukleme yolu var. Etiket haritasi (kod -> "NEDEN || HASAR")
        yaninda pickle olarak duruyor.
        """
        try:
            import fasttext
        except ImportError:
            raise FileNotFoundError(
                "fasttext kurulu degil. Kurmak icin:\n"
                "    pip install fasttext-wheel\n"
                'Alternatif: config.py icinde MOTOR_TURU = "sgd" yapin.'
            )
        if not config.FASTTEXT_MODEL_DOSYASI.exists():
            raise FileNotFoundError(
                f"fastText modeli bulunamadi: {config.FASTTEXT_MODEL_DOSYASI}\n"
                "    -> Once 09_fasttext_egit.py calistirilmali."
            )
        # fastText her yuklemede stderr'e bilgilendirme uyarisi basar;
        # arayuzde gurultu yapmasin diye gecici olarak susturuyoruz.
        import contextlib, io
        with contextlib.redirect_stderr(io.StringIO()):
            self.fasttext_modeli = fasttext.load_model(
                str(config.FASTTEXT_MODEL_DOSYASI))
        self.fasttext_etiketleri = ortak.nesne_yukle(
            config.FASTTEXT_ETIKET_DOSYASI)
        # Etiket dizisini sabitliyoruz: tahminler bu siraya gore hizalanacak
        self.siniflar = np.asarray([
            self.fasttext_etiketleri[k.replace("__label__", "")]
            for k in self.fasttext_modeli.labels
        ], dtype=object)
        self._ft_indeks = {e: i for i, e in enumerate(self.siniflar)}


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

    bilgi = {"islenmis_metin": "", "temizlenmis_metin": "", "duzeltmeler": [],
             "kesif_modu": False, "aday_havuzu": 0, "en_yuksek_guven": 0.0,
             "en_yuksek_nisbi_guc": 0.0, "zayif_sinyal": True,
             "katman": config.MOTOR_TURU.upper(), "semantik_tetiklendi": False}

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

    # --- olasiliklari hesapla (motor turune gore) ---
    siniflar = _MOTOR.siniflar
    if config.MOTOR_TURU == "fasttext":
        # fastText yalnizca ilk k adayi dondurur; tam dagilimi istiyoruz ki
        # siparis tipi filtresi ve kaskad ayni sekilde calisabilsin.
        # DIKKAT: metin TEK BASINA degil, TEK ELEMANLI LISTE olarak
        # veriliyor. fastText'in tekil-metin yolu numpy 2.x ile uyumsuz
        # (np.array(..., copy=False) hatasi verir); toplu (batch) yol
        # sorunsuz calisir. Sonuc ayni, sadece guvenli yoldan gidiyoruz.
        kodlar, skorlar = _MOTOR.fasttext_modeli.predict(
            [islenmis.replace("\n", " ")], k=len(siniflar))
        kodlar, skorlar = kodlar[0], skorlar[0]
        olasiliklar = np.zeros(len(siniflar), dtype=np.float64)
        for kod, skor in zip(kodlar, skorlar):
            etiket = _MOTOR.fasttext_etiketleri.get(kod.replace("__label__", ""))
            indeks = _MOTOR._ft_indeks.get(etiket)
            if indeks is not None:
                olasiliklar[indeks] = float(skor)
        toplam = olasiliklar.sum()
        if toplam > 0:
            olasiliklar = olasiliklar / toplam
    else:
        vektor = _MOTOR.vektorlestirici.transform([islenmis])
        olasiliklar = _MOTOR.model.predict_proba(vektor)[0]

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
    # ------------------------------------------------------------------
    # KASKAD: birinci katmanin guveni dusukse ikinci katman devreye girer
    # ------------------------------------------------------------------
    bilgi["katman"] = config.MOTOR_TURU.upper()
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
                bilgi["katman"] = f"{config.MOTOR_TURU.upper()} + SEMANTIK"
                bilgi["semantik_tetiklendi"] = True
                bilgi["tetik_nisbi_guc"] = en_yuksek_nisbi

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


