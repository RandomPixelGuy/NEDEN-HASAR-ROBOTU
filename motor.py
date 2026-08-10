# -*- coding: utf-8 -*-
"""
motor.py — TAHMIN MOTORU (KUTUPHANE)
====================================

Bu dosya dogrudan calistirilmaz; hem 04_tahmin.py (terminal testi) hem de
05_arayuz.py (kullanici ekrani) tarafindan ICERI AKTARILIR.

NOT: Python, adi rakamla baslayan bir dosyayi (04_tahmin.py) modul olarak
iceri aktaramaz. Bu yuzden motor mantigi ayri ve gecerli isimli bu dosyada
tutulur. Asamalarin numarali isimleri sadece CALISTIRMA SIRASINI gosterir.


TAKILABILIR MOTOR MIMARISI
--------------------------
Tahmin yapan modelin TURU tek bir ayardan secilir: config.MOTOR_TURU.
Her motor asagidaki kucuk sozlesmeyi yerine getirir; gerisi (metin
temizleme, siparis tipi filtresi, kaskad, nisbi guc, kesif, gunluk) motor
turunden BAGIMSIZ olarak ayni sekilde calisir:

    class XMotoru(_Motor):
        ad = "x"
        hazirlik_komutu = "python NN_x_egit.py"

        def yukle(self):
            # modeli diskten okur ve self.siniflar dizisini doldurur
            # (siniflar: ["NEDEN || HASAR", ...] seklinde numpy dizisi)

        def olasiliklar(self, islenmis_metin):
            # self.siniflar ile AYNI SIRADA, toplami 1 olan bir dizi doner

Yeni bir motor eklemek = bu iki metodu yazmak. Arayuzde, 04'te veya
config'in geri kalaninda hicbir degisiklik gerekmez.

Su an tanimli motorlar:
    fasttext  -> URETIM (varsayilan)
    sgd       -> eski hat; silinmedi, kapatildi. MOTOR_TURU="sgd" ile doner.
    berturk   -> henuz uygulanmadi; secilirse anlasilir hata verir, cokmez.


DIGER ONEMLI TASARIM KARARLARI

    1) MODEL BIR KERE YUKLENIR
       Model dosyasi buyuk; her tahminde diskten okumak arayuzu yavaslatir.
       _MotorDurumu sinifi modeli tembel (lazy) yukler ve bellekte tutar.
       config.MOTOR_TURU degisirse KENDILIGINDEN yeniden yukler.

    2) SIPARIS TIPI FILTRESI
       Siparis tipi biliniyorsa (orn. "YB BAGLANTI"), 897 aday yerine sadece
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
import feedback_hafizasi
import jargon_sozlugu
import ortak
import semantik

ortak.konsolu_hazirla()


# ==========================================================================
# MOTORLAR
# ==========================================================================
class _Motor:
    """Tum motorlarin ortak taban sinifi. Dogrudan kullanilmaz."""

    ad = "?"
    hazirlik_komutu = ""

    def __init__(self):
        self.siniflar = None      # np.ndarray(["NEDEN || HASAR", ...])

    def yukle(self):
        raise NotImplementedError

    def olasiliklar(self, islenmis_metin):
        raise NotImplementedError

    def bilinen_kelimeler(self):
        """
        Motorun egitimde gordugu kelime kumesi.

        Bilinmeyen-kelime tetigi bunu kullanir: cumlede motorun HIC gormedigi
        kelimeler varsa ("calinti"), birinci katman o kelimeyi yok sayar ve
        geri kalanina bakarak EMIN AMA YANLIS bir tahmin uretebilir. Bos kume
        dondurmek tetigi sessizce devre disi birakir.
        """
        return set()

    def ozet(self):
        return {
            "ad": self.ad,
            "sinif_sayisi": 0 if self.siniflar is None else len(self.siniflar),
        }


class FastTextMotoru(_Motor):
    """
    URETIM MOTORU.

    fastText kelimeleri alt-kelime (subword) karakter n-gramlarina bolerek
    temsil eder. Turkce eklemeli bir dil oldugu icin "baglanti / baglantisi /
    baglantida" ayni parcalari paylasir - kok bulmaya (stemming) gerek
    kalmadan cekim ekleri buyuk olcude hallolur.
    """

    ad = "fasttext"
    hazirlik_komutu = "python 09_fasttext_egit.py"

    def __init__(self):
        super().__init__()
        self.model = None
        self.etiket_haritasi = None      # kod -> "NEDEN || HASAR"
        self._indeks = {}                # etiket -> siniflar dizisindeki yer

    def yukle(self):
        try:
            import fasttext
        except ImportError:
            raise FileNotFoundError(
                "fasttext kurulu degil. Kurmak icin:\n"
                "    pip install fasttext-wheel\n"
                "(Windows'ta 'fasttext' paketi C++ derleyicisi ister ve\n"
                " genellikle basarisiz olur; 'fasttext-wheel' hazir\n"
                " derlenmis surumdur.)\n"
                "Alternatif: config.py icinde MOTOR_TURU = \"sgd\" yapin."
            )
        if not config.FASTTEXT_MODEL_DOSYASI.exists():
            raise FileNotFoundError(
                f"fastText modeli bulunamadi: {config.FASTTEXT_MODEL_DOSYASI}\n"
                f"    -> Once {self.hazirlik_komutu} calistirilmali."
            )
        # fastText her yuklemede stderr'e bilgilendirme uyarisi basar;
        # arayuzde gurultu yapmasin diye gecici olarak susturuyoruz.
        import contextlib
        import io
        with contextlib.redirect_stderr(io.StringIO()):
            self.model = fasttext.load_model(str(config.FASTTEXT_MODEL_DOSYASI))

        self.etiket_haritasi = ortak.nesne_yukle(config.FASTTEXT_ETIKET_DOSYASI)

        # Etiket dizisini SABITLIYORUZ: tahminler bu siraya gore hizalanacak.
        self.siniflar = np.asarray(
            [self.etiket_haritasi[k.replace("__label__", "")]
             for k in self.model.labels],
            dtype=object,
        )
        self._indeks = {e: i for i, e in enumerate(self.siniflar)}

    def olasiliklar(self, islenmis_metin):
        # fastText yalnizca ilk k adayi dondurur; tam dagilimi istiyoruz ki
        # siparis tipi filtresi ve kaskad ayni sekilde calisabilsin.
        #
        # ================== DIKKAT - BU KISIM NEDEN BOYLE YAZILDI =========
        # fastText'in Python sarmalayicisindaki UST SEVIYE predict() bozuk:
        #
        #   model.predict(metin, k=5)     -> numpy 2.x ile COKUYOR
        #        ("Unable to avoid copy..." - icerde np.array(copy=False) var)
        #
        #   model.predict([metin], k=5)   -> COKMUYOR AMA YANLIS SAYI VERIYOR
        #        Etiket SIRASI dogru, ancak olasilik dizisinin TUM elemanlari
        #        en yuksek olasiliga esit doner:
        #            [0.9725, 0.9725, 0.9725, 0.9725]
        #        Normalize edilince hepsi 1/k olur, yani DUZGUN DAGILIM.
        #
        # Sonucu: guven yuzdeleri, nisbi guc, renk kodlari ve kaskad tetigi
        # fastText'te anlamsizlasir - her tahmin "rastgele kadar iyi" gorunur.
        # Top-K metrikleri etkilenmez (onlar sadece siralamaya bakar), o
        # yuzden 08/09 raporlari dogru cikarken arayuz yanlis calisiyordu.
        #
        # COZUM: alt seviye C++ baglamasini dogrudan cagiriyoruz. Numpy'a hic
        # ugramaz, olasiliklari etiket etiket dogru dondurur.
        #     f.predict(metin, k, esik, unicode_hata_politikasi)
        #       -> [(olasilik, "__label__kod"), ...]
        # ==================================================================
        metin = islenmis_metin.replace("\n", " ")
        try:
            ciftler = self.model.f.predict(metin, len(self.siniflar),
                                           0.0, "strict")
        except (AttributeError, TypeError):
            # fastText surumu degisirse ust seviye yola dus. Olasiliklar
            # bozuk olabilir ama SIRALAMA dogru kalir - sistem calismaya
            # devam eder, sadece guven sayilari guvenilmez olur.
            kodlar, skorlar = self.model.predict([metin], k=len(self.siniflar))
            ciftler = list(zip(skorlar[0], kodlar[0]))

        dagilim = np.zeros(len(self.siniflar), dtype=np.float64)
        for skor, kod in ciftler:
            etiket = self.etiket_haritasi.get(kod.replace("__label__", ""))
            yer = self._indeks.get(etiket)
            if yer is not None:
                dagilim[yer] = float(skor)
        toplam = dagilim.sum()
        return dagilim / toplam if toplam > 0 else dagilim

    def bilinen_kelimeler(self):
        """Modelin egitimde gordugu kelimeler (bilinmeyen-kelime tetigi icin)."""
        return set(self.model.words) if self.model is not None else set()

    def ozet(self):
        bilgi = super().ozet()
        if self.model is not None:
            bilgi["sozluk"] = len(self.model.words)
        return bilgi


class SGDMotoru(_Motor):
    """
    ESKI HAT — TF-IDF + SGDClassifier.

    Silinmedi, kapatildi. config.MOTOR_TURU = "sgd" yazmak bu surume geri
    donmek icin yeterlidir; 03_model_egit.py, 08_fasttext_karsilastir.py ve
    TEST KODLARI/ altindaki analiz scriptleri de bu hatta calisir.

    Neden duruyor: fastText'in ustunlugu tek bir veri kesitinde olculdu.
    Veri degisince (yeni kaynak dosya, farkli kalite filtresi) karsilastirma
    tekrarlanabilsin diye referans hat korunuyor.
    """

    ad = "sgd"
    hazirlik_komutu = "python 03_model_egit.py"

    def __init__(self):
        super().__init__()
        self.model = None
        self.vektorlestirici = None

    def yukle(self):
        self.model = ortak.nesne_yukle(config.MODEL_DOSYASI)
        self.vektorlestirici = ortak.nesne_yukle(config.VEKTORLESTIRICI)
        self.siniflar = np.asarray(self.model.classes_)

    def olasiliklar(self, islenmis_metin):
        vektor = self.vektorlestirici.transform([islenmis_metin])
        return self.model.predict_proba(vektor)[0]

    def bilinen_kelimeler(self):
        # FeatureUnion kullaniliyorsa (KARAKTER_NGRAM_AKTIF) kelime
        # vektorlestiricisi ic icedir; bulamazsak tetigi sessizce kapatiriz.
        sozluk = getattr(self.vektorlestirici, "vocabulary_", None)
        if sozluk is None:
            try:
                sozluk = dict(self.vektorlestirici.transformer_list)[
                    "kelime"].vocabulary_
            except Exception:
                return set()
        # TF-IDF n-gramlari bosluk icerir; tek kelimelik olanlari aliyoruz.
        return {k for k in sozluk if " " not in k}


class BerturkMotoru(_Motor):
    """
    HENUZ UYGULANMADI — fastText yetersiz kalirsa doldurulacak.

    NE ZAMAN GEREKIR
        fastText de alt-kelime temsili kullanir ama BAGLAM gormez:
        "kablo calinmis" ile "kablo kopmus" onun icin cok benzer iki
        cumledir, cunku ortak parcalar agir basar. BERTurk baglami gorur.
        Karsiliginda ~50-100x yavastir ve pratikte GPU ister.

        Once fastText'in GORULMEMIS metin Top-5 skoruna bakin. Hedefi
        tutturuyorsa bu hatti hic acmayin - karmasiklik bedava degildir.

    EKLEMEK ICIN YAPILACAKLAR (baska hicbir dosyaya dokunulmaz)
        1. Bir egitim scripti yazin (orn. 10_berturk_egit.py):
             - cikti/veri_temiz.pkl okunur (fastText ile AYNI veri)
             - config.TEST_ORANI + config.RASTGELE_TOHUM ile AYNI bolme
               yapilir, yoksa karsilastirma gecersiz olur
             - AutoModelForSequenceClassification ile
               config.BERTURK_TEMEL_MODEL ince ayar edilir
             - model config.BERTURK_MODEL_KLASORU altina,
               etiket listesi config.BERTURK_ETIKET_DOSYASI'na kaydedilir
        2. Asagidaki iki metodu doldurun.
        3. config.py icinde MOTOR_TURU = "berturk" yapin.

    Katalog kisiti burada da mimarinin dogal sonucudur: siniflandirici
    yalnizca egitimde gordugu etiketlerden birini uretebilir.
    """

    ad = "berturk"
    hazirlik_komutu = "python 10_berturk_egit.py   (henuz yazilmadi)"

    def yukle(self):
        raise FileNotFoundError(
            "config.MOTOR_TURU = \"berturk\" secili, ancak BERTurk hatti\n"
            "henuz uygulanmadi.\n\n"
            "Yapilacaklar motor.py icindeki BerturkMotoru sinifinin\n"
            "aciklamasinda adim adim yazili.\n\n"
            "Simdilik config.py icinde MOTOR_TURU = \"fasttext\" (uretim)\n"
            "veya MOTOR_TURU = \"sgd\" (eski hat) kullanin."
        )

    def olasiliklar(self, islenmis_metin):
        raise NotImplementedError


# Kayit defteri. Yeni motor eklerken buraya bir satir eklenir.
MOTORLAR = {
    "fasttext": FastTextMotoru,
    "sgd": SGDMotoru,
    "berturk": BerturkMotoru,
}


def _motor_olustur(tur):
    """config.MOTOR_TURU degerinden motor nesnesi uretir."""
    anahtar = str(tur or "").strip().lower()
    if anahtar not in MOTORLAR:
        raise ValueError(
            f"\nconfig.MOTOR_TURU = \"{tur}\" tanimli bir motor degil.\n"
            f"Gecerli degerler: {', '.join(sorted(MOTORLAR))}\n"
            "-> config.py bolum 5'i kontrol edin."
        )
    return MOTORLAR[anahtar]()


def _semantik_esik(motor_turu):
    """
    Kaskad tetik esigi motora gore degisir: SGD'nin olasiliklari kalibre
    degil ve yayvan, fastText softmax ciktisi ise sivri. Ayni sayi iki
    motorda tamamen farkli tetiklenme sikligi uretir.

    config'de sozluk de tek sayi da yazilabilir; ikisi de kabul edilir.
    """
    ayar = getattr(config, "SEMANTIK_TETIK_NISBI_GUC", 5.0)
    if isinstance(ayar, dict):
        return float(ayar.get(motor_turu, ayar.get("fasttext", 5.0)))
    return float(ayar)


# ==========================================================================
# MOTOR DURUMU (bellekteki tekil nesne)
# ==========================================================================
class _MotorDurumu:
    """Model, kelime listeleri ve yardimci katmanlari bellekte tutar."""

    def __init__(self):
        self.tur = None                  # su an yuklu motorun turu
        self.motor = None                # _Motor turevi
        self.bilinen_kelimeler = set()   # birinci katmanin sozlugu
        self.elenen = None
        self.korunan = None
        self.yazim = None
        self.kisit = None
        self.cift_kaynagi = {}
        self.duzeltici = None
        self.semantik = None
        self.rastgele = random.Random()

    # ------------------------------------------------------------ ozellikler
    @property
    def siniflar(self):
        return None if self.motor is None else self.motor.siniflar

    @property
    def model(self):
        """Geriye donuk uyumluluk: TEST KODLARI/ altindaki scriptler icin."""
        return getattr(self.motor, "model", None)

    @property
    def vektorlestirici(self):
        """Geriye donuk uyumluluk: yalnizca SGD motorunda doludur."""
        return getattr(self.motor, "vektorlestirici", None)

    # --------------------------------------------------------------- yukleme
    def hazir_mi(self):
        """Model yuklu VE config'de secili motorla ayni mi?"""
        if self.motor is None or self.motor.siniflar is None:
            return False
        return self.tur == str(config.MOTOR_TURU or "").strip().lower()

    def yukle(self, zorla=False):
        """
        Diskten yukler. zorla=True ise onbellegi yok sayip yeniden okur.

        config.MOTOR_TURU degistiyse onbellek OTOMATIK gecersiz sayilir -
        kullanicinin ayrica bir sey yapmasi gerekmez.
        """
        if self.hazir_mi() and not zorla:
            return

        motor_nesnesi = _motor_olustur(config.MOTOR_TURU)
        motor_nesnesi.yukle()
        self.motor = motor_nesnesi
        self.tur = motor_nesnesi.ad
        # Bilinmeyen-kelime tetigi icin bir kez hesaplanir (yuz binlerce
        # kelime olabilir; her tahminde uretmek pahali olurdu).
        try:
            self.bilinen_kelimeler = motor_nesnesi.bilinen_kelimeler()
        except Exception:
            self.bilinen_kelimeler = set()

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


def etiketleri_getir():
    """
    Secili motorun uretebildigi Neden-Hasar ciftleri.

    07_semantik_hazirla.py bunu kullanir; boylece semantik katman hangi
    motor seciliyse ONUN etiket kumesiyle hizali kurulur.
    """
    _MOTOR.yukle()
    return list(_MOTOR.siniflar)


def motor_bilgisi():
    """Arayuzun kenar cubugunda gostermek icin kisa ozet."""
    _MOTOR.yukle()
    ozet = _MOTOR.motor.ozet()
    ozet["hazirlik_komutu"] = _MOTOR.motor.hazirlik_komutu
    return ozet


def kelime_listelerini_tazele():
    """
    Kelime listeleri arayuzden duzenlendiginde cagrilir; motorun bellekteki
    kopyasini gunceller. (Model yeniden egitilmez - bunun icin 02 ve ilgili
    egitim asamasi yeniden calistirilmalidir. Arayuz bunu hatirlatir.)
    """
    _MOTOR.elenen = ortak.elenen_kelimeleri_oku()
    _MOTOR.korunan = ortak.korunan_kelimeleri_oku()
    _MOTOR.yazim = ortak.yazim_duzeltmeleri_oku()
    if _MOTOR.duzeltici is not None:
        _MOTOR.duzeltici.korunan = _MOTOR.korunan


# ==========================================================================
# GIRDI KALITESI YARDIMCILARI
# ==========================================================================

GENEL_KELIMELER = {
    "iyi",
    "kotu",
    "kötü",
    "tamam",
    "ok",
    "evet",
    "hayir",
    "hayır",
    "var",
    "yok",
    "normal",
}


def anlamli_kelime_orani(metin):
    """
    Metindeki kelimelerin ne kadarinin secili motorun egitim sozlugunde
    bulundugunu olcer.

    Bu bir tahmin guveni DEGILDIR. Amaci, fastText/SGD'nin
    "kkshckshlkxhckx" gibi anlamsiz girdilere de zorla sinif
    uretmesini engellemektir.

    Motor kelime sozlugu saglamiyorsa filtreyi sessizce devre disi birakir.
    """
    if not metin:
        return 0.0

    if not _MOTOR.bilinen_kelimeler:
        return 1.0

    kelimeler = [
        k
        for k in str(metin).lower().split()
        if any(ch.isalpha() for ch in k)
    ]

    if not kelimeler:
        return 0.0

    bilinen = sum(
        1
        for k in kelimeler
        if k in _MOTOR.bilinen_kelimeler
    )

    return bilinen / len(kelimeler)


# ==========================================================================
# NEDEN KANIT KAPISI - OLUMSUZ HAVA SARTLARI
# ==========================================================================

HAVA_SINYALLERI = {
    "firtina",
    "fırtına",
    "ruzgar",
    "rüzgar",
    "yagmur",
    "yağmur",
    "kar",
    "buz",
    "yildirim",
    "yıldırım",
    "hava",
    "tipi",
    "sel",
    "dolu",
    "saganak",
    "sağanak",
}

# Testlerde 0.10 değeri, hava sinyali olmayan gerçekçi açıklamalarda
# "OLUMSUZ HAVA SARTLARI" baskınlığını belirgin biçimde azalttı;
# hava sinyali gerçekten varsa ise ceza uygulanmıyor.
OLUMSUZ_HAVA_KANITSIZ_CARPAN = 0.10


def metinde_hava_sinyali_var_mi(metin):
    """
    Açıklamada olumsuz hava şartını destekleyen açık bir kelime var mı?
    """
    if not metin:
        return False

    kucuk = ortak.tr_kucult(str(metin))

    kelimeler = set(
        kucuk.replace(",", " ")
        .replace(".", " ")
        .replace(";", " ")
        .replace(":", " ")
        .split()
    )

    return any(
        sinyal in kelimeler
        for sinyal in HAVA_SINYALLERI
    )


def neden_kanit_kapisi_uygula(
    aciklama,
    siniflar,
    olasiliklar,
):
    """
    OLUMSUZ HAVA SARTLARI açıklamada açık hava kanıtı olmadan
    gereğinden fazla yükseliyorsa puanını azaltır.

    Etiket tamamen yasaklanmaz; yalnızca kontrollü biçimde bastırılır.
    """
    yeni = np.asarray(
        olasiliklar,
        dtype=np.float64,
    ).copy()

    hava_var = metinde_hava_sinyali_var_mi(
        aciklama
    )

    if not hava_var:
        for i, etiket in enumerate(siniflar):
            if str(etiket).startswith(
                "OLUMSUZ HAVA SARTLARI ||"
            ):
                yeni[i] *= OLUMSUZ_HAVA_KANITSIZ_CARPAN

    toplam = yeni.sum()

    if toplam > 0:
        yeni = yeni / toplam

    return yeni, {
        "hava_sinyali_var": hava_var,
    }


# ==========================================================================
# ANA TAHMIN FONKSIYONU
# ==========================================================================
def tahmin_et(aciklama, kac_aday=None, min_guven=None,
              siparis_tipi=None, kesif_uygula=True):
    """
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
             "motor": "fasttext",         # karari veren hat
             "kesif_modu": False,         # siralama karistirildi mi
             "aday_havuzu": 897,          # kac aday degerlendirildi
             "en_yuksek_guven": 0.72}
    """
    _MOTOR.yukle()

    kac_aday = kac_aday or config.VARSAYILAN_ADAY_SAYISI
    min_guven = config.MIN_GUVEN_ESIGI if min_guven is None else min_guven

    bilgi = {
        "islenmis_metin": "",
        "temizlenmis_metin": "",
        "duzeltmeler": [],
        "kesif_modu": False,
        "aday_havuzu": 0,
        "en_yuksek_guven": 0.0,
        "en_yuksek_nisbi_guc": 0.0,
        "zayif_sinyal": True,
        "motor": _MOTOR.tur,
        "katman": _MOTOR.tur.upper(),
        "semantik_tetiklendi": False,

        # Girdi kalitesi
        "bilinen_kelime_orani": 1.0,
        "yetersiz_girdi": False,
        "yetersiz_girdi_sebebi": "",
        "feedback_kullanildi": False, "feedback_benzerlik": 0.0,
        "feedback_etiket": "", "feedback_agirligi": 0.0,
        "bulunan_jargonlar": [],

        # Olumsuz hava şartları kanıt kapısı
        "hava_sinyali_var": False,
        "hava_kanit_cezasi_uygulandi": False,
        "hava_kanitsiz_carpan": 1.0,
    }

    if not aciklama or not str(aciklama).strip():
        return [], bilgi

    # ------------------------------------------------------------------
    # ANLAMSIZ / YETERSIZ GIRDI - 1. KATMAN
    #
    # "iyi", "tamam", "normal" gibi teknik sinyal tasimayan tek kelimeler
    # veya harf icermeyen girdiler modele hic gonderilmez.
    # ------------------------------------------------------------------
    ham = str(aciklama).strip()
    ham_kucuk = ortak.tr_kucult(ham)

    ham_kelimeler = [
        k
        for k in ham_kucuk.split()
        if any(ch.isalpha() for ch in k)
    ]

    if (
        len(ham_kucuk) < 4
        or len(ham_kelimeler) == 0
        or (
            len(ham_kelimeler) == 1
            and ham_kelimeler[0] in GENEL_KELIMELER
        )
    ):
        bilgi["yetersiz_girdi"] = True
        bilgi["yetersiz_girdi_sebebi"] = (
            "Açıklama yeterli teknik bilgi içermiyor. "
            "Arızalanan ekipmanı, yapılan işlemi veya gözlenen durumu "
            "biraz daha detaylandırın."
        )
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
        bilgi["yetersiz_girdi"] = True
        bilgi["yetersiz_girdi_sebebi"] = (
            "Metin temizleme sonrasında anlamlı bir teknik ifade kalmadı."
        )
        return [], bilgi

    # ------------------------------------------------------------------
    # ANLAMSIZ / YETERSIZ GIRDI - 2. KATMAN
    #
    # fastText ve SGD her girdiye bir sinif vermeye calisir. Bu nedenle
    # "kkshckshlkxhckx" gibi rastgele karakter dizileri bile yuksek gorunen
    # bir nisbi guc uretebilir. Burada modelin egitim sozlugunde metnin
    # ne kadarinin temsil edildigine bakiyoruz.
    #
    # %20'nin altinda bilinen kelime varsa tahmin URETMIYORUZ.
    # Bu esik siniflandirma guveni degil, sadece girdi kalite filtresidir.
    # ------------------------------------------------------------------
    bilinen_oran = anlamli_kelime_orani(islenmis)
    bilgi["bilinen_kelime_orani"] = bilinen_oran

    if bilinen_oran < 0.20:
        bilgi["yetersiz_girdi"] = True
        bilgi["yetersiz_girdi_sebebi"] = (
            "Açıklamadaki ifadeler model tarafından yeterince tanınamadı. "
            "Arızalanan ekipmanı, yapılan işlemi veya gözlenen durumu "
            "daha açık yazın."
        )
        return [], bilgi

    # --- olasiliklar: motor turunden BAGIMSIZ tek cagri ---
    siniflar = _MOTOR.siniflar
    olasiliklar = np.asarray(_MOTOR.motor.olasiliklar(islenmis),
                             dtype=np.float64)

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

    # ------------------------------------------------------------------
    # IKINCI KATMAN (BERTURK / SEMANTIK)
    #
    # IKI AYRI TETIK VAR. Ikisi de gerekli, cunku birinci katman iki farkli
    # sekilde basarisiz olur:
    #
    #   1) GUVEN TETIGI - "bilmiyorum" dedigi durum.
    #      Nisbi guc esigin altindaysa devreye girer. Klasik kaskad.
    #
    #   2) BILINMEYEN KELIME TETIGI - "EMIN AMA YANLIS" oldugu durum.
    #      Asil problem budur. "kablo calinmis" cumlesinde fastText/SGD
    #      "calinmis" kelimesini HIC gormemistir; onu yok sayar, geriye
    #      "kablo" kalir ve KABLO ARIZA'yi %95 guvenle onerir. Guven yuksek
    #      oldugu icin birinci tetik ASLA calismaz - sistem emin sekilde
    #      yanlis cevap verir.
    #
    #      Bu yuzden cumledeki bilinmeyen kelime oranina da bakiyoruz.
    #      Ikinci katman ("calinti" ile "hirsizlik"i baglayan katman) tam
    #      olarak bu vakalar icin var.
    #
    # config.SEMANTIK_MOD = "her_zaman" ise iki tetik de atlanir ve ikinci
    # katman HER tahminde harmanlanir (yavas ama en kapsayici).
    # ------------------------------------------------------------------
    bilinmeyen_oran = 0.0
    if _MOTOR.bilinen_kelimeler:
        kelimeler = islenmis.split()
        if kelimeler:
            bilinmeyen = [k for k in kelimeler
                          if k not in _MOTOR.bilinen_kelimeler]
            bilinmeyen_oran = len(bilinmeyen) / len(kelimeler)
            bilgi["bilinmeyen_kelimeler"] = bilinmeyen
    bilgi["bilinmeyen_oran"] = bilinmeyen_oran
    # Arayuzde gostermek icin: tanidik kelime orani
    bilgi["bilinen_kelime_orani"] = 1.0 - bilinmeyen_oran

    # --- yetersiz girdi kontrolu ---
    # Sadece kelime SAYISINA bakiyoruz. Bilinmeyen kelimeye bakmak
    # "kablo calinti" gibi ikinci katmanin hedef vakalarini bloklardi.
    if getattr(config, "YETERSIZ_GIRDI_KONTROL", False):
        anlamli = islenmis.split()
        asgari = getattr(config, "MIN_ANLAMLI_KELIME", 2)
        if len(anlamli) < asgari:
            bilgi["yetersiz_girdi"] = True
            if not anlamli:
                bilgi["yetersiz_girdi_sebebi"] = (
                    "Yazdiginiz kelimelerin tamami dolgu kelimesi olarak "
                    "elendi; modele hicbir sinyal ulasmadi."
                )
            else:
                bilgi["yetersiz_girdi_sebebi"] = (
                    f"Temizlik sonrasi yalnizca {len(anlamli)} anlamli kelime "
                    f"kaldi. Arizalanan ekipmani ve yapilan islemi yazarsaniz "
                    f"oneriler belirgin sekilde iyilesir."
                )
            return [], bilgi
    if (_MOTOR.semantik is not None
            and getattr(_MOTOR.semantik, "hazir", False)
            and config.SEMANTIK_KATMAN_AKTIF):
        # Nisbi guc: olasiligi rastgele seviyesine bolerek olcuyoruz
        sinif_sayisi_gecici = max(1, bilgi["aday_havuzu"])
        en_yuksek_nisbi = float(olasiliklar.max()) * sinif_sayisi_gecici

        mod = str(getattr(config, "SEMANTIK_MOD", "kaskad")).strip().lower()
        guven_tetigi = en_yuksek_nisbi < _semantik_esik(_MOTOR.tur)
        kelime_tetigi = (
            bilinmeyen_oran >= getattr(
                config, "SEMANTIK_TETIK_BILINMEYEN_ORANI", 1.01)
        )

        if mod == "her_zaman":
            tetik = "her_zaman"
        elif guven_tetigi:
            tetik = "dusuk_guven"
        elif kelime_tetigi:
            tetik = "bilinmeyen_kelime"
        else:
            tetik = None

        if tetik:
            # Jargon zenginlestirmesi SADECE burada. Birinci katman ham
            # islenmis metni gormeye devam eder.
            sem_girdi = aciklama
            if getattr(config, "JARGON_AKTIF", False):
                sem_girdi = jargon_sozlugu.jargon_zenginlestir(aciklama)
                bilgi["bulunan_jargonlar"] = \
                    jargon_sozlugu.bulunan_jargonlar(aciklama)
            sem_etiketler, sem_skorlar = _MOTOR.semantik.skorla(sem_girdi)
            
            if sem_skorlar is not None:
                # Bilinmeyen kelime yuzunden tetiklendiyse birinci katmanin
                # dedigi zaten supheli - semantik katmana daha fazla pay ver.
                agirlik = config.SEMANTIK_AGIRLIK
                if tetik == "bilinmeyen_kelime":
                    agirlik = getattr(config, "SEMANTIK_AGIRLIK_BILINMEYEN",
                                      agirlik)
                olasiliklar = semantik.skorlari_birlestir(
                    siniflar, olasiliklar,
                    sem_etiketler, sem_skorlar,
                    agirlik,
                )
                # Harmanlama maskeyi deler: siparis tipi filtresiyle
                # sifirlanan ciftlere semantik katman puan yazabilir.
                # Maskeyi tekrar uygulayip normalize ediyoruz.
                if izinli:
                    maske = np.array([s in izinli for s in siniflar])
                    olasiliklar = np.where(maske, olasiliklar, 0.0)
                    toplam = olasiliklar.sum()
                    if toplam > 0:
                        olasiliklar = olasiliklar / toplam
                
                bilgi["katman"] = f"{_MOTOR.tur.upper()} + BERTURK"
                bilgi["semantik_tetiklendi"] = True
                bilgi["semantik_tetik"] = tetik
                bilgi["semantik_agirlik"] = agirlik
                bilgi["tetik_nisbi_guc"] = en_yuksek_nisbi
    # ------------------------------------------------------------------
    # OLUMSUZ HAVA SARTLARI KANIT KAPISI
    #
    # Semantik katmandan SONRA, feedback'ten ÖNCE uygulanır.
    # Böylece model/semantik katmanın veri korelasyonu frenlenir;
    # insan feedback'i daha sonra yine doğru etiketi destekleyebilir.
    # ------------------------------------------------------------------
    olasiliklar, kanit_bilgisi = neden_kanit_kapisi_uygula(
        aciklama,
        siniflar,
        olasiliklar,
    )

    bilgi["hava_sinyali_var"] = bool(
        kanit_bilgisi.get("hava_sinyali_var", False)
    )

    bilgi["hava_kanit_cezasi_uygulandi"] = (
        not bilgi["hava_sinyali_var"]
    )

    bilgi["hava_kanitsiz_carpan"] = (
        1.0
        if bilgi["hava_sinyali_var"]
        else OLUMSUZ_HAVA_KANITSIZ_CARPAN
    )

    # ------------------------------------------------------------------
    # FEEDBACK HAFIZASI
    #
    # Gecmiste insanin onayladigi kod, benzer bir aciklama tekrar
    # geldiginde yukari tasinir. Model yeniden egitilmez.
    #
    # Feedback turleri esit degildir:
    # MANUEL (secilen_sira=0) : kullanici dogru cevabi kendi yazdi, en guclu
    # TOP_K : oneriyi kabul etti, degerli ama pasif olabilir
    # TOP_K_KESIF : siralamanin karistirildigi vaka, en zayif
    # ------------------------------------------------------------------
    if getattr(config, "FEEDBACK_AKTIF", False):
        feedback = feedback_hafizasi.feedback_bul(aciklama)
        if feedback is not None:
            fb_etiket = str(feedback["etiket"])
            # Siparis tipi filtresini feedback de delmemeli.
            if izinli is None or fb_etiket in izinli:
                eslesen = np.where(siniflar == fb_etiket)[0]
                if len(eslesen) > 0:
                    idx = int(eslesen[0])
                    benzerlik = float(feedback["en_yuksek_benzerlik"])
                    agirlikli = float(feedback.get("agirlikli_destek", 1))
                    manuel = int(feedback.get("manuel_destek", 0))
                    # 1) metin benzerligi ne kadar yuksekse o kadar guven
                    if benzerlik >= 0.95:
                        temel = 0.12
                    elif benzerlik >= 0.85:
                        temel = 0.08
                    else:
                        temel = 0.04
                    # 2) manuel giris bonusu
                    if manuel >= 3:
                        kaynak = 0.12
                    elif manuel == 2:
                        kaynak = 0.08
                    elif manuel == 1:
                        kaynak = 0.05
                    else:
                        kaynak = 0.0
                    # 3) ayni karar kac kez tekrarlanmis
                    tekrar = min(0.08, max(0.0, agirlikli - 1.0) * 0.03)
                    fb_agirlik = min(
                        getattr(config, "FEEDBACK_MAX_AGIRLIK", 0.30),
                        temel + kaynak + tekrar,
                    )
                    olasiliklar = (1.0 - fb_agirlik) * olasiliklar
                    olasiliklar[idx] += fb_agirlik
                    toplam = olasiliklar.sum()
                    if toplam > 0:
                        olasiliklar = olasiliklar / toplam
                    bilgi["feedback_kullanildi"] = True
                    bilgi["feedback_benzerlik"] = benzerlik
                    bilgi["feedback_etiket"] = fb_etiket
                    bilgi["feedback_agirligi"] = fb_agirlik
                    bilgi["katman"] = bilgi["katman"] + " + FEEDBACK"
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

    MOTOR SUTUNU
        Hangi motorun onerdigi de yaziliyor. Motor degistiginde eski ve yeni
        kayitlar birbirine karismasin, kabul oranlari yan yana
        karsilastirilabilsin diye - sahadaki kabul orani test setinden daha
        durust bir olcudur.
    """
    if not config.SECIMLERI_KAYDET:
        return
    # Arayuzdeki text_area cok satirli: kullanici Enter'a basarsa aciklama
    # icinde \n kalir ve CSV satiri boluner - dosya bozulur, hem arayuz hem
    # feedback katmani okuyamaz hale gelir. Tum bosluklari tek bosluga indir.
    aciklama = " ".join(str(aciklama).split())
    yol = config.SECIM_GUNLUGU
    yol.parent.mkdir(parents=True, exist_ok=True)
    yeni_dosya = not yol.exists()

    # "motor" sutunu bu surumde eklendi. Onceki surumle yazilmis bir gunluk
    # dosyasi varsa ona ONUN duzeninde yazariz - yoksa sutunlar kayar ve
    # gecmis kayitlar okunamaz hale gelir.
    motor_sutunu_var = True
    if not yeni_dosya:
        try:
            with open(yol, "r", encoding="utf-8-sig") as f:
                motor_sutunu_var = "motor" in (f.readline() or "").split(",")
        except OSError:
            motor_sutunu_var = False

    ilk = adaylar[0] if adaylar else {}
    kuyruk = [
        aciklama, secilen_sira, secilen_neden, secilen_hasar,
        ilk.get("neden", ""), ilk.get("hasar", ""),
        f"{ilk.get('guven', 0):.4f}", int(bool(kesif_modu)),
    ]

    with open(yol, "a", newline="", encoding="utf-8-sig") as f:
        yazici = csv.writer(f)
        if yeni_dosya:
            yazici.writerow([
                "zaman", "motor", "aciklama", "secilen_sira", "secilen_neden",
                "secilen_hasar", "model_1_neden", "model_1_hasar",
                "model_1_guven", "kesif_modu",
            ])
        zaman = datetime.datetime.now().isoformat(timespec="seconds")
        if motor_sutunu_var:
            yazici.writerow([zaman, _MOTOR.tur or ""] + kuyruk)
        else:
            yazici.writerow([zaman] + kuyruk)