# Neden-Hasar Kod Önerici

Saha çalışanının yazdığı serbest açıklamadan, kataloğa uygun **Neden-Hasar
kodunu** otomatik öneren sistem. Amaç manuel kod girişini ortadan kaldırmak;
çalışan sadece ne yaptığını yazar, sistem geçerli kodları önerir.

---

## 1. Kurulum

### Python

Terminalde (Windows'ta **Komut İstemi / cmd**, Mac'te **Terminal**):

```
python --version
```

Sürüm numarası çıkmalı (3.9 veya üzeri). Çıkmıyorsa
[python.org/downloads](https://www.python.org/downloads/) adresinden kurun.
**Windows'ta kurulum ekranında "Add Python to PATH" kutucuğunu işaretleyin** —
bu atlanırsa yukarıdaki komut çalışmaz.

### Kütüphaneler

Proje klasörüne girip tek komutla kurun:

```
cd yol/spark_ai
pip install -r requirements.txt
```

---

## 2. Klasör yapısı

```
proje/
├── config.py                  ← TÜM AYARLAR BURADA (tek düzenleyeceğiniz dosya)
├── ortak.py                   ← paylaşılan yardımcı fonksiyonlar
├── motor.py                   ← tahmin motoru (kütüphane)
│
├── 00_test_verisi_uret.py     ← isteğe bağlı: sahte veri üretir (deneme için)
├── 01_katalog_hazirla.py      ← geçerli kod çiftlerini hazırlar
├── 02_veri_hazirla.py         ← temizlik + takas düzeltmesi
├── 03_model_egit.py           ← model eğitimi ve değerlendirme
├── 04_tahmin.py               ← terminalden hızlı test
├── 05_arayuz.py               ← final ürün ekranı
├── 06_kelime_yonetimi.py      ← elenen kelimeleri düzenleme aracı
│
├── veri/                      ← GİRDİ: kendi dosyalarınızı buraya koyun
│   ├── Dataset.xlsx           ← katalog
│   └── tablo1_birlesik.xlsx   ← ana veri
├── cikti/                     ← script'lerin ürettiği dosyalar (otomatik)
├── ayarlar/                   ← düzenlenebilir kelime listeleri (otomatik)
└── kayit/                     ← sahadan gelen seçim günlüğü (otomatik)
```

---

## 3. Çalıştırma sırası

| Sıra | Komut | Ne yapar | Ne zaman tekrar |
|---|---|---|---|
| 1 | `python 01_katalog_hazirla.py` | Geçerli kod çiftlerini hazırlar | Katalog değişince |
| 2 | `python 02_veri_hazirla.py` | Temizlik, takas düzeltmesi, filtreler | Veri veya ayar değişince |
| 3 | `python 03_model_egit.py` | Modeli eğitir, değerlendirir | 02 çalışınca |
| 4 | `python 04_tahmin.py` | Terminalden hızlı test | İstediğiniz zaman |
| 5 | `streamlit run 05_arayuz.py` | Ürün ekranı | Günlük kullanım |
| — | `python 06_kelime_yonetimi.py` | Kelime listelerini düzenler | İhtiyaç oldukça |

**Not:** 5. adım `python` ile değil `streamlit run` ile başlatılır.
Tarayıcıda `http://localhost:8501` açılır.

### Önce denemek isterseniz

Gerçek veriniz hazır değilse, tüm hattı sahte veriyle bir kez çalıştırın:

```
python 00_test_verisi_uret.py
python 01_katalog_hazirla.py
python 02_veri_hazirla.py
python 03_model_egit.py
python 04_tahmin.py
```

Gerçek veriyle çalışırken `00`'ı **çalıştırmayın**; kendi dosyanızı
`veri/` klasörüne koyup `config.ANA_VERI_DOSYASI` ayarını ona yöneltin.

---

## 4. Sistemin mantığı

### Katalog kısıtı

Model asla katalog dışına çıkamaz. Bu bir kontrol değil, **mimarinin doğal
sonucu**: sınıflandırıcı yalnızca eğitimde gördüğü sınıflardan birini
çıktı verebilir; metin üreten bir model değil ki uydurma kombinasyon
yazabilsin. `03_model_egit.py` bunu her eğitimde otomatik doğrular.

### Takas düzeltmesi

Kaynak dosyaların bir kısmında Neden/Hasar sütun sırası ters. Katalog hakem
olarak kullanılır:

```
(Neden, Hasar) katalogda var mı?  →  DOĞRU
(Hasar, Neden) katalogda var mı?  →  TERS, düzeltilir
İkisi de yok                      →  KATALOG_DIŞI, ayrılır
```

`cikti/sorunlu_satirlar.xlsx` dosyasında katalog dışı kalan kod çiftlerini
inceleyebilirsiniz.

### Nispi güç — neden yüzdeye bakmıyoruz

894 sınıflı bir problemde rastgele tahminin olasılığı %0,11'dir. Yani %5'lik
bir tahmin aslında **rastgeleden 45 kat iyidir**. Mutlak yüzdeye bakıp
"düşük" demek yanıltıcı olur. Arayüz bu yüzden "rastgeleden kaç kat iyi"
ölçüsünü gösterir.

`config.MODEL_TURU = "logistic"` yaparsanız olasılıklar daha gerçekçi
(kalibre) olur, ama eğitim yavaşlar. Nihai üründe bu tercih edilmelidir.

### Top-K — ürün için asıl metrik

Ürün bir autocomplete. Çalışana 5 aday gösteriliyorsa, doğru cevabın o 5'in
içinde olması yeterlidir. Top-1 %70 ama Top-5 %95 ise ürün başarılıdır.

### Keşif — geri besleme döngüsü koruması

Model hep en sık seçileni önerirse, çalışan onu seçer, model daha da emin
olur ve veri zamanla saha gerçeğinden kopar. Bu **kendi kendini doğrulayan
kehanettir**; iki yıl sonra tüm metrikler mükemmel görünür ama sistem kendi
ürettiği dağılımı tahmin ediyordur.

Bunu önlemek için kayıtların küçük bir yüzdesinde (`config.KESIF_ORANI`,
varsayılan %3) öneri sırası bilinçli olarak karıştırılır; böylece bozulmamış,
tarafsız veri akmaya devam eder. **Bu ayarı kapatmayın.**

---

## 5. Elenecek kelimeleri düzenleme

Üç liste var, hepsi `ayarlar/` klasöründe JSON olarak tutulur ve üç yoldan
düzenlenebilir: metin editörüyle, `06_kelime_yonetimi.py` ile, veya arayüzün
"Kelime yönetimi" sekmesinden.

| Liste | Ne işe yarar | Örnek |
|---|---|---|
| `elenen_kelimeler.json` | Metinden tamamen silinir | "yapıldı", "ile", "gerekli" |
| `korunan_kelimeler.json` | Asla silinmez, kısa olsa bile | "ag", "yg", "og", "nh", "tm" |
| `yazim_duzeltme.json` | Yanlış yazım → standart yazım | "sıgorta" → "sigorta" |

### Veriden otomatik öneri

```
python 06_kelime_yonetimi.py oner
```

Bu komut her kelimenin kaç farklı Neden-Hasar çiftinde geçtiğini ve
"yoğunlaşmasını" (geçtiği satırların ne kadarı tek bir çifte ait) hesaplar:

- **Çok çifte yayılmış + yoğunlaşması düşük** → ayırt edici değil, elenebilir
- **Yoğunlaşması yüksek** → değerli sinyal, **sakın elemeyin**

Tam liste `cikti/kelime_onerileri.xlsx` dosyasına yazılır.

### Komutlar

```
python 06_kelime_yonetimi.py                      # menü
python 06_kelime_yonetimi.py liste                # tüm listeleri göster
python 06_kelime_yonetimi.py ekle yapildi gerekli # elenen listesine ekle
python 06_kelime_yonetimi.py cikar yapildi        # elenen listesinden çıkar
python 06_kelime_yonetimi.py koru ag yg og        # korunan listesine ekle
python 06_kelime_yonetimi.py cikarkoru ag         # korunan listesinden çıkar
python 06_kelime_yonetimi.py duzelt sıgorta sigorta
python 06_kelime_yonetimi.py oner                 # veriden öneri üret
```

**Uyarı:** Bir kelimeyi elemek geri alınabilir, ama yanlış eleme sinyal
kaybettirir. "sigorta" kelimesini elerseniz SIGORTA ARIZA sınıfını büyük
ölçüde kaybedersiniz. Önce `oner` çıktısına bakın.

Kelime listesi değiştiğinde model yeniden eğitilmelidir:

```
python 02_veri_hazirla.py
python 03_model_egit.py
```

---

## 6. Ayarlar (config.py)

En sık dokunacağınız ayarlar:

| Ayar | Ne yapar |
|---|---|
| `SUTUN_*` | Excel'deki sütun başlıklarınız |
| `OTOMATIK_CIFTLER` | Açıklamadan bağımsız atanan çiftler (SCADA+MANEVRA) |
| `KABUL_EDILEN_KALITE` | Hangi kalite sınıfları eğitime girsin |
| `MIN_ORNEK_SAYISI` | Nadir çiftleri eleme eşiği |
| `MIN_ACIKLAMA_KARAKTER` | 0 = uzunluk filtresi kapalı (önerilen) |
| `MODEL_TURU` | `"sgd"` (hızlı) veya `"logistic"` (kalibre) |
| `KESIF_ORANI` | Geri besleme koruması (%3, kapatmayın) |

---

## 7. Sık çıkan hatalar

| Hata | Sebep ve çözüm |
|---|---|
| `ModuleNotFoundError` | `pip install -r requirements.txt` çalıştırılmamış |
| `FileNotFoundError: ...pkl` | Önceki aşama çalıştırılmamış; sırayı takip edin |
| `KeyError: 'Neden'` | Sütun adı farklı; `config.py` içindeki `SUTUN_*` ayarlarını düzeltin (hata mesajı mevcut sütunları listeler) |
| `PermissionError` | Çıktı Excel dosyası hâlâ Excel'de açık; kapatıp tekrar deneyin |
| `Kalite filtresi TÜM satırları eledi` | `KABUL_EDILEN_KALITE` değerleri verideki yazımla eşleşmiyor; konsoldaki listeye bakıp birebir yazın |
| Türkçe karakterler bozuk | `ortak.konsolu_hazirla()` bunu otomatik düzeltir; her script'in başında çağrılır |

---

## 8. Bilinmesi gereken sınırlar

**Tavan sıfır hata değil.** Bazı açıklamalar kodu belirlemeye yetecek bilgiyi
fiziksel olarak taşımıyor ("tesis çalışması yapıldı" cümlesi onlarca
kombinasyon arasında ayrım yapamaz). Bu, hiçbir modelin aşamayacağı bir alt
sınırdır. Hedefi buna göre koyun: aynı açıklamanın farklı kodlarla
etiketlendiği satırların oranı, size tavanın nerede olduğunu söyler.

**Modelin karıştırdığı kategoriler taksonominin sorunudur.**
`03_model_egit.py` çıktısındaki "en çok karışan çiftler" listesi, hangi
kodların gerçekte tek bir kod olduğunun veri kanıtıdır. KABLO ARIZASI /
KABLO HASARI, DIREK ARIZA / DIREK HASAR gibi ikizler sahada da ayrılmıyor.
Bu liste, ekiple kategori birleştirme tartışmasının başlangıç noktasıdır.

**Etiketler gerçeği değil, geçmişte bir insanın ne seçtiğini kaydeder.**
Model bunları taklit etmeyi öğrenirse mevcut yanlılığı ölçekler. Keşif oranı
ve geri besleme günlüğü bu riski yönetmek için var.
