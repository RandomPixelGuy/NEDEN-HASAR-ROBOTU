# -*- coding: utf-8 -*-
"""
config.py — TUM AYARLAR BURADA
==============================

Projedeki hicbir script'in icine elle deger yazilmaz. Degistirmek
istediginiz her sey bu dosyada. Bir ayari degistirdikten sonra hangi
asamayi yeniden calistirmaniz gerektigi her bolumun basinda yazili.

Dosya yollari proje klasorune GORE (relative) verilmistir; projeyi
baska bir bilgisayara kopyalasaniz da calisir.
"""

from pathlib import Path

# ==========================================================================
# 1) KLASOR VE DOSYA YOLLARI
# ==========================================================================
# PROJE_KOK: bu config.py dosyasinin bulundugu klasor.
PROJE_KOK = Path(__file__).resolve().parent

VERI_KLASORU   = PROJE_KOK / "veri"      # girdi dosyalari (siz koyarsiniz)
CIKTI_KLASORU  = PROJE_KOK / "cikti"     # script'lerin urettigi dosyalar
AYAR_KLASORU   = PROJE_KOK / "ayarlar"   # duzenlenebilir kelime listeleri
KAYIT_KLASORU  = PROJE_KOK / "kayit"     # sahadan gelen geri besleme gunlugu

# --- GIRDI DOSYALARI -------------------------------------------------------
# Katalog: gecerli Neden-Hasar ciftlerinin resmi listesi.
KATALOG_DOSYASI = VERI_KLASORU / "Dataset.xlsx"
KATALOG_SAYFASI = "Neden_Hasar_Mevcut"

# Ana veri: gecmis kayitlar (aciklama + girilmis kodlar).
# .xlsx veya .csv olabilir; uzantiya gore otomatik okunur.
ANA_VERI_DOSYASI = VERI_KLASORU / "tablo1_birlesik.xlsx"

# --- CIKTI DOSYALARI (otomatik olusur, elle dokunmayin) --------------------
KATALOG_CIKTI      = CIKTI_KLASORU / "katalog.pkl"
KATALOG_EXCEL      = CIKTI_KLASORU / "katalog_ozet.xlsx"
VERI_TEMIZ         = CIKTI_KLASORU / "veri_temiz.pkl"
VERI_SORUNLU_EXCEL = CIKTI_KLASORU / "sorunlu_satirlar.xlsx"
HAZIRLIK_RAPORU    = CIKTI_KLASORU / "01_02_hazirlik_raporu.txt"
MODEL_DOSYASI      = CIKTI_KLASORU / "model.pkl"
VEKTORLESTIRICI    = CIKTI_KLASORU / "vektorlestirici.pkl"
MODEL_RAPORU       = CIKTI_KLASORU / "03_model_raporu.txt"
KELIME_ONERI_EXCEL = CIKTI_KLASORU / "kelime_onerileri.xlsx"
DUZELTICI_DOSYASI  = CIKTI_KLASORU / "duzeltici.pkl"
SEMANTIK_DOSYASI   = CIKTI_KLASORU / "semantik_katman.pkl"
DUZELTME_RAPORU    = CIKTI_KLASORU / "02_duzeltme_ornekleri.xlsx"

# --- DUZENLENEBILIR AYAR DOSYALARI ----------------------------------------
ELENEN_KELIMELER_DOSYASI  = AYAR_KLASORU / "elenen_kelimeler.json"
KORUNAN_KELIMELER_DOSYASI = AYAR_KLASORU / "korunan_kelimeler.json"
YAZIM_DUZELTME_DOSYASI    = AYAR_KLASORU / "yazim_duzeltme.json"

# --- GERI BESLEME GUNLUGU --------------------------------------------------
SECIM_GUNLUGU = KAYIT_KLASORU / "secim_gunlugu.csv"


# ==========================================================================
# 2) SUTUN ISIMLERI
# ==========================================================================
# Ana veri dosyanizdaki sutun basliklari birebir buraya yazilir.
# Excel'de baslik farkliysa SADECE burayi degistirin, kodlara dokunmayin.
# Degisiklik sonrasi: 02 -> 03 yeniden calistirilir.

