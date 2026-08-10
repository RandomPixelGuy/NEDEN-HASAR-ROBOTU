# -*- coding: utf-8 -*-
import pandas as pd
import config, ortak

ortak.konsolu_hazirla()

# --- kendi dosya yolunuzu yazin ---
DOSYA = config.VERI_KLASORU / "dogru_eslesmeler.xlsx"
df = ortak.tablo_oku(DOSYA)
print("Sutunlar:", df.columns.tolist())
print(f"Satir: {len(df):,}\n")

# Sutun adlarinizla eslesecek sekilde duzeltin
SUT_ACIKLAMA, SUT_NEDEN, SUT_HASAR = "Aciklama", "Neden", "Hasar"

def kod_metinde_mi(satir, esik=2):
    """Kod kelimelerinden en az `esik` tanesi aciklamada geciyor mu?"""
    metin = ortak.tr_kucult(str(satir[SUT_ACIKLAMA]))
    kelimeler = set()
    for kod in (satir[SUT_NEDEN], satir[SUT_HASAR]):
        kelimeler |= {k for k in ortak.tr_kucult(str(kod)).split() if len(k) > 4}
    if not kelimeler:
        return False
    return sum(1 for k in kelimeler if k in metin) >= esik

df["Tip"] = df.apply(
    lambda s: "A (kod metinde)" if kod_metinde_mi(s) else "B (cikarim gerekli)",
    axis=1,
)

print(df["Tip"].value_counts().to_string())
print(f"\nB tipi oran: %{100*(df['Tip'].str.startswith('B')).mean():.1f}")

print("\n--- B TIPI ORNEKLER (asil deger burada) ---")
for _, s in df[df["Tip"].str.startswith("B")].sample(
        min(10, (df["Tip"].str.startswith("B")).sum()), random_state=1).iterrows():
    print(f"\n  {str(s[SUT_ACIKLAMA])[:95]}")
    print(f"     -> {s[SUT_NEDEN]} || {s[SUT_HASAR]}")

print("\n--- A TIPI ORNEKLER (kopyalama ogretir) ---")
for _, s in df[df["Tip"].str.startswith("A")].sample(
        min(5, (df["Tip"].str.startswith("A")).sum()), random_state=1).iterrows():
    print(f"  {str(s[SUT_ACIKLAMA])[:80]}  ->  {s[SUT_NEDEN]} || {s[SUT_HASAR]}")

ortak.tablo_yaz(df, config.CIKTI_KLASORU / "dogru_eslesme_tipli.xlsx")