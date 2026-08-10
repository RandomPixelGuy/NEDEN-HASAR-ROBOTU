import csv, shutil
import config

yol = config.SECIM_GUNLUGU
shutil.copy(yol, str(yol) + ".yedek")

with open(yol, encoding="utf-8-sig", newline="") as f:
    satirlar = list(csv.reader(f))       # tirnak-duyarli okuma

baslik = satirlar[0]
n = len(baslik)

temiz, atilan = [], []
for satir in satirlar[1:]:
    if len(satir) == n:
        # aciklama icindeki satir sonlarini tek bosluga indir
        temiz.append([str(a).replace("\n", " ").replace("\r", " ")
                      for a in satir])
    elif len(satir) > n:
        temiz.append([str(a).replace("\n", " ").replace("\r", " ")
                      for a in satir[:n]])
    else:
        atilan.append(satir)

with open(yol, "w", encoding="utf-8-sig", newline="") as f:
    y = csv.writer(f)
    y.writerow(baslik)
    y.writerows(temiz)

print(f"{len(temiz)} satir korundu, {len(atilan)} satir kurtarilamadi")
print("atilanlar:", atilan[:5])