SUTUN_ACIKLAMA = "Aciklama"                 # serbest metin
SUTUN_NEDEN    = "Neden"                    # girilmis neden kodu
SUTUN_HASAR    = "Hasar"                    # girilmis hasar kodu

# Asagidakiler ZORUNLU DEGIL. Veri setinizde yoksa None birakin,
# pipeline o adimi otomatik atlar.
SUTUN_KALITE       = None  # yoksa: None
SUTUN_SIPARIS_NO   = "Siparis_No"              # yoksa: None
SUTUN_KAYNAK_DOSYA = "Kaynak_Dosya"            # yoksa: None
SUTUN_SIPARIS_TIPI = None                      # varsa yazin (orn. "Kod_Aciklama")

# Katalog dosyasindaki sutun basliklari
KAT_SUTUN_TUR     = "Katalog Türü"
KAT_SUTUN_KOD     = "Kod açıklama"
KAT_SUTUN_NEDEN   = "Neden"
KAT_SUTUN_HASAR   = "Hasar"


# ==========================================================================
# 3) ELEME KURALLARI  (Asama 02)
# ==========================================================================
# Bu bolumu degistirdikten sonra: 02 -> 03 yeniden calistirilir.

# --- 3a) Otomatik atanan ciftler ------------------------------------------
# Bu ciftler sistem tarafindan, aciklamaya BAKILMADAN atanir. Aciklama ile
# kod arasinda gercek bir bag olmadigi icin modele verilirse gurultu olur.
# Format: ("NEDEN", "HASAR"). Yeni cift eklemek icin listeye satir ekleyin.
OTOMATIK_CIFTLER = [
    ("SCADA", "MANEVRA"),
]

# --- 3b) Aciklama kalite filtresi ----------------------------------------
# SUTUN_KALITE = None ise bu ayar yok sayilir.
# Buyuk/kucuk harf ve bastaki/sondaki bosluk onemli degildir.
KABUL_EDILEN_KALITE = ["ORTA", "YUKSEK", "YÜKSEK", "DUSUK", "DÜŞÜK"]

# --- 3c) Aciklama uzunluk filtresi ---------------------------------------
# 0 yazarsaniz uzunluk filtresi tamamen kapanir.
# DIKKAT: bu esigi yukseltmek, kisa ama gecerli aciklamalari (ve dolayisiyla
# bazi kategorileri toptan) veriden silebilir. Once 0 ile deneyin.
MIN_ACIKLAMA_KARAKTER = 0
MIN_ACIKLAMA_KELIME   = 2

# --- 3d) Nadir cift filtresi ---------------------------------------------
# Bir Neden-Hasar cifti veride bu sayidan az geciyorsa modelden cikarilir.
# Gerekce: 3 ornekten genelleme ogrenilmez, sadece ezber olur.
MIN_ORNEK_SAYISI = 15

# --- 3e) Katalog disi satirlar -------------------------------------------
# True  : katalogda olmayan satirlar egitimden CIKARILIR (kati kisit)
# False : dahil edilir; veride yeterince sik gorulen ciftler "GOZLEMLENEN"
#         olarak isaretlenip GENISLETILMIS KATALOGA eklenir. Arayuz bu
#         ciftleri "katalogda yok - veriden gozlemlendi" rozetiyle gosterir.
#
# GERI ALMAK ICIN: bu ayari True yapip 02 ve 03'u yeniden calistirin.
# Baska hicbir yerde degisiklik gerekmez.
KATALOG_DISI_SATIRLARI_AT = False

# Katalogda olmayan bir cift, genisletilmis kataloga girmek icin veride en az
# kac kez gecmeli? Dusuk esik veri girisi hatalarini da "gecerli cift"
# sayar; yuksek esik gercek ama seyrek ciftleri disarida birakir.
GOZLEMLENEN_MIN_ORNEK = 50

# Katalogda olmayan bir cift veride HER IKI YONDE de goruluyorsa
# (orn. "AYDINLATMA BAKIMI||BAKIM IHTIYACI" 3056 kez, tersi 805 kez),
# cogunluk yonu dogru kabul edilip azinlik yonu ona cevrilir. Bu, katalog
# hakemliginin kapsamadigi satirlarda takas duzeltmesini surdurur.
GOZLEMLENEN_COGUNLUK_YONUNE_CEVIR = True

# Neden/Hasar takasini otomatik duzelt (katalog hakem).
KATALOG_ILE_TAKAS_DUZELT = True


# ==========================================================================
# 4) METIN ISLEME  (Asama 02 ve 03)
# ==========================================================================
# Degisiklik sonrasi: 02 -> 03 yeniden calistirilir.

# Sayilari tek bir isarete cevir. "5105TM" ve "2737TM" ayni sey demek;
# tek tek sayilari ogrenmek modelin isine yaramaz, sadece sozluk sisirir.
SAYILARI_SADELESTIR = True
SAYI_ISARETI = " <sayi> "

# Noktalama isaretlerini bosluga cevir.
NOKTALAMA_TEMIZLE = True

# --- YAZIM DUZELTME (AUTOCORRECT + SPATIAL MODEL) ------------------------
# Sozluk verinin KENDISINDEN uretilir (TDK'dan degil): saha metninin buyuk
# kismi TDK'da olmayan kisaltmalardan olusuyor (tee412, ybh, nt, sdk).
#
# TASARIM ILKESI: VERI BOZMAKTANSA DUZELTMEMEK.
# Bir duzeltme icin UC KOSULUN HEPSI saglanmali:
#   1. kaynak kelime koruma esiginin altinda olmali
#   2. hedef, kaynaktan en az N kat daha sik gecmeli
#   3. hata klavye geometrisiyle aciklanabilmeli (spatial model)
AUTOCORRECT_AKTIF = True        # once False ile calistirip raporu inceleyin

# --- 1. KATMAN: KORUMA FREKANSI ---
# Corpusta bu sayidan fazla gecen her kelime GERCEK kabul edilir ve
# spatial kademesinde asla duzeltilmez. "temas" 40 kez geciyorsa nadir
# olabilir ama hatali degildir - onceki surumun "temas -> teias" hatasi
# tam olarak bu korumanin eksikliginden kaynaklaniyordu.
AUTOCORRECT_KORUMA_FREKANSI = 3

# --- 2. KATMAN: FREKANS ORANI ---
# Hedef, kaynaktan en az bu kat daha sik gecmeli. Gercek yazim hatalari
# dogru yazimdan onlarca kat daha seyrektir; oran dusukse iki kelime de
# muhtemelen gercektir ve dokunulmamalidir.
AUTOCORRECT_MIN_FREKANS_ORANI = 10.0

# Bir kelimenin DUZELTME HEDEFI olabilmesi icin gereken mutlak frekans.
AUTOCORRECT_MIN_ADAY_FREKANSI = 20

# --- 3. KATMAN: SPATIAL MODEL ---
# Google'in Gboard'da kullandigi yaklasimin cekirdegi: yazim hatasi
# rastgele degil, klavye geometrisinin urunudur. Parmak hedefledigi tusun
# YANINA duser. Bir duzeltme ancak makul bir parmak kaymasiyla
# aciklanabiliyorsa kabul edilir.
#   m <-> n : 1.00  komsu -> kabul
#   m <-> i : 3.74  uzak  -> RED   ("temas" -> "teias" boyle engellenir)
AUTOCORRECT_SPATIAL_ZORUNLU = True
AUTOCORRECT_SPATIAL_ESIK = 1.6   # 1.6 = yan yana + caprazlama komsu tuslar

# Diacritic kaybi ("sıgorta" -> "sigorta") SISTEMATIK bir hatadir: klavyede
# Turkce karakter yoksa kullanici hep ayni sekilde yazar, dolayisiyla yanlis
# yazim da sik tekrar eder ve koruma esigini gecer. Bu yuzden katlama
# kademesi korumayi asabilir - frekans orani sarti yine de gecerlidir.
AUTOCORRECT_KATLAMA_KORUMAYI_ASAR = True

# Bundan kisa kelimeler hicbir kademede duzeltilmez.
AUTOCORRECT_MIN_KELIME_UZUNLUGU = 5

# Bu uzunlugun altindaki kelimeleri at ("ve", "bir" gibi).
# KORUNAN kelimeler bu kuraldan muaftir (orn. "ag", "yg", "og").
MIN_KELIME_UZUNLUGU = 3


# ==========================================================================
# 5) MODEL AYARLARI  (Asama 03)
# ==========================================================================
# Degisiklik sonrasi: 03 yeniden calistirilir.

TEST_ORANI    = 0.2    # verinin %20'si test icin ayrilir
RASTGELE_TOHUM = 42    # ayni sonucu tekrar uretebilmek icin sabit

# TF-IDF
TFIDF_MAX_OZELLIK = 30000   # sozlukteki en fazla kelime sayisi
TFIDF_NGRAM       = (1, 2)  # (1,2) = tek kelimeler + ikili kelime gruplari
TFIDF_MIN_DF      = 3       # en az 3 satirda gecmeyen kelimeyi at
TFIDF_SUBLINEAR   = True    # cok tekrar eden kelimenin etkisini yumusat

# --- KARAKTER N-GRAM ------------------------------------------------------
# Kelimeleri 3-5 harflik parcalara boler. Turkce eklemeli bir dil oldugu icin
# "direk / direge / diregi / direkler" ayni parcalari paylasir; kok bulmaya
# (stemming) gerek kalmadan cekim ekleri buyuk olcude hallolur.
# Autocorrect'ten SONRA bile kalan kucuk farklari da tolere eder.
KARAKTER_NGRAM_AKTIF = False
KARAKTER_NGRAM_ARALIK = (3, 5)
KARAKTER_MAX_OZELLIK = 20000

# --- Siniflandirici secimi ------------------------------------------------
#   "sgd"      : SGDClassifier. Cok hizli, buyuk veride tercih edilir.
#                Siralamasi iyidir ama URETTIGI OLASILIKLAR KALIBRE DEGILDIR:
#                "%0.5" dedigi bir tahmin aslinda dogru olabilir. Bu yuzden
#                arayuz mutlak yuzde yerine NISBI GUC gosterir.
#   "logistic" : LogisticRegression. Daha yavas (buyuk veride dakikalar) ama
#                olasiliklari cok daha gercekci. Nihai urunde bunu tercih edin.
MODEL_TURU = "sgd"

MODEL_MAX_ITER      = 60
MODEL_SINIF_AGIRLIK = "balanced"  # dengesiz siniflar icin; None da olabilir
MODEL_N_JOBS        = -1          # -1 = tum islemci cekirdekleri

# Degerlendirmede raporlanacak Top-K degerleri
TOP_K_LISTESI = [1, 3, 5]


# ==========================================================================
# 6) TAHMIN VE ARAYUZ  (Asama 04 ve 05)
# ==========================================================================
# Degisiklik sonrasi yeniden egitim GEREKMEZ, sadece 05'i yeniden baslatin.

VARSAYILAN_ADAY_SAYISI = 5      # ekranda kac oneri gosterilsin
MIN_GUVEN_ESIGI        = 0.005  # bu mutlak olasiligin altindaki adaylar elenir

# --- NISBI GUC: 900 sinifli bir problemde asil olculecek sey budur ---------
# 894 sinif varsa rastgele tahminin olasiligi 1/894 = %0.11'dir. Yani %5'lik
# bir tahmin aslinda rastgeleden 45 KAT iyidir - mutlak sayiya bakip "dusuk"
# demek yaniltici olur. Bu yuzden guveni rastgele seviyesine BOLEREK olcuyoruz:
#     nisbi_guc = olasilik * sinif_sayisi      (1.0 = rastgele kadar iyi)
# Arayuzdeki renk ve uyarilar bu olcuye gore calisir.
NISBI_GUC_YUKSEK = 20.0   # bunun ustu: model emin           (yesil)
NISBI_GUC_ORTA   = 5.0    # arasi: makul                     (sari)
                          # altinda: zayif sinyal            (kirmizi + uyari)

# En iyi adayin nisbi gucu bunun altindaysa kullaniciya uyari gosterilir.
DUSUK_GUVEN_UYARISI_NISBI = 5.0

# Guven esigi tum adaylari elese bile en az bu kadar aday her zaman gosterilir.
# (Kullaniciyi bos ekranla birakmamak icin - bos ekran yardim etmez.)
HER_ZAMAN_GOSTERILECEK_ADAY = 3

# --- GERI BESLEME DONGUSU KORUMASI ---------------------------------------
# Model surekli en sik secileni onerirse, calisan onu secer, model daha da
# emin olur ve veri zamanla saha gerceginden kopar. Bunu onlemek icin
# vakalarin kucuk bir yuzdesinde oneri sirasi bilincli olarak karistirilir.
# Boylece bozulmamis, tarafsiz veri akmaya devam eder.
KESIF_ORANI = 0.03   # %3. 0.0 yazarsaniz kesif kapanir (tavsiye edilmez).

# Calisanin hangi oneriyi sectigini kaydet (model iyilestirme icin altin veri)
SECIMLERI_KAYDET = True


# ==========================================================================
# 7) SEMANTIK KASKAD (IKINCI KATMAN)  —  Asama 07
# ==========================================================================
# MIMARI
#   SGD (birinci katman) tum trafigi karsilar.
#   Guven yeterliyse karar orada biter; ikinci katman hic calismaz.
#   Guven dusukse SEMANTIK KATMAN devreye girer (vakalarin kucuk bir kismi).
#
# NEDEN FINE-TUNING DEGIL
#   BERTurk'u kendi verinizle ince ayar yaparsaniz o da AYNI veriden ogrenir.
#   HIRSIZLIK icin sifir ornek varsa fine-tune edilmis model de sifir
#   ornekten ogrenemez. Ise yarayan sey modelin DONDURULMUS hali: degeri
#   sizin verinizden degil, onceden gordugu milyonlarca Turkce cumleden
#   geliyor. Fine-tune ederseniz bu bilgiyi bozarsiniz.
#
# KURULUM
#   pip install sentence-transformers
#   python 07_semantik_hazirla.py
#
# Kurulu degilse veya 07 calistirilmamissa sistem eskisi gibi calisir;
# kaskad sessizce devre disi kalir. 00-06 hattina hicbir sey olmaz.

SEMANTIK_KATMAN_AKTIF = True    # acmak icin True yapip 07'yi calistirin

SEMANTIK_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
# Turkce'ye ozel alternatif (daha iyi olabilir, HuggingFace'te aratin):
#   "emrecan/bert-base-turkish-cased-mean-nli-stsb-tr"

# Birinci katmanin nisbi gucu bunun ALTINDAYSA ikinci katman devreye girer.
# Yuksek deger = daha sik devreye girer (yavas ama kapsayici)
# Dusuk deger  = nadiren devreye girer (hizli, sadece en zor vakalar)
SEMANTIK_TETIK_NISBI_GUC = 5.0

# Birlestirmede semantik katmanin payi (0.0 = sadece SGD, 1.0 = sadece semantik)
# 0.4 dengeli bir baslangic: SGD'nin jargon bilgisi korunur, semantik
# katman bosluklari doldurur.
SEMANTIK_AGIRLIK = 0.4


# ==========================================================================
# 8) FASTTEXT 
# ==========================================================================
# FASTTEXT
FASTTEXT_AKTIF      = False
FASTTEXT_EPOCH      = 30
FASTTEXT_LR         = 0.1 #0.5
FASTTEXT_WORD_NGRAM = 2 #3
FASTTEXT_MINN       = 3
FASTTEXT_MAXN       = 6
FASTTEXT_DIM        = 100
FASTTEXT_LOSS       = "softmax" #softmax
FASTTEXT_MIN_COUNT  = 1
FASTTEXT_THREAD     = None
MOTOR_TURU = "sgd" #sgd

FASTTEXT_MODEL_DOSYASI   = CIKTI_KLASORU / "fasttext_model.bin"
FASTTEXT_ETIKET_DOSYASI  = CIKTI_KLASORU / "fasttext_etiketler.pkl"

# =========================================================================
# BERTÜRK
KULLAN_BERTURK = True # BERTürk + SGD hibrit yapısını açıp kapatmak için şalter
BERT_MODEL_ISMI = "dbmdz/bert-base-turkish-cased"
BERT_BATCH_SIZE = 16
# =========================================================================