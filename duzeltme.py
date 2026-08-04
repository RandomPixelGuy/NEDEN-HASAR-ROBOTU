# -*- coding: utf-8 -*-
"""
duzeltme.py — YAZIM DUZELTME (SPATIAL MODEL DESTEKLI)
=====================================================

ONCEKI SURUMUN HATASI
    "temas" -> "teias" gibi VERI BOZAN duzeltmeler yapiyordu. Sebep:
    "temas" sozluge girecek kadar sik gecmemis, bilinmeyen sayilmis,
    silme indeksi mesafe-1'de "teias"i bulmus, frekansi yuksek oldugu
    icin kabul etmis.

    Sorulmayan soru: BU HATA FIZIKSEL OLARAK MUMKUN MU?
    Turkce Q klavyede 'm' alt sirada, 'i' orta siranin sonunda;
    aralarindaki mesafe 3.74 tus. Hicbir parmak kaymasi bunu uretemez.

SPATIAL MODEL YAKLASIMI
    Google'in Gboard'da kullandigi yontemin cekirdek fikri: yazim hatasi
    rastgele degildir, KLAVYE GEOMETRISININ urunudur. Parmak hedefledigi
    tusun yanina duser. Dolayisiyla bir duzeltme ancak makul bir parmak
    kaymasiyla aciklanabiliyorsa kabul edilmelidir.

    Tus koordinatlari uzerinden Oklid mesafesi:
        m <-> n : 1.00   komsu    -> kabul
        d <-> s : 1.00   komsu    -> kabul
        m <-> i : 3.74   uzak     -> RED

    Gercek bir sinir agi yerine geometrik mesafe kullaniyoruz: egitim
    verisi gerektirmiyor ve tamamen aciklanabilir - her kabul/red karari
    sayisal olarak gerekcelendirilebiliyor.

UC KATMANLI SAVUNMA (hepsi ayni anda saglanmali)

  1. KORUMA FREKANSI
     Corpusta belirli sayidan fazla gecen her kelime GERCEK kabul edilir
     ve ASLA duzeltilmez. "temas" 40 kez geciyorsa nadir olabilir ama
     hatali degildir.

  2. FREKANS ORANI
     Hedef, kaynaktan en az N kat daha sik gecmeli. "temas" 40, "teias"
     60 ise oran 1.5 -> red. Gercek yazim hatalari dogru yazimdan
     onlarca kat daha seyrektir.

  3. SPATIAL MODEL
     Harf degisimi komsu tuslar arasinda olmali. Harf fazlaligi komsu
     tusa carpma veya cift basma olmali. Harf eksikligi yalnizca cift
     harf dusmesi olarak kabul edilir (en riskli durum).

Bu ucu birden gecmeyen hicbir duzeltme uygulanmaz.
TASARIM ILKESI: VERI BOZMAKTANSA DUZELTMEMEK.
"""

from collections import Counter, defaultdict

import ortak

# ==========================================================================
# KLAVYE GEOMETRISI (SPATIAL MODEL)
# ==========================================================================
_KLAVYE_TR = {
    0: ("qwertyuıopğü", 0.00),
    1: ("asdfghjklşi",  0.35),
    2: ("zxcvbnmöç",    0.75),
}

_KLAVYE_EN = {
    0: ("qwertyuiop", 0.00),
    1: ("asdfghjkl",  0.35),
    2: ("zxcvbnm",    0.75),
}


def _koordinat_haritasi(satirlar):
    koord = {}
    for satir, (harfler, kayma) in satirlar.items():
        for sutun, harf in enumerate(harfler):
            koord[harf] = (sutun + kayma, float(satir))
    return koord


_KOORD_TR = _koordinat_haritasi(_KLAVYE_TR)
_KOORD_EN = _koordinat_haritasi(_KLAVYE_EN)


def tus_mesafesi(harf_a, harf_b):
    """
    Iki harf arasindaki klavye mesafesi (tus birimi).
      1.0  -> yan yana
      ~1.1 -> caprazlama komsu
      3.7  -> alakasiz, parmak kaymasiyla aciklanamaz

    Hem Turkce hem Ingilizce duzen denenir, kucuk olan kazanir: kullanici
    hangi duzende yaziyorsa o gecerli olsun diye.
    """
    if harf_a == harf_b:
        return 0.0
    en_kucuk = 99.0
    for koord in (_KOORD_TR, _KOORD_EN):
        if harf_a in koord and harf_b in koord:
            (x1, y1), (x2, y2) = koord[harf_a], koord[harf_b]
            en_kucuk = min(en_kucuk, ((x1 - x2) ** 2 + (y1 - y2) ** 2) ** 0.5)
    return en_kucuk


def _tek_duzenleme_bul(kaynak, hedef):
    """
    Duzenleme mesafesi 1 olan iki kelimenin FARKINI bulur.
      ("degisim", eski_harf, yeni_harf)
      ("ekleme",  None,      fazla_harf)
      ("silme",   eksik_harf, None)
      ("yer",     harf_a,    harf_b)
      (None, None, None)   -> mesafe 1 degil
    """
    fark = len(kaynak) - len(hedef)

    if fark == 0:
        farklar = [(a, b) for a, b in zip(kaynak, hedef) if a != b]
        if len(farklar) == 1:
            return "degisim", farklar[0][0], farklar[0][1]
        if len(farklar) == 2:
            for i in range(len(kaynak) - 1):
                if (kaynak[i] == hedef[i + 1] and kaynak[i + 1] == hedef[i]
                        and kaynak[:i] == hedef[:i]
                        and kaynak[i + 2:] == hedef[i + 2:]):
                    return "yer", kaynak[i], kaynak[i + 1]
        return None, None, None

    if fark == 1:       # kaynakta bir harf FAZLA
        for i in range(len(kaynak)):
            if kaynak[:i] + kaynak[i + 1:] == hedef:
                return "ekleme", None, kaynak[i]
        return None, None, None

    if fark == -1:      # kaynakta bir harf EKSIK
        for i in range(len(hedef)):
            if hedef[:i] + hedef[i + 1:] == kaynak:
                return "silme", hedef[i], None
        return None, None, None

    return None, None, None


def spatial_makul_mu(kaynak, hedef, esik=1.6):
    """
    Bu yazim hatasi bir parmak kaymasiyla aciklanabilir mi?
    esik = 1.6 -> yan yana ve caprazlama komsu tuslar kabul.
    Doner: (makul_mu, gerekce)
    """
    tur, harf_a, harf_b = _tek_duzenleme_bul(kaynak, hedef)

    if tur is None:
        return False, "duzenleme mesafesi 1 degil"

    if tur == "degisim":
        mesafe = tus_mesafesi(harf_a, harf_b)
        if mesafe <= esik:
            return True, f"komsu tus {harf_a}->{harf_b} ({mesafe:.1f})"
        return False, f"tuslar uzak {harf_a}-{harf_b} ({mesafe:.1f})"

    if tur == "yer":
        # Hizli yazarken parmak sirasi kayar - her zaman makul
        return True, f"harf sirasi ({harf_a}{harf_b})"

    if tur == "ekleme":
        if harf_b * 2 in kaynak:
            return True, f"cift basma ({harf_b})"
        indeks = kaynak.find(harf_b)
        komsular = []
        if indeks > 0:
            komsular.append(kaynak[indeks - 1])
        if indeks + 1 < len(kaynak):
            komsular.append(kaynak[indeks + 1])
        for komsu in komsular:
            if tus_mesafesi(harf_b, komsu) <= esik:
                return True, f"komsu tusa carpma ({harf_b})"
        return False, f"fazla harf komsu degil ({harf_b})"

    if tur == "silme":
        # En riskli durum: sadece cift harf dusmesini kabul ediyoruz
        if harf_a * 2 in hedef:
            return True, f"cift harf dusmus ({harf_a})"
        return False, f"eksik harf ({harf_a})"

    return False, "bilinmeyen"


# ==========================================================================
# ASCII KATLAMA (diacritic kaybi - spatial degil, ayri problem)
# ==========================================================================
_KATLAMA = str.maketrans({
    "ç": "c", "ğ": "g", "ı": "i", "i": "i",
    "ö": "o", "ş": "s", "ü": "u", "â": "a", "î": "i", "û": "u",
})


def ascii_katla(kelime):
    return kelime.translate(_KATLAMA)


def _silme_varyantlari(kelime):
    varyantlar = {kelime}
    if len(kelime) > 2:
        for i in range(len(kelime)):
            varyantlar.add(kelime[:i] + kelime[i + 1:])
    return varyantlar


# ==========================================================================
# DUZELTICI
# ==========================================================================
class Duzeltici:
    """Spatial model korumali, corpus sozlugune dayali yazim duzeltici."""

    def __init__(self, min_kelime_uzunlugu=5, min_aday_frekansi=20,
                 koruma_frekansi=3, min_frekans_orani=10.0,
                 spatial_esik=1.6, spatial_zorunlu=True,
                 katlama_korumayi_asar=True):
        self.frekans = {}
        self.bilinen = set()
        self.korumali = set()
        self.silme_indeksi = {}
        self.katlama_indeksi = {}
        self.korunan = set()

        self.min_kelime_uzunlugu = min_kelime_uzunlugu
        self.min_aday_frekansi = min_aday_frekansi
        self.koruma_frekansi = koruma_frekansi
        self.min_frekans_orani = min_frekans_orani
        self.spatial_esik = spatial_esik
        self.spatial_zorunlu = spatial_zorunlu
        # Diacritic kaybi ("sıgorta" -> "sigorta") SISTEMATIK bir hatadir,
        # rastgele degil: klavyede Turkce karakter yoksa kullanici hep ayni
        # sekilde yazar, dolayisiyla yanlis yazim da sik tekrar eder ve
        # koruma esigini gecer. Bu yuzden katlama kademesi korumayi asabilir
        # - ama frekans orani sarti yine de gecerlidir.
        self.katlama_korumayi_asar = katlama_korumayi_asar
        self.hazir = False

    # ------------------------------------------------------------------
    def sozluk_kur(self, token_frekanslari, korunan=None):
        self.korunan = set(korunan or set())
        self.frekans = dict(token_frekanslari)
        self.bilinen = set(self.frekans)

        # KORUMA: bu esikten fazla gecen her kelime gercek kabul edilir
        self.korumali = {
            k for k, f in self.frekans.items() if f >= self.koruma_frekansi
        }

        # Silme indeksi SADECE hedef olabilecek kelimelerden kurulur.
        # Nadir bir kelime asla duzeltme hedefi olamaz.
        indeks = defaultdict(list)
        for kelime, frekans in self.frekans.items():
            if frekans < self.min_aday_frekansi:
                continue
            if len(kelime) < self.min_kelime_uzunlugu:
                continue
            for varyant in _silme_varyantlari(kelime):
                indeks[varyant].append(kelime)
        self.silme_indeksi = dict(indeks)

        katlama = {}
        for kelime, frekans in self.frekans.items():
            if frekans < self.min_aday_frekansi:
                continue
            anahtar = ascii_katla(kelime)
            mevcut = katlama.get(anahtar)
            if mevcut is None or frekans > self.frekans[mevcut]:
                katlama[anahtar] = kelime
        self.katlama_indeksi = katlama

        self.hazir = True
        return self

    # ------------------------------------------------------------------
    def _aday_gecerli_mi(self, kaynak, aday):
        kaynak_frekans = max(1, self.frekans.get(kaynak, 1))
        aday_frekans = self.frekans.get(aday, 0)

        if aday_frekans < self.min_aday_frekansi:
            return False, "aday cok seyrek"
        if aday_frekans < kaynak_frekans * self.min_frekans_orani:
            return False, f"frekans orani dusuk ({aday_frekans}/{kaynak_frekans})"
        if self.spatial_zorunlu:
            return spatial_makul_mu(kaynak, aday, self.spatial_esik)
        return True, "spatial kapali"

    # ------------------------------------------------------------------
    def duzelt_kelime(self, kelime, ayrinti=False):
        redler = []

        def sonuc(yeni, sebep):
            return (yeni, sebep, redler) if ayrinti else (yeni, sebep)

        if not self.hazir:
            return sonuc(kelime, None)

        # --- her durumda gecerli korumalar ---
        if kelime in self.korunan:
            return sonuc(kelime, None)          # kullanici korumali listesi
        if len(kelime) < self.min_kelime_uzunlugu:
            return sonuc(kelime, None)          # kisa kelime, cok riskli
        if any(k.isdigit() for k in kelime):
            return sonuc(kelime, None)          # "tee412", "5105tm"

        kaynak_frekans = max(1, self.frekans.get(kelime, 1))

        # --- kademe 1: ASCII katlama (diacritic kaybi) ---
        # Korumayi asabilir: diacritic kaybi sistematik oldugu icin yanlis
        # yazim da sik tekrar eder ve koruma esigini gecerdi.
        if self.katlama_korumayi_asar or kelime not in self.korumali:
            aday = self.katlama_indeksi.get(ascii_katla(kelime))
            if aday and aday != kelime:
                if self.frekans.get(aday, 0) >= kaynak_frekans * self.min_frekans_orani:
                    return sonuc(aday, "turkce karakter")
                redler.append((aday, "frekans orani dusuk"))

        # --- koruma frekansi (yalnizca spatial kademesi icin) ---
        if kelime in self.korumali:
            return sonuc(kelime, None)

        # --- kademe 2: silme indeksi + spatial model ---
        adaylar = set()
        for varyant in _silme_varyantlari(kelime):
            for bulunan in self.silme_indeksi.get(varyant, ()):
                if abs(len(bulunan) - len(kelime)) <= 1 and bulunan != kelime:
                    adaylar.add(bulunan)

        gecerli = []
        for aday in adaylar:
            uygun, gerekce = self._aday_gecerli_mi(kelime, aday)
            if uygun:
                gecerli.append((self.frekans[aday], aday, gerekce))
            else:
                redler.append((aday, gerekce))

        if gecerli:
            gecerli.sort(reverse=True)
            _, en_iyi, gerekce = gecerli[0]
            return sonuc(en_iyi, gerekce)

        return sonuc(kelime, None)

    # ------------------------------------------------------------------
    def duzelt_metin(self, metin):
        if not self.hazir or not metin:
            return metin, []
        yeni_kelimeler, degisiklikler = [], []
        for kelime in str(metin).split():
            yeni, sebep = self.duzelt_kelime(kelime)
            yeni_kelimeler.append(yeni)
            if sebep:
                degisiklikler.append({"eski": kelime, "yeni": yeni, "sebep": sebep})
        return " ".join(yeni_kelimeler), degisiklikler

    # ------------------------------------------------------------------
    def acikla(self, kelime):
        """Tek kelime icin karari GEREKCESIYLE dondurur (seffaflik/hata ayiklama)."""
        yeni, sebep, redler = self.duzelt_kelime(kelime, ayrinti=True)
        return {
            "kelime": kelime,
            "sonuc": yeni,
            "degisti": sebep is not None,
            "sebep": sebep,
            "corpus_frekansi": self.frekans.get(kelime, 0),
            "korumali_mi": kelime in self.korumali,
            "reddedilen_adaylar": redler,
        }

    def ozet(self):
        return {
            "sozluk_boyutu": len(self.bilinen),
            "korumali_kelime": len(self.korumali),
            "hedef_olabilecek": len(self.katlama_indeksi),
            "silme_indeksi_boyutu": len(self.silme_indeksi),
            "spatial_zorunlu": self.spatial_zorunlu,
        }


# ==========================================================================
# YARDIMCILAR
# ==========================================================================
def token_frekanslari_hesapla(metinler):
    sayac = Counter()
    for metin in metinler:
        sayac.update(str(metin).split())
    return dict(sayac)


def duzeltici_yukle(yol):
    try:
        return ortak.nesne_yukle(yol)
    except FileNotFoundError:
        return None
