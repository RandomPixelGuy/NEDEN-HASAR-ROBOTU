# -*- coding: utf-8 -*-
import re
import unicodedata
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np
import config

VARSAYILAN_MODEL = getattr(
    config,
    "SEMANTIK_MODEL",
    "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
)

NEDEN_ANLAM_IPUCLARI: Dict[str, List[str]] = {
    "AĞAÇ VE DIŞ ETKENLER": [
        "ağaç", "dal", "budak", "bitki", "ağaç teması",
        "dal teması", "yabancı cisim", "dış etken",
    ],
    "AGAC VE DIS ETKENLER": [
        "ağaç", "dal", "budak", "bitki", "ağaç teması",
        "dal teması", "yabancı cisim", "dış etken",
    ],
    "HIRSIZLIK": [
        "çalındı", "çalınmış", "hırsızlık", "sökülmüş",
        "yerinde yok", "kayıp",
    ],
    "3.ŞAHIS KAYNAKLI HASAR": [
        "araç çarpması", "araç vurmuş", "kazı", "iş makinesi",
        "üçüncü şahıs", "3 şahıs", "dış müdahale",
    ],
    "OLUMSUZ HAVA SARTLARI": [
        "fırtına", "rüzgar", "yağmur", "kar", "buz",
        "yıldırım", "hava şartları",
    ],
    "YANGIN": ["yangın", "yanmış", "alev", "is", "duman"],
    "KURULUM HATASI": [
        "yanlış montaj", "hatalı montaj", "kurulum hatası", "montaj hatası",
    ],
    "TESIS VEYA ISCILIK HATASI": [
        "işçilik hatası", "tesis hatası", "yanlış bağlantı", "gevşek bağlantı",
    ],
    "ASIRI YUK": ["aşırı yük", "yüksek akım", "fazla yük", "yüklenme"],
    "BAKIM IHTIYACI": [
        "bakım gerekli", "bakım ihtiyacı", "temizlik gerekli", "gevşek", "oksitli",
    ],
}

HASAR_ANLAM_IPUCLARI: Dict[str, List[str]] = {
    "KONTAKTOR ARIZA": [
        "kontaktör", "kontaktör arızası", "kontaktör çalışmıyor",
        "kontaktör bozuk", "kontaktör yanmış",
    ],
    "KONTAKTÖR ARIZA": [
        "kontaktör", "kontaktör arızası", "kontaktör çalışmıyor",
        "kontaktör bozuk", "kontaktör yanmış",
    ],
    "KABLO HASARI": [
        "kablo hasarı", "kablo zarar görmüş", "kablo ezilmiş",
        "kablo kesilmiş", "kablo kopmuş",
    ],
    "KABLO ARIZASI": [
        "kablo arızası", "kablo bozuk", "kablo hasarı", "kablo koptu",
    ],
    "DIREK ARIZA": [
        "direk arızası", "direk kırılmış", "direk devrilmiş", "direk eğilmiş",
    ],
    "DIREK HASAR": [
        "direk hasarı", "direk kırılmış", "direk devrilmiş", "direk eğilmiş",
    ],
    "SIGORTA ARIZA": [
        "sigorta atmış", "sigorta patlamış", "sigorta arızası", "sigorta yanmış",
    ],
    "KESICI ARIZA": [
        "kesici arızası", "kesici açmıyor", "kesici kapatmıyor", "kesici çalışmıyor",
    ],
    "SALTER ARIZA": ["şalter arızası", "şalter atmış", "şalter çalışmıyor"],
    "ILETKEN KOPMA/SIYRILMA/SEHIM": [
        "iletken koptu", "iletken kopması", "iletken sıyrıldı",
        "iletken sehim", "hat koptu",
    ],
    "MANEVRA": ["manevra", "enerji aktarımı", "besleme değişikliği", "şebeke manevrası"],
}


def _tr_normalize(metin: str) -> str:
    metin = "" if metin is None else str(metin)
    metin = unicodedata.normalize("NFKD", metin.casefold())
    metin = "".join(c for c in metin if not unicodedata.combining(c))
    metin = re.sub(r"[^a-z0-9]+", " ", metin)
    return re.sub(r"\s+", " ", metin).strip()


def _kod_anahtari(metin: str) -> str:
    return _tr_normalize(metin).upper()


def _kosinus(vektorler: np.ndarray, sorgu: np.ndarray) -> np.ndarray:
    if vektorler.size == 0:
        return np.array([], dtype=np.float32)
    v_norm = np.linalg.norm(vektorler, axis=1, keepdims=True)
    v_norm[v_norm == 0] = 1.0
    s_norm = np.linalg.norm(sorgu)
    if s_norm == 0:
        return np.zeros(len(vektorler), dtype=np.float32)
    return (vektorler / v_norm) @ (sorgu / s_norm)


def _ipucu_bonusu(aciklama: str, kod: str, sozluk):
    aciklama_n = _tr_normalize(aciklama)
    kod_n = _kod_anahtari(kod)
    ipuclari = [str(kod)]
    for anahtar, degerler in sozluk.items():
        if _kod_anahtari(anahtar) == kod_n:
            ipuclari.extend(degerler)

    eslesenler = []
    for ipucu in ipuclari:
        ipucu_n = _tr_normalize(ipucu)
        if ipucu_n and ipucu_n in aciklama_n:
            eslesenler.append(ipucu)

    if not eslesenler:
        return 0.0, []

    return min(1.0, 0.70 + 0.10 * (len(eslesenler) - 1)), eslesenler


class SemantikV2:
    def __init__(self, model_adi: Optional[str] = None):
        self.model_adi = model_adi or VARSAYILAN_MODEL
        self._model = None
        self.hazir = False
        self.nedenler = []
        self.hasarlar = []
        self.neden_gommeleri = None
        self.hasar_gommeleri = None

    def _modeli_yukle(self):
        if self._model is None:
            from sentence_transformers import SentenceTransformer
            self._model = SentenceTransformer(self.model_adi)
        return self._model

    @staticmethod
    def neden_metni(neden: str) -> str:
        ipuclari = []
        for anahtar, degerler in NEDEN_ANLAM_IPUCLARI.items():
            if _kod_anahtari(anahtar) == _kod_anahtari(neden):
                ipuclari.extend(degerler)
        if ipuclari:
            return (
                f"Neden kodu: {neden}. "
                f"Bu neden şu olaylarla ilişkilidir: {', '.join(ipuclari)}."
            )
        return f"Neden kodu: {neden}."

    @staticmethod
    def hasar_metni(hasar: str) -> str:
        ipuclari = []
        for anahtar, degerler in HASAR_ANLAM_IPUCLARI.items():
            if _kod_anahtari(anahtar) == _kod_anahtari(hasar):
                ipuclari.extend(degerler)
        if ipuclari:
            return (
                f"Hasar kodu: {hasar}. "
                f"Bu hasar şu ifadelerle ilişkilidir: {', '.join(ipuclari)}."
            )
        return f"Hasar kodu: {hasar}."

    @staticmethod
    def sorgu_metni(aciklama, kod_aciklamasi=None, katalog_turu=None):
        bolumler = []
        if kod_aciklamasi:
            bolumler.append(f"Kod açıklaması: {kod_aciklamasi}.")
        if katalog_turu:
            bolumler.append(f"Katalog türü: {katalog_turu}.")
        bolumler.append(f"Saha açıklaması: {aciklama}.")
        return " ".join(bolumler)

    def kur(self, ciftler: Iterable[Tuple[str, str]]):
        ciftler = list(ciftler)
        self.nedenler = sorted({str(n) for n, _ in ciftler})
        self.hasarlar = sorted({str(h) for _, h in ciftler})
        model = self._modeli_yukle()

        self.neden_gommeleri = model.encode(
            [self.neden_metni(n) for n in self.nedenler],
            convert_to_numpy=True,
            normalize_embeddings=True,
            show_progress_bar=True,
        ).astype(np.float32)

        self.hasar_gommeleri = model.encode(
            [self.hasar_metni(h) for h in self.hasarlar],
            convert_to_numpy=True,
            normalize_embeddings=True,
            show_progress_bar=True,
        ).astype(np.float32)

        self.hazir = True
        return self

    def adaylari_sirala(
        self,
        aciklama: str,
        aday_ciftler: Sequence[Tuple[str, str]],
        kod_aciklamasi=None,
        katalog_turu=None,
        neden_agirligi=0.50,
        hasar_agirligi=0.50,
        kelime_bonus_agirligi=0.35,
        kac_aday=10,
    ):
        if not self.hazir:
            raise RuntimeError("SemantikV2 henüz hazırlanmadı.")
        if not aciklama or not str(aciklama).strip():
            return []

        aday_ciftler = list(aday_ciftler)
        if not aday_ciftler:
            return []

        model = self._modeli_yukle()
        sorgu = self.sorgu_metni(aciklama, kod_aciklamasi, katalog_turu)
        sorgu_vektoru = model.encode(
            [sorgu],
            convert_to_numpy=True,
            normalize_embeddings=True,
            show_progress_bar=False,
        )[0].astype(np.float32)

        neden_skorlari = _kosinus(self.neden_gommeleri, sorgu_vektoru)
        hasar_skorlari = _kosinus(self.hasar_gommeleri, sorgu_vektoru)
        neden_indeks = {n: i for i, n in enumerate(self.nedenler)}
        hasar_indeks = {h: i for i, h in enumerate(self.hasarlar)}

        sonuclar = []
        for neden, hasar in aday_ciftler:
            neden, hasar = str(neden), str(hasar)
            n_skor = float(neden_skorlari[neden_indeks[neden]])
            h_skor = float(hasar_skorlari[hasar_indeks[hasar]])

            n_bonus, n_eslesen = _ipucu_bonusu(
                aciklama, neden, NEDEN_ANLAM_IPUCLARI
            )
            h_bonus, h_eslesen = _ipucu_bonusu(
                aciklama, hasar, HASAR_ANLAM_IPUCLARI
            )

            semantik_skor = (
                neden_agirligi * max(0.0, n_skor)
                + hasar_agirligi * max(0.0, h_skor)
            )
            bonus = kelime_bonus_agirligi * (
                0.5 * n_bonus + 0.5 * h_bonus
            )

            sonuclar.append({
                "neden": neden,
                "hasar": hasar,
                "toplam_skor": float(semantik_skor + bonus),
                "neden_semantik": n_skor,
                "hasar_semantik": h_skor,
                "neden_bonus": n_bonus,
                "hasar_bonus": h_bonus,
                "neden_eslesen_ipuclari": n_eslesen,
                "hasar_eslesen_ipuclari": h_eslesen,
            })

        sonuclar.sort(key=lambda x: x["toplam_skor"], reverse=True)
        for sira, sonuc in enumerate(sonuclar[:kac_aday], start=1):
            sonuc["sira"] = sira
        return sonuclar[:kac_aday]

    def __getstate__(self):
        durum = self.__dict__.copy()
        durum["_model"] = None
        return durum

    def __setstate__(self, durum):
        self.__dict__.update(durum)
        self._model = None