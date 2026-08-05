# -*- coding: utf-8 -*-
import numpy as np, pandas as pd
import config, ortak
from sklearn.model_selection import train_test_split

ortak.konsolu_hazirla()
df = ortak.tablo_oku(config.VERI_TEMIZ)

# ---------- 1) KOD METINDE GECIYOR MU ----------
def kod_metinde_mi(satir):
    metin = ortak.tr_kucult(str(satir["Aciklama"]))
    kelimeler = set()
    for kod in (satir["Neden"], satir["Hasar"]):
        kelimeler |= {k for k in ortak.tr_kucult(str(kod)).split() if len(k) > 4}
    if not kelimeler:
        return False
    return sum(1 for k in kelimeler if k in metin) >= 2   # en az 2 kod kelimesi

df["Kod_Metinde"] = df.apply(kod_metinde_mi, axis=1)

ham = pd.read_excel(config.ANA_VERI_DOSYASI,
                    usecols=["Siparis_No", "Aciklama_Kalite_Sinifi"])
if "Siparis_No" in df.columns:
    df = df.merge(ham.drop_duplicates("Siparis_No"), on="Siparis_No", how="left")
    print("Kalite sinifina gore 'kod metinde geciyor' orani:")
    print(df.groupby(df["Aciklama_Kalite_Sinifi"].astype(str))["Kod_Metinde"]
            .agg(["mean", "size"]).to_string())
    print("\n-> YUKSEK'te oran cok yuksekse teshis dogrulanmis olur.\n")

# ---------- 2) TEKRAR SIZINTISI ----------
X = df["Aciklama_Islenmis"].astype(str)
y = df["Neden_Hasar"].astype(str)
idx = np.arange(len(df))
tr_idx, te_idx = train_test_split(idx, test_size=config.TEST_ORANI,
                                  random_state=config.RASTGELE_TOHUM, stratify=y)

egitim_metinleri = set(X.iloc[tr_idx])
test_metinleri = X.iloc[te_idx]
tekrar = test_metinleri.isin(egitim_metinleri)
print(f"Test satiri                       : {len(te_idx):,}")
print(f"Metni EGITIMDE de gecen test satiri: {tekrar.sum():,} "
      f"(%{100*tekrar.mean():.1f})")

# ---------- 3) TEKRARSIZ GERCEK SKOR ----------
model = ortak.nesne_yukle(config.MODEL_DOSYASI)
vek = ortak.nesne_yukle(config.VEKTORLESTIRICI)
P = model.predict_proba(vek.transform(test_metinleri))
siniflar = model.classes_
gercek = y.iloc[te_idx].values
top5 = siniflar[np.argsort(-P, axis=1)[:, :5]]
top1_ok = siniflar[P.argmax(axis=1)] == gercek
top5_ok = np.array([gercek[i] in top5[i] for i in range(len(gercek))])

print(f"\n{'kume':<28}{'satir':>9}{'Top-1':>9}{'Top-5':>9}")
for ad, maske in [("TUMU", np.ones(len(gercek), bool)),
                  ("egitimde gorulmus metin", tekrar.values),
                  ("HIC GORULMEMIS metin", ~tekrar.values)]:
    if maske.sum():
        print(f"{ad:<28}{maske.sum():>9,}"
              f"{100*top1_ok[maske].mean():>8.1f}%{100*top5_ok[maske].mean():>8.1f}%")