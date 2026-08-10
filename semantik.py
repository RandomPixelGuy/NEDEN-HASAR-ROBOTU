# -*- coding: utf-8 -*-
"""
semantik.py — IKINCI KATMAN (KASKAD)
====================================

MIMARI
    SGD (birinci katman)  -> hizli, tum trafigi karsilar
          |
          +-- guven yeterli  -> karar burada biter, ikinci katman calismaz
          |
          +-- guven dusuk    -> SEMANTIK KATMAN devreye girer
                                 (vakalarin kucuk bir yuzdesi)

NEDEN FINE-TUNING DEGIL
    BERTurk'u kendi verinizle ince ayar yaparsaniz, o da AYNI veriden
    ogrenir. HIRSIZLIK icin sifir ornek varsa, fine-tune edilmis model de
    sifir ornekten ogrenemez - sadece daha pahali sekilde ayni bosluga
    duser.

    Ise yarayan sey modelin DONDURULMUS hali: degeri sizin verinizden
    degil, onceden gordugu milyonlarca Turkce cumleden geliyor. Orada
    "calmak" ile "hirsizlik" surekli birlikte geciyor, dolayisiyla
    temsilleri birbirine yakin. Fine-tune ederseniz bu bilgiyi bozarsiniz.

NASIL CALISIR (sifir-atis / zero-shot)
    Katalogdaki kod ADLARI zaten anlamli Turkce: "HIRSIZLIK",
    "OLUMSUZ HAVA SARTLARI", "AGAC VE DIS ETKENLER". Bunlarin gommeleri
    bir kez hesaplanip saklanir (897 cift - saniyeler surer).

    Tahmin aninda kullanicinin cumlesi gomulur ve kod adlariyla kosinus
    benzerligi hesaplanir. Hic egitim ornegi olmadan calisir.

DURUST SINIRLAR
    Bu katman ANLAMI SEFFAF kod adlarinda iyi calisir:
        HIRSIZLIK, DOGAL AFET, OLUMSUZ HAVA SARTLARI, AGAC VE DIS ETKENLER
    Jargon kodlarda zayif kalir:
        REKORTMAN (YBH) ARIZA, SDK/DAGITIM PANO ICI ARIZA, TMS,DSYA,SYA
    Cunku "rekortman" kelimesi gunluk Turkce'de bu anlamda kullanilmiyor.
    Yani ikinci katman birinci katmanin yerine gecmez, BOSLUGUNU doldurur.

BAGIMLILIK
    sentence-transformers (torch dahil, ~2 GB).
        pip install sentence-transformers

    Kurulu degilse sistem CALISMAYA DEVAM EDER: semantik katman sessizce
    devre disi kalir, sadece birinci katman kullanilir. Pipeline bozulmaz.
"""

import numpy as np

import config
import ortak

# Varsayilan model. CPU'da calisir, GPU gerektirmez.
# Alternatifler (HuggingFace'te arayabilirsiniz):
#   emrecan/bert-base-turkish-cased-mean-nli-stsb-tr   (Turkce'ye ozel)
#   sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2  (kucuk, hizli)
VARSAYILAN_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"


class SemantikKatman:
    """
    Sifir-atis kod eslestirme katmani.

    gomucu parametresi test edilebilirlik icin disaridan verilebilir:
    metin listesi alip (n, boyut) boyutunda dizi donduren herhangi bir
    nesne olabilir. Boylece agir model indirmeden de test edilebilir.
    """

    def __init__(self, model_adi=None, gomucu=None):
        self.model_adi = model_adi or VARSAYILAN_MODEL
        self._gomucu = gomucu
        self.etiketler = []          # ["NEDEN || HASAR", ...]
        self.aciklamalar = {}        # kod adi -> es anlamli metin
        self.gomulen_metinler = []   # gercekte gomulen metinler (denetim)
        self.gommeler = None         # (cift_sayisi, boyut)
        self.hazir = False
        self.hata = None

    # ------------------------------------------------------------------
    def _modeli_yukle(self):
        if self._gomucu is not None:
            return self._gomucu
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError:
            self.hata = (
                "sentence-transformers kurulu degil. Kurmak icin:\n"
                "    pip install sentence-transformers\n"
                "Kurulmadan sistem calismaya devam eder, sadece semantik "
                "katman devre disi kalir."
            )
            return None
        try:
            model = SentenceTransformer(self.model_adi)
        except Exception as istisna:      # indirme/ag hatasi vb.
            self.hata = f"Model yuklenemedi ({self.model_adi}): {istisna}"
            return None

        class _Sarmalayici:
            def __init__(self, model):
                self.model = model

            def __call__(self, metinler):
                return self.model.encode(
                    metinler, convert_to_numpy=True,
                    normalize_embeddings=True, show_progress_bar=False,
                )

        self._gomucu = _Sarmalayici(model)
        return self._gomucu

    # ------------------------------------------------------------------
    def _okunabilir(self, etiket):
        """
        Kod adini dogal dile yaklastirir - gomme modeli daha iyi anlasin.

        Es anlamli sozlugu (ayarlar/kod_aciklamalari.json) varsa kod adi
        YERINE onun aciklamasi gomulur. Ikinci katmanin en kritik parcasi
        budur:

            "HIRSIZLIK || KABLO HASARI"
              sozluksuz -> "hirsizlik nedeniyle kablo hasari"
              sozlukle  -> "hirsizlik, calinma, calinti, calindi, kablo
                            calinmasi, iletken sokulup goturulmesi
                            nedeniyle kablo hasari"

        Ikinci metin "kablo calinmis" cumlesine cok daha yakin durur.
        Sahadaki kelime katalogdakinden farkliysa (calinti / hirsizlik)
        bagi kuran sey tam olarak budur.
        """
        if " || " in etiket:
            neden, hasar = etiket.split(" || ", 1)
        else:
            neden, hasar = etiket, ""

        def coz(kod):
            if not kod:
                return ""
            aciklama = (self.aciklamalar or {}).get(ortak.kod_normalize(kod))
            metin = aciklama if aciklama else kod
            return metin.replace("/", " veya ").replace("_", " ").lower()

        neden, hasar = coz(neden), coz(hasar)
        if hasar:
            return f"{neden} nedeniyle {hasar}"
        return neden

    # ------------------------------------------------------------------
    def kur(self, etiketler, aciklamalar=None):
        """
        Katalog etiketlerinin gommelerini bir kez hesaplar.

        aciklamalar : kod adi -> es anlamli metin sozlugu. Verilmezse
                      ayarlar/kod_aciklamalari.json okunur.
        """
        self.aciklamalar = (aciklamalar if aciklamalar is not None
                            else ortak.kod_aciklamalari_oku())

        gomucu = self._modeli_yukle()
        if gomucu is None:
            self.hazir = False
            return self

        self.etiketler = list(etiketler)
        metinler = [self._okunabilir(e) for e in self.etiketler]
        self.gomulen_metinler = metinler      # denetim/rapor icin saklanir
        gommeler = np.asarray(gomucu(metinler), dtype=np.float32)

        # Kosinus benzerligi icin birim uzunluga normalize
        normlar = np.linalg.norm(gommeler, axis=1, keepdims=True)
        normlar[normlar == 0] = 1.0
        self.gommeler = gommeler / normlar

        self.hazir = True
        self.hata = None
        return self

    # ------------------------------------------------------------------
    def skorla(self, metin):
        """
        Metin ile her katalog cifti arasindaki benzerligi dondurur.
        Doner: (etiketler, skorlar) - skorlar 0-1 arasi, toplami 1.
        """
        if not self.hazir or not metin or not str(metin).strip():
            return self.etiketler, None

        gomucu = self._modeli_yukle()
        if gomucu is None:
            return self.etiketler, None

        vektor = np.asarray(gomucu([str(metin)]), dtype=np.float32)[0]
        norm = np.linalg.norm(vektor)
        if norm == 0:
            return self.etiketler, None
        vektor = vektor / norm

        benzerlik = self.gommeler @ vektor           # kosinus benzerligi
        # Kosinus benzerlikleri dar bir bantta toplanir (tipik 0.2-0.7).
        # Toplama bolerek olasiliga cevirirsek 402 etiket icin neredeyse
        # DUZ bir dagilim cikar - kontrast sadece ~2x. fastText'in kontrasti
        # ~100x. Harmanlamada semantik katman matematiksel olarak
        # SIRALAMAYI DEGISTIREMEZ; calisir, tetiklenir ve hicbir sey yapmaz.
        # Cozum: sicaklikli softmax. Sicaklik dustukce dagilim sivrilir.
        sicaklik = float(getattr(config, "SEMANTIK_SICAKLIK", 0.05))
        if sicaklik <= 0:
            sicaklik = 0.05
        us = (benzerlik - benzerlik.max()) / sicaklik # tasma korumasi
        skorlar = np.exp(us)
        toplam = skorlar.sum()
        if not np.isfinite(toplam) or toplam <= 0:
            return self.etiketler, None
        return self.etiketler, skorlar / toplam

    # ------------------------------------------------------------------
    def __getstate__(self):
        """
        Diske kaydederken GOMME MODELINI dahil etmiyoruz.

        Sebep: torch modeli yuzlerce MB'dir, pickle'lanmasi hem yavas hem
        kirilgan (surum uyumsuzluklari). Kaydedilen sey sadece hesaplanmis
        gommeler ve model ADI; model gerektiginde adindan yeniden yuklenir.
        """
        durum = self.__dict__.copy()
        durum["_gomucu"] = None
        return durum

    def __setstate__(self, durum):
        self.__dict__.update(durum)
        self._gomucu = None      # ilk kullanimda tembel yuklenir

    # ------------------------------------------------------------------
    def ozet(self):
        return {
            "hazir": self.hazir,
            "model": self.model_adi,
            "cift_sayisi": len(self.etiketler),
            "es_anlamli_kod": len(self.aciklamalar or {}),
            "hata": self.hata,
        }


# ==========================================================================
# YUKLEME YARDIMCISI
# ==========================================================================
def katman_yukle():
    """
    Diske kaydedilmis semantik katmani yukler.
    Yoksa veya hata varsa None doner - cagiran taraf bunu tolere etmeli.
    """
    if not getattr(config, "SEMANTIK_KATMAN_AKTIF", False):
        return None
    try:
        return ortak.nesne_yukle(config.SEMANTIK_DOSYASI)
    except FileNotFoundError:
        return None


def skorlari_birlestir(sgd_etiketleri, sgd_olasiliklari,
                       semantik_etiketleri, semantik_skorlari, agirlik):
    """
    Iki katmanin skorlarini harmanlar.

    agirlik : semantik katmanin payi (0.0 = sadece SGD, 1.0 = sadece semantik)

    Semantik katman yalnizca SGD'nin bildigi etiketler uzerinde uygulanir;
    boylece katalog kisiti asla delinmez.
    """
    if semantik_skorlari is None:
        return sgd_olasiliklari

    semantik_haritasi = dict(zip(semantik_etiketleri, semantik_skorlari))
    semantik_dizi = np.array(
        [semantik_haritasi.get(etiket, 0.0) for etiket in sgd_etiketleri],
        dtype=np.float64,
    )

    toplam = semantik_dizi.sum()
    if toplam <= 0:
        return sgd_olasiliklari
    semantik_dizi = semantik_dizi / toplam

    birlesik = (1.0 - agirlik) * sgd_olasiliklari + agirlik * semantik_dizi
    toplam = birlesik.sum()
    return birlesik / toplam if toplam > 0 else sgd_olasiliklari