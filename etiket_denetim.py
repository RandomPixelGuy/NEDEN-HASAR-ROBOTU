import config, pandas as pd
print(config.FEEDBACK_AKTIF)
df = pd.read_csv(config.SECIM_GUNLUGU, encoding="utf-8-sig")
print(len(df), "kayit")