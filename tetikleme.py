# -*- coding: utf-8 -*-
import numpy as np
import config, motor, ortak

ortak.konsolu_hazirla()
df = ortak.tablo_oku(config.VERI_TEMIZ).sample(3000, random_state=42)

m = motor.motoru_yukle()
X = m.vektorlestirici.transform(df["Aciklama_Islenmis"].astype(str))
P = m.model.predict_proba(X)
nisbi = P.max(axis=1) * len(m.model.classes_)

print(f"Ortalama nispi guc : {nisbi.mean():.1f}x")
print(f"Medyan             : {np.median(nisbi):.1f}x")
for esik in [3, 5, 8, 12, 20]:
    print(f"  esik {esik:>2}x -> vakalarin %{100*(nisbi < esik).mean():.1f}'i tetiklenir")

print("\n--- EN DUSUK GUVENLI 15 ACIKLAMA (tetik adaylari) ---")
for i in np.argsort(nisbi)[:15]:
    print(f"{nisbi[i]:6.1f}x  {str(df['Aciklama'].iloc[i])[:85]}")