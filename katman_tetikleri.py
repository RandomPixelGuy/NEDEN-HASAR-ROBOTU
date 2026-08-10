import pandas as pd
a = pd.read_excel("cikti/olcum_0_baslangic.xlsx", sheet_name="Denetim")
b = pd.read_excel("cikti/olcum_1_sicaklik.xlsx", sheet_name="Denetim")

tetik = b["Ikinci_Katman_Tetigi"].fillna("") != ""
print("tetiklenen satir:", tetik.sum(), "/", len(b))

for ad, m in [("TETIKLENEN", tetik), ("TETIKLENMEYEN", ~tetik)]:
    print(f"\n{ad}  (n={m.sum()})")
    print(f"  once  Top-1 {100*(a.loc[m,'Dogru_Cevap_Sirasi']==1).mean():.1f}%"
          f"  Top-5 {100*(a.loc[m,'Ilk_5_Icinde']=='EVET').mean():.1f}%")
    print(f"  sonra Top-1 {100*(b.loc[m,'Dogru_Cevap_Sirasi']==1).mean():.1f}%"
          f"  Top-5 {100*(b.loc[m,'Ilk_5_Icinde']=='EVET').mean():.1f}%")