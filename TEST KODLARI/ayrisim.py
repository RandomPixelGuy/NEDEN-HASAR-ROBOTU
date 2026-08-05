# -*- coding: utf-8 -*-
import numpy as np
import config, ortak
from sklearn.model_selection import train_test_split

ortak.konsolu_hazirla()
df = ortak.tablo_oku(config.VERI_TEMIZ)
model = ortak.nesne_yukle(config.MODEL_DOSYASI)
vek = ortak.nesne_yukle(config.VEKTORLESTIRICI)

X = df["Aciklama_Islenmis"].astype(str)
y = df["Neden_Hasar"].astype(str)
_, X_test, _, y_test = train_test_split(
    X, y, test_size=config.TEST_ORANI,
    random_state=config.RASTGELE_TOHUM, stratify=y)

tahmin = model.predict(vek.transform(X_test))

gercek_neden = [t.split(" || ")[0] for t in y_test]
gercek_hasar = [t.split(" || ")[1] for t in y_test]
tahmin_neden = [t.split(" || ")[0] for t in tahmin]
tahmin_hasar = [t.split(" || ")[1] for t in tahmin]

n = len(y_test)
print(f"Cift birlikte dogru : %{100*np.mean(tahmin == y_test.values):.1f}")
print(f"Sadece HASAR dogru  : %{100*np.mean(np.array(tahmin_hasar)==np.array(gercek_hasar)):.1f}")
print(f"Sadece NEDEN dogru  : %{100*np.mean(np.array(tahmin_neden)==np.array(gercek_neden)):.1f}")

print("\nHasar dogru ama Neden yanlis olan oran:")
h_ok = np.array(tahmin_hasar)==np.array(gercek_hasar)
n_ok = np.array(tahmin_neden)==np.array(gercek_neden)
print(f"  %{100*np.mean(h_ok & ~n_ok):.1f}  <- kaybin buyuk kismi buradaysa teshis dogru")
print(f"  Neden yanlis ama Hasar dogru olan hatalarin payi: "
      f"%{100*np.sum(h_ok & ~n_ok)/max(1,np.sum(~(h_ok & n_ok))):.1f}")