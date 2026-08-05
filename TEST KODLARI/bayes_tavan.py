# -*- coding: utf-8 -*-
import numpy as np, pandas as pd
import config, ortak

ortak.konsolu_hazirla()
df = ortak.tablo_oku(config.VERI_TEMIZ)

grup = df.groupby("Aciklama_Islenmis")["Neden_Hasar"]
etiket_sayisi = grup.nunique()
grup_boyutu = grup.size()

print(f"Toplam satir            : {len(df):,}")
print(f"Benzersiz metin         : {len(etiket_sayisi):,}")
print(f"Tekrar eden metin       : {(grup_boyutu > 1).sum():,}")
print(f"Birden fazla ETIKET alan metin: {(etiket_sayisi > 1).sum():,}")

cok_etiketli = grup_boyutu[etiket_sayisi > 1].sum()
print(f"Bu metinlerin kapsadigi satir : {cok_etiketli:,} "
      f"(%{100*cok_etiketli/len(df):.1f})")

# --- TAVAN: metin disinda hicbir bilgi yokken ulasilabilecek en iyi skor ---
def tavan(k):
    toplam = 0
    for _, alt in df.groupby("Aciklama_Islenmis")["Neden_Hasar"]:
        sayim = alt.value_counts()
        toplam += sayim.head(k).sum()   # en iyi k etiketi bilseydik
    return toplam / len(df)

print("\n--- BAYES TAVANI (metin tabanli her modelin ust siniri) ---")
for k in (1, 3, 5):
    print(f"   Top-{k}: %{100*tavan(k):.1f}")

print("\n--- EN COK CELISEN METINLER ---")
celiski = etiket_sayisi.sort_values(ascending=False).head(10)
for metin, adet in celiski.items():
    alt = df[df["Aciklama_Islenmis"] == metin]
    print(f"\n{adet} farkli etiket, {len(alt)} satir:")
    print(f"   metin: {str(metin)[:80]}")
    for etiket, n in alt["Neden_Hasar"].value_counts().head(4).items():
        print(f"      {n:>6}x  {etiket}")