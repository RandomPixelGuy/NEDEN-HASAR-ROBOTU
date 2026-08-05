# -*- coding: utf-8 -*-
import numpy as np, pandas as pd
import config, ortak
from sklearn.model_selection import train_test_split

ortak.konsolu_hazirla()

# Kalite sutununu ham veriden geri getir
ham = pd.read_excel(config.ANA_VERI_DOSYASI,
                    usecols=["Siparis_No", "Aciklama_Kalite_Sinifi"])
df = ortak.tablo_oku(config.VERI_TEMIZ)
if "Siparis_No" in df.columns:
    df = df.merge(ham.drop_duplicates("Siparis_No"), on="Siparis_No", how="left")
else:
    raise SystemExit("Siparis_No yok - config.SUTUN_SIPARIS_NO ayarini kontrol edin")

model = ortak.nesne_yukle(config.MODEL_DOSYASI)
vek = ortak.nesne_yukle(config.VEKTORLESTIRICI)

X = df["Aciklama_Islenmis"].astype(str)
y = df["Neden_Hasar"].astype(str)
idx = np.arange(len(df))
_, test_idx = train_test_split(idx, test_size=config.TEST_ORANI,
                               random_state=config.RASTGELE_TOHUM, stratify=y)

test = df.iloc[test_idx]
P = model.predict_proba(vek.transform(test["Aciklama_Islenmis"].astype(str)))
siniflar = model.classes_
top5 = siniflar[np.argsort(-P, axis=1)[:, :5]]
gercek = test["Neden_Hasar"].values

top1_ok = siniflar[P.argmax(axis=1)] == gercek
top5_ok = np.array([gercek[i] in top5[i] for i in range(len(gercek))])

print(f"{'kalite':<12}{'satir':>9}{'Top-1':>9}{'Top-5':>9}")
for kalite, grup in test.groupby(test["Aciklama_Kalite_Sinifi"].astype(str)):
    m = test["Aciklama_Kalite_Sinifi"].astype(str).values == kalite
    print(f"{kalite:<12}{m.sum():>9,}{100*top1_ok[m].mean():>8.1f}%{100*top5_ok[m].mean():>8.1f}%")
print(f"{'TUMU':<12}{len(test):>9,}{100*top1_ok.mean():>8.1f}%{100*top5_ok.mean():>8.1f}%")