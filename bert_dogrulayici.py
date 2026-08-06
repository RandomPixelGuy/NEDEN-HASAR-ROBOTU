# -*- coding: utf-8 -*-

from pathlib import Path

import torch
from transformers import (
    AutoModelForSequenceClassification,
    AutoTokenizer,
)

import config


MODEL_KLASORU = (
    config.CIKTI_KLASORU
    / "berturk_eslesme_modeli"
)

_model = None
_tokenizer = None
_cihaz = None
_yukleme_hatasi = None


def cihaz_sec():
    if torch.backends.mps.is_available():
        return torch.device("mps")

    if torch.cuda.is_available():
        return torch.device("cuda")

    return torch.device("cpu")


def modeli_yukle():
    """
    Modeli yalnızca ilk kullanımda yükler.
    Yüklenemezse mevcut tahmin sistemi çalışmaya devam eder.
    """
    global _model, _tokenizer, _cihaz, _yukleme_hatasi

    if _model is not None and _tokenizer is not None:
        return True

    if _yukleme_hatasi is not None:
        return False

    if not MODEL_KLASORU.exists():
        _yukleme_hatasi = (
            f"Model klasörü bulunamadı: {MODEL_KLASORU}"
        )
        return False

    try:
        _cihaz = cihaz_sec()

        _tokenizer = AutoTokenizer.from_pretrained(
            MODEL_KLASORU
        )

        _model = (
            AutoModelForSequenceClassification
            .from_pretrained(MODEL_KLASORU)
        )

        _model.to(_cihaz)
        _model.eval()

        return True

    except Exception as hata:
        _yukleme_hatasi = str(hata)
        _model = None
        _tokenizer = None
        return False


def aday_metni_olustur(neden, hasar):
    return (
        f"Aday neden: {neden}. "
        f"Aday hasar: {hasar}."
    )


@torch.no_grad()
def uyum_puani_hesapla(
    aciklama,
    neden,
    hasar,
):
    """
    0 ile 1 arasında uyum olasılığı döndürür.
    Model yüklenemezse None döner.
    """
    if not modeli_yukle():
        return None

    aday_metni = aday_metni_olustur(
        neden,
        hasar,
    )

    kodlama = _tokenizer(
        str(aciklama),
        aday_metni,
        max_length=192,
        padding=True,
        truncation=True,
        return_tensors="pt",
    )

    kodlama = {
        anahtar: deger.to(_cihaz)
        for anahtar, deger in kodlama.items()
    }

    cikti = _model(**kodlama)

    olasiliklar = torch.softmax(
        cikti.logits,
        dim=1,
    )

    # 0 = reddedilen, 1 = uyumlu
    return float(
        olasiliklar[0, 1]
        .detach()
        .cpu()
        .item()
    )


def adaylari_yeniden_sirala(
    aciklama,
    adaylar,
):
    """
    motor.py tarafından üretilen aday listesini BERT uyum
    skoruna göre yeniden sıralar.

    Her aday sözlüğünde şunlar beklenir:
        neden
        hasar

    Model kullanılamıyorsa adayları değiştirmeden döndürür.
    """
    if not adaylar:
        return adaylar

    if not modeli_yukle():
        return adaylar

    yeni_adaylar = []

    for aday in adaylar:
        kopya = dict(aday)

        puan = uyum_puani_hesapla(
            aciklama=aciklama,
            neden=aday["neden"],
            hasar=aday["hasar"],
        )

        kopya["bert_uyum_puani"] = puan
        yeni_adaylar.append(kopya)

    yeni_adaylar.sort(
        key=lambda aday: (
            aday.get("bert_uyum_puani")
            if aday.get("bert_uyum_puani") is not None
            else -1
        ),
        reverse=True,
    )

    for sira, aday in enumerate(
        yeni_adaylar,
        start=1,
    ):
        aday["sira"] = sira

    return yeni_adaylar


def durum_bilgisi():
    return {
        "hazir": modeli_yukle(),
        "model_klasoru": str(MODEL_KLASORU),
        "cihaz": str(_cihaz) if _cihaz else None,
        "hata": _yukleme_hatasi,
    }