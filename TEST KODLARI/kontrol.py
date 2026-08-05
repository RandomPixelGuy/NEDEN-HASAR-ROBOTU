# -*- coding: utf-8 -*-
import ortak, config

ortak.konsolu_hazirla()
df = ortak.tablo_oku(config.VERI_TEMIZ)

print("Toplam satir:", len(df))
if "Kaynak_Dosya" in df.columns:
    print("\nKaynak dosyalar (duz_dosya/ters_dosya gorurseniz SAHTE veridir):")
    print(df["Kaynak_Dosya"].value_counts())

metinler = df["Aciklama"].astype(str).map(ortak.tr_kucult)

for anahtar in ["cal", "çal", "hirsiz", "hırsız", "kacak", "kaçak"]:
    alt = df[metinler.str.contains(anahtar, na=False, regex=False)]
    print("\n" + "=" * 60)
    print(f"'{anahtar}' gecen satir sayisi: {len(alt)}")
    if len(alt):
        print("En sik 5 Neden:")
        print(alt["Neden"].value_counts().head(5))
        print("Ornek aciklamalar:")
        for m in alt["Aciklama"].head(3):
            print("   -", str(m)[:90])
            
import pandas as pd
ham = pd.read_excel(config.ANA_VERI_DOSYASI)
print("\nHAM veride kaynak dagilimi:")
print(ham[config.SUTUN_KAYNAK_DOSYA].value_counts())

sorunlu = pd.read_excel(config.VERI_SORUNLU_EXCEL)
print("\nKatalog disi kalan en sik 20 cift:")
print(sorunlu.head(20).to_string())