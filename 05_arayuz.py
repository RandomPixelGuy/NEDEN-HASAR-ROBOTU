# -*- coding: utf-8 -*-
"""
ASAMA 05 — KULLANICI ARAYUZU (FINAL URUN)
=========================================

NE YAPAR
    Saha calisaninin yaptigi isi kendi cumleleriyle yazdigi, sistemin de
    altinda gecerli Neden-Hasar kodlarini oneri olarak gosterdigi ekran.

    Uc sekme:
      1. KOD ONERICI     -> asil urun
      2. KELIME YONETIMI -> elenen/korunan/yazim listelerini duzenleme
      3. GERI BESLEME    -> sahadan gelen secimlerin istatistigi

URUN FELSEFESI
    Sistem karar VERMEZ, ONERIR. Son onay her zaman calisandadir.
    Bu hem yanlis tahmin riskini yonetilebilir kilar hem de kabul edilme
    ihtimalini artirir - insanlar kontrolu tamamen alan sistemlere direnir.

CALISTIRMA
    streamlit run 05_arayuz.py

    ("python 05_arayuz.py" DEGIL. Streamlit uygulamalari streamlit
     komutuyla baslatilir; tarayicida http://localhost:8501 acilir.)
"""

import pandas as pd
import streamlit as st

import config
import motor
import ortak

# ==========================================================================
# SAYFA AYARLARI
# ==========================================================================
st.set_page_config(
    page_title="Neden-Hasar Kod Onerici",
    page_icon="⚡",
    layout="centered",
)


def yeniden_calistir():
    """Streamlit surum farkliliklarini tolere eden yeniden yukleme."""
    if hasattr(st, "rerun"):
        st.rerun()
    else:                                   # eski surumler
        st.experimental_rerun()


@st.cache_resource(show_spinner="Model yukleniyor...")
def modeli_hazirla():
    """
    Model yalnizca bir kere yuklenir ve bellekte tutulur.
    cache_resource sayesinde her tus vurusunda diskten okunmaz.
    """
    return motor.motoru_yukle()


def guc_rengi(nisbi_guc):
    """Nisbi guce gore renk ve etiket dondurur."""
    if nisbi_guc >= config.NISBI_GUC_YUKSEK:
        return "🟢", "guclu"
    if nisbi_guc >= config.NISBI_GUC_ORTA:
        return "🟡", "makul"
    return "🔴", "zayif"


# ==========================================================================
# SEKME 1 — KOD ONERICI
# ==========================================================================
def sekme_onerici():
    st.subheader("Yaptiginiz isi kendi cumlelerinizle yazin")
    st.caption("Sistem uygun Neden-Hasar kodunu onerir. Son karar sizindir.")

    # --- kullanici girdileri ---
    aciklama = st.text_area(
        "Is aciklamasi",
        height=120,
        placeholder="Ornek: tee412 cemal gursel mah bir adet demir direk "
                    "duzeltildi, sehim alindi, agac dallari kesildi",
        key="aciklama_girdisi",
    )

    sutun_sol, sutun_sag = st.columns(2)
    with sutun_sol:
        kac_aday = st.slider(
            "Gosterilecek aday sayisi", 3, 10,
            config.VARSAYILAN_ADAY_SAYISI,
        )
    with sutun_sag:
        siparis_tipi = st.selectbox(
            "Siparis tipi (biliniyorsa)",
            options=["(bilinmiyor)"] + siparis_tipleri_getir(),
            help="Siparis tipi secilirse aday havuzu ciddi olcude daralir "
                 "ve dogruluk artar.",
        )

    if not aciklama or not aciklama.strip():
        st.info("Yazmaya baslayin, oneriler burada gorunecek.")
        return

    # --- tahmin ---
    adaylar, bilgi = motor.tahmin_et(
        aciklama,
        kac_aday=kac_aday,
        siparis_tipi=None if siparis_tipi == "(bilinmiyor)" else siparis_tipi,
    )
    # --- yetersiz / anlamsiz girdi ---
    if bilgi.get("yetersiz_girdi"):
        st.warning(
            "⚠️ "
            + bilgi.get(
                "yetersiz_girdi_sebebi",
                "Açıklama yeterli teknik bilgi içermiyor."
            )
        )

        st.info(
            "**Daha doğru tahmin için örnek açıklamalar:**\n\n"
            "• NH sigorta attı\n"
            "• RTU haberleşme problemi var\n"
            "• MUF arızası tespit edildi\n"
            "• Kablo kopması tespit edildi\n"
            "• Trafo bakımı yapıldı\n"
            "• Manevra yapıldı"
        )
        return
    if not adaylar:
        st.warning("Aciklamadan bir sinyal cikarilamadi. Birkac kelime daha "
                   "ekleyerek tekrar deneyin.")
        return

    # --- uyarilar ---
    if bilgi.get("zayif_sinyal"):
        st.warning(
            "Sinyal zayif. Aciklamayi biraz daha detaylandirirsaniz "
            "oneriler belirgin sekilde iyilesir - ne yapildigini ve neyin "
            "arizalandigini yazmak en cok yardim eder."
        )

    if bilgi.get("kesif_modu"):
        st.info(
            "Bu kayitta oneri sirasi bilincli olarak karistirildi. Sistem, "
            "kendi onerilerini dogrulayan bir dongude sikismasin diye "
            "kayitlarin kucuk bir bolumunde tarafsiz veri toplar."
        )

    # --- adaylar ---
    st.subheader("Onerilen kodlar")

    gozlemlenen_var = False

    for aday in adaylar:
        simge, etiket = guc_rengi(aday["nisbi_guc"])

        # Cift resmi katalogda mi, yoksa sadece sahada mi gorulmus?
        rozet = ""
        if aday.get("kaynak") == "GOZLEMLENEN":
            rozet = "  ·  ※"
            gozlemlenen_var = True

        kutu_sol, kutu_sag = st.columns([5, 1])

        with kutu_sol:
            secildi = st.button(
                f"{simge}  {aday['neden']}  →  {aday['hasar']}{rozet}",
                key=f"aday_{aday['sira']}",
                use_container_width=True,
            )
        with kutu_sag:
            st.markdown(
                f"<div style='text-align:right;padding-top:6px'>"
                f"<b>{aday['nisbi_guc']:.0f}x</b><br>"
                f"<span style='font-size:0.75em;color:#888'>{etiket}</span>"
                f"</div>",
                unsafe_allow_html=True,
            )

        # Cubuk: nisbi gucu 0-1 araligina sikistirip gosteriyoruz
        st.progress(min(1.0, aday["nisbi_guc"] / config.NISBI_GUC_YUKSEK))

        if secildi:
            motor.secimi_kaydet(
                aciklama=aciklama,
                adaylar=adaylar,
                secilen_sira=aday["sira"],
                secilen_neden=aday["neden"],
                secilen_hasar=aday["hasar"],
                kesif_modu=bilgi.get("kesif_modu", False),
            )
            st.success(
                f"Secildi — Neden: **{aday['neden']}**  |  "
                f"Hasar: **{aday['hasar']}**"
            )

    if gozlemlenen_var:
        st.caption(
            "※ = Bu eslesme resmi katalogda yer almiyor, ancak sahada duzenli "
            "olarak bu sekilde girilmis. Mantikli bir eslesme oldugu icin "
            "oneriliyor. Kullanmadan once teyit etmeniz onerilir."
        )

    # --- hicbiri uymuyorsa ---
    st.divider()
    with st.expander("Hicbiri uymuyor mu?"):
        st.write(
            "Dogru kodu buradan elle secin. Bu kayit ozellikle degerlidir: "
            "modelin kacirdigi durumlari gosterir ve sonraki egitimde "
            "onceliklendirilir."
        )
        elle_neden = st.selectbox("Neden", options=[""] + neden_listesi_getir())
        elle_hasar = st.selectbox("Hasar", options=[""] + hasar_listesi_getir())
        if st.button("Elle secimi kaydet", type="primary"):
            if elle_neden and elle_hasar:
                motor.secimi_kaydet(
                    aciklama=aciklama,
                    adaylar=adaylar,
                    secilen_sira=0,          # 0 = listede yoktu, elle girildi
                    secilen_neden=elle_neden,
                    secilen_hasar=elle_hasar,
                    kesif_modu=bilgi.get("kesif_modu", False),
                )
                st.success("Elle secim kaydedildi.")
            else:
                st.error("Hem Neden hem Hasar secilmeli.")

    # --- seffaflik ---
    duzeltmeler = bilgi.get("duzeltmeler", [])
    baslik = "Model ne gordu?"
    if duzeltmeler:
        baslik += f"   ({len(duzeltmeler)} kelime duzeltildi)"

    with st.expander(baslik):
        # 1. adim: ham metin
        st.write("**1. Yazdiginiz metin**")
        st.code(aciklama)

        # 2. adim: temizlik
        st.write("**2. Temizlik sonrasi**")
        st.caption(
            "Dolgu kelimeleri atildi, sayilar sadelestirildi, noktalama "
            "temizlendi. Bu listeler 'Kelime yonetimi' sekmesinden "
            "duzenlenebilir."
        )
        st.code(bilgi.get("temizlenmis_metin") or "(bos)")

        # 3. adim: yazim duzeltme
        st.write("**3. Yazim duzeltme (autocorrect)**")
        if duzeltmeler:
            st.caption(
                "Bir duzeltmenin uygulanmasi icin UC KOSUL birden saglanir: "
                "(1) kaynak kelime corpusta nadir olmali, (2) hedef ondan en "
                "az 10 kat sik olmali, (3) hata klavye geometrisiyle "
                "aciklanabilmeli. Ucuncu kosul 'temas -> teias' gibi veri "
                "bozan duzeltmeleri engeller: Turkce Q klavyede m ile i "
                "arasindaki mesafe 3.7 tus, parmak kaymasiyla aciklanamaz."
            )
            st.dataframe(
                pd.DataFrame([
                    {"Yazilan": d["eski"], "Duzeltildi": d["yeni"],
                     "Sebep": d["sebep"]}
                    for d in duzeltmeler
                ]),
                use_container_width=True,
                hide_index=True,
            )
            st.caption(
                "Yanlis bir duzeltme mi var? O kelimeyi 'Kelime yonetimi' → "
                "'Korunan kelimeler' listesine ekleyin; bir daha dokunulmaz."
            )
        else:
            st.caption("Duzeltilecek kelime bulunmadi.")

        # 4. adim: modele giden metin
        if config.MOTOR_TURU == "fasttext":
            bilinen_oran = float(
                bilgi.get("bilinen_kelime_orani", 1.0)
            )
            st.caption(
                f"fastText tarafından tanınan kelime oranı: "
                f"%{100 * bilinen_oran:.0f}"
            )
        st.write("**4. Modele giden metin**")
        st.code(bilgi["islenmis_metin"] or "(bos)")

        st.divider()
        st.write("**5. Karari veren katman**")
        bilinmeyen = bilgi.get("bilinmeyen_kelimeler") or []
        if bilgi.get("semantik_tetiklendi"):
            tetik = bilgi.get("semantik_tetik")
            if tetik == "bilinmeyen_kelime":
                sebep = (
                    "cumlede birinci katmanin **hic gormedigi** kelimeler "
                    f"var ({', '.join(bilinmeyen[:6])}). Birinci katman bu "
                    "kelimeleri okuyamaz, geri kalanina bakip emin ama yanlis "
                    "bir tahmin uretebilir - bu yuzden guveni yuksek olsa bile "
                    "ikinci katman devreye alindi."
                )
            elif tetik == "her_zaman":
                sebep = ("SEMANTIK_MOD = 'her_zaman' secili; ikinci katman "
                         "her tahminde harmanlaniyor.")
            else:
                sebep = (f"birinci katmanin guveni dusuktu "
                         f"({bilgi.get('tetik_nisbi_guc', 0):.1f}x).")
            st.info(
                f"**{bilgi['katman']}** — {sebep}\n\n"
                "Ikinci katman kod adlarinin ANLAMINA bakarak eslestirir: "
                "veride hic gecmeyen 'calinti' gibi bir kelimeyi katalogdaki "
                "'HIRSIZLIK' ile baglayabilir. Harmanlama payi: "
                f"**{bilgi.get('semantik_agirlik', 0):.0%}**"
            )
        else:
            st.success(
                f"**{bilgi['katman']}** — birinci katman yeterince emindi ve "
                "cumledeki kelimeleri taniyordu; ikinci katman hic "
                "calistirilmadi."
            )
            if bilinmeyen:
                st.caption(
                    "Taninmayan kelimeler: " + ", ".join(bilinmeyen[:8]) +
                    "  (esigin altinda kaldi)"
                )
        st.write(f"Degerlendirilen aday sayisi: **{bilgi['aday_havuzu']}**")


@st.cache_data(show_spinner=False)
def siparis_tipleri_getir():
    try:
        kisit = ortak.nesne_yukle(config.KATALOG_CIKTI)
        return sorted(kisit.get("tipe_gore_ciftler", {}).keys())
    except FileNotFoundError:
        return []


@st.cache_data(show_spinner=False)
def cift_kaynak_sayimi():
    """Kac cift resmi katalogdan, kac tanesi veriden gozlemlendi?"""
    try:
        kaynaklar = ortak.nesne_yukle(config.CIKTI_KLASORU / "cift_kaynagi.pkl")
    except FileNotFoundError:
        return {}
    sayim = {}
    for deger in kaynaklar.values():
        sayim[deger] = sayim.get(deger, 0) + 1
    return sayim


@st.cache_data(show_spinner=False)
def neden_listesi_getir():
    try:
        return ortak.nesne_yukle(config.KATALOG_CIKTI)["nedenler"]
    except FileNotFoundError:
        return []


@st.cache_data(show_spinner=False)
def hasar_listesi_getir():
    try:
        return ortak.nesne_yukle(config.KATALOG_CIKTI)["hasarlar"]
    except FileNotFoundError:
        return []


# ==========================================================================
# SEKME 2 — KELIME YONETIMI
# ==========================================================================
def sekme_kelimeler():
    st.subheader("Metin temizleme kelimeleri")
    st.caption(
        "Bu listeler, aciklamadaki hangi kelimelerin modele gidecegini "
        "belirler. Degisiklikler kaydedilir; yeni listelerin modele "
        "yansimasi icin veri hazirlama ve egitim yeniden calistirilmalidir."
    )

    st.warning(
        "Bir kelimeyi elemek geri alinabilir, ama YANLIS eleme sinyal "
        "kaybettirir. Ornegin 'sigorta' kelimesini elerseniz SIGORTA ARIZA "
        "sinifini buyuk olcude kaybedersiniz. Karar vermeden once "
        "`python 06_kelime_yonetimi.py oner` ciktisina bakin.",
        icon="⚠️",
    )

    elenen_sekme, korunan_sekme, yazim_sekme = st.tabs(
        ["Elenen kelimeler", "Korunan kelimeler", "Yazim duzeltmeleri"]
    )

    # ---------------------------------------------------- elenen kelimeler
    with elenen_sekme:
        st.write(
            "**Metinden tamamen silinen kelimeler.** Her kategoride gecen, "
            "hicbirine isaret etmeyen dolgu kelimeleri buraya girer."
        )
        mevcut = sorted(ortak.elenen_kelimeleri_oku())
        st.caption(f"Su an {len(mevcut)} kelime eleniyor.")

        metin = st.text_area(
            "Her satira bir kelime",
            value="\n".join(mevcut),
            height=260,
            key="elenen_metin",
        )
        if st.button("Elenen listesini kaydet", type="primary", key="elenen_kaydet"):
            yeni = {k.strip() for k in metin.splitlines() if k.strip()}
            korunan = ortak.korunan_kelimeleri_oku()
            cakisan = {ortak.tr_kucult(k) for k in yeni} & korunan
            if cakisan:
                st.error(
                    "Su kelimeler KORUNAN listesinde oldugu icin elenemez: "
                    + ", ".join(sorted(cakisan))
                    + ". Once korunan listesinden cikarin."
                )
            else:
                ortak.elenen_kelimeleri_yaz(yeni)
                motor.kelime_listelerini_tazele()
                st.success(f"{len(yeni)} kelime kaydedildi.")
                _yeniden_egitim_notu()

    # --------------------------------------------------- korunan kelimeler
    with korunan_sekme:
        st.write(
            f"**Asla silinmeyen kelimeler.** {config.MIN_KELIME_UZUNLUGU} "
            "karakter kuralindan muaftirlar. Kisa teknik kisaltmalar "
            "(ag, yg, og, nh, tm) buraya girer."
        )
        mevcut = sorted(ortak.korunan_kelimeleri_oku())
        st.caption(f"Su an {len(mevcut)} kelime korunuyor.")

        metin = st.text_area(
            "Her satira bir kelime",
            value="\n".join(mevcut),
            height=220,
            key="korunan_metin",
        )
        if st.button("Korunan listesini kaydet", type="primary", key="korunan_kaydet"):
            yeni = {k.strip() for k in metin.splitlines() if k.strip()}
            ortak.korunan_kelimeleri_yaz(yeni)
            # Cakisma varsa elenen listesinden otomatik cikar
            elenen = ortak.elenen_kelimeleri_oku()
            cakisan = elenen & {ortak.tr_kucult(k) for k in yeni}
            if cakisan:
                ortak.elenen_kelimeleri_yaz(elenen - cakisan)
                st.info(
                    "Su kelimeler elenen listesinden otomatik cikarildi: "
                    + ", ".join(sorted(cakisan))
                )
            motor.kelime_listelerini_tazele()
            st.success(f"{len(yeni)} kelime kaydedildi.")
            _yeniden_egitim_notu()

    # -------------------------------------------------- yazim duzeltmeleri
    with yazim_sekme:
        st.write(
            "**Yanlis yazim → standart yazim.** Sahada sik yapilan yazim "
            "hatalarini tek forma indirger; bu, dagilmis sinyali toplar."
        )
        mevcut = ortak.yazim_duzeltmeleri_oku()
        st.caption(f"Su an {len(mevcut)} duzeltme tanimli.")

        satirlar = "\n".join(f"{y} = {d}" for y, d in sorted(mevcut.items()))
        metin = st.text_area(
            "Her satira bir kural:  yanlis = dogru",
            value=satirlar,
            height=220,
            key="yazim_metin",
        )
        if st.button("Duzeltmeleri kaydet", type="primary", key="yazim_kaydet"):
            yeni, hatali = {}, []
            for satir in metin.splitlines():
                if not satir.strip():
                    continue
                if "=" not in satir:
                    hatali.append(satir)
                    continue
                yanlis, dogru = satir.split("=", 1)
                if yanlis.strip() and dogru.strip():
                    yeni[yanlis.strip()] = dogru.strip()
                else:
                    hatali.append(satir)
            if hatali:
                st.error(
                    "Su satirlar 'yanlis = dogru' bicimine uymuyor: "
                    + " | ".join(hatali[:5])
                )
            else:
                ortak.yazim_duzeltmeleri_yaz(yeni)
                motor.kelime_listelerini_tazele()
                st.success(f"{len(yeni)} duzeltme kaydedildi.")
                _yeniden_egitim_notu()

    # ------------------------------------------------ canli deneme kutusu
    st.divider()
    st.write("**Temizlemeyi deneyin**")
    st.caption("Yeni listelerin bir cumleyi nasil degistirdigini aninda gorun.")
    deneme = st.text_input(
        "Deneme metni",
        value="5105TM belediye kablo hasari tamir edildi enerji verildi",
    )
    if deneme:
        temiz = ortak.metin_temizle(deneme)
        st.write("Temizlik sonrasi:")
        st.code(temiz or "(temizlik sonrasi bos kaldi)")

        motor_durumu = motor.motoru_yukle()
        if motor_durumu.duzeltici is not None:
            duzeltilmis, degisiklikler = motor_durumu.duzeltici.duzelt_metin(temiz)
            st.write("Yazim duzeltme sonrasi:")
            st.code(duzeltilmis or "(bos)")
            if degisiklikler:
                st.caption("Duzeltilenler: " + ", ".join(
                    f"{d['eski']} → {d['yeni']}" for d in degisiklikler))


def _yeniden_egitim_notu():
    egitim = {
        "fasttext": "python 09_fasttext_egit.py",
        "sgd": "python 03_model_egit.py",
    }.get(str(config.MOTOR_TURU).strip().lower(), "python 09_fasttext_egit.py")
    st.info(
        "Yeni listeler kaydedildi. Modelin bunlari kullanmasi icin terminalde:\n\n"
        f"```\npython 02_veri_hazirla.py\n{egitim}\n```"
    )


# ==========================================================================
# SEKME 3 — GERI BESLEME
# ==========================================================================
def sekme_geri_besleme():
    st.subheader("Sahadan gelen secimler")
    st.caption(
        "Calisanin kacinci oneriyi sectigi, modelin gercek saha "
        "performansinin en durust olcusudur - test setinden daha gercekci."
    )

    if not config.SECIM_GUNLUGU.exists():
        st.info(
            "Henuz kayit yok. Kod onerici sekmesinde bir oneri sectiginizde "
            "burada gorunmeye baslar."
        )
        return

    try:
        gunluk = pd.read_csv(config.SECIM_GUNLUGU)
    except (pd.errors.EmptyDataError, OSError):
        st.info("Gunluk dosyasi hazir ama henuz veri icermiyor.")
        return

    if gunluk.empty:
        st.info("Gunluk dosyasi bos.")
        return

    st.metric("Toplam kayit", f"{len(gunluk):,}")

    # Kacinci oneri seciliyor?
    if "secilen_sira" in gunluk.columns:
        sayim = gunluk["secilen_sira"].value_counts().sort_index()
        st.write("**Kacinci oneri seciliyor?**")
        st.caption("0 = listede yoktu, elle girildi (en degerli kayitlar)")
        st.bar_chart(sayim)

        ilk_oneri_orani = (gunluk["secilen_sira"] == 1).mean()
        listede_bulunma = (gunluk["secilen_sira"] > 0).mean()
        sutun1, sutun2 = st.columns(2)
        sutun1.metric("Ilk oneri kabul orani", f"%{100*ilk_oneri_orani:.1f}")
        sutun2.metric("Listede bulunma orani", f"%{100*listede_bulunma:.1f}")
        st.caption(
            "Listede bulunma orani, gercek saha Top-K dogrulugudur. "
            "Bu sayi zamanla duserse model yaslaniyor demektir "
            "(sebeke degisiyor, yeni ekipman geliyor, dil degisiyor)."
        )

    st.write("**Son 20 kayit**")
    st.dataframe(gunluk.tail(20), use_container_width=True)

    st.download_button(
        "Gunlugu indir (CSV)",
        data=gunluk.to_csv(index=False).encode("utf-8-sig"),
        file_name="secim_gunlugu.csv",
        mime="text/csv",
    )


# ==========================================================================
# ANA AKIS
# ==========================================================================
def main():
    st.title("Neden-Hasar Kod Onerici")

    # Model hazir mi? Hata mesaji SECILI MOTORA gore degisir - kullaniciya
    # calistirmasi gereken komutu dogru soylemek gerekir.
    try:
        modeli_hazirla()
    except ValueError as hata:            # tanimsiz MOTOR_TURU
        st.error(str(hata))
        st.stop()
    except (FileNotFoundError, NotImplementedError) as hata:
        hazirlik = {
            "fasttext": "python 09_fasttext_egit.py",
            "sgd": "python 03_model_egit.py",
        }.get(str(config.MOTOR_TURU).strip().lower(), "(motor hazir degil)")
        st.error(
            f"Secili motor: **{config.MOTOR_TURU}** — model yuklenemedi.\n\n"
            f"```\n{hata}\n```"
        )
        st.info(
            "Hatti bastan calistirmak icin:\n\n"
            "```\n"
            "python 01_katalog_hazirla.py\n"
            "python 02_veri_hazirla.py\n"
            f"{hazirlik}\n"
            "```\n"
            'Baska bir motora gecmek icin config.py icinde MOTOR_TURU '
            "ayarini degistirin."
        )
        st.stop()

    onerici, kelimeler, geri_besleme = st.tabs(
        ["Kod onerici", "Kelime yonetimi", "Geri besleme"]
    )
    with onerici:
        sekme_onerici()
    with kelimeler:
        sekme_kelimeler()
    with geri_besleme:
        sekme_geri_besleme()

    st.sidebar.header("Sistem")
    motor_ozeti = motor.motor_bilgisi()
    st.sidebar.write(f"Motor: **{motor_ozeti['ad']}**")
    st.sidebar.write(f"Ogrenilen cift: **{motor_ozeti['sinif_sayisi']}**")
    if "sozluk" in motor_ozeti:
        st.sidebar.write(f"Model sozlugu: **{motor_ozeti['sozluk']:,}** kelime")
    st.sidebar.caption(
        "Motoru degistirmek icin config.py icinde MOTOR_TURU ayarini "
        '"fasttext" (uretim) veya "sgd" (eski hat) yapin, sonra asagidaki '
        '"Modeli yeniden yukle" dugmesine basin. Model kendiliginden o '
        "surume gecer."
    )
    st.sidebar.write(f"Aday havuzu: **{len(neden_listesi_getir())}** Neden")
    st.sidebar.write(f"**{len(hasar_listesi_getir())}** Hasar")
    st.sidebar.write(f"Kesif orani: **%{100*config.KESIF_ORANI:.0f}**")

    kaynak_sayim = cift_kaynak_sayimi()
    if kaynak_sayim:
        st.sidebar.divider()
        st.sidebar.write("**Cift kaynagi**")
        st.sidebar.write(f"Resmi katalog: **{kaynak_sayim.get('KATALOG', 0)}**")
        st.sidebar.write(f"Gozlemlenen (※): **{kaynak_sayim.get('GOZLEMLENEN', 0)}**")
        st.sidebar.caption(
            "Gozlemlenen ciftler resmi katalogda yok ama sahada duzenli "
            "kullaniliyor. Kati katalog kisitina donmek icin config.py'de "
            "KATALOG_DISI_SATIRLARI_AT = True yapip 02 ve 03'u yeniden calistirin."
        )
    st.sidebar.caption(
        "Kesif orani, sistemin kendi onerilerini dogrulayan bir dongude "
        "sikismasini onler. Kapatmayin."
    )
    motor_durumu = motor.motoru_yukle()
    if motor_durumu.duzeltici is not None:
        ozet = motor_durumu.duzeltici.ozet()
        st.sidebar.divider()
        st.sidebar.write("**Yazim duzeltme**")
        st.sidebar.write(f"Sozluk: **{ozet['sozluk_boyutu']:,}** kelime")
        st.sidebar.caption(
            "Sozluk verinin kendisinden uretildi, TDK'dan degil - saha "
            "kisaltmalari (tee412, ybh, nt) bozulmasin diye."
        )

    if getattr(config, "SEMANTIK_KATMAN_AKTIF", False):
        st.sidebar.divider()
        st.sidebar.write("**BERTurk anlam katmani (2. katman)**")
        if motor_durumu.semantik is not None and motor_durumu.semantik.hazir:
            ozet = motor_durumu.semantik.ozet()
            st.sidebar.write(f"Mod: **{getattr(config, 'SEMANTIK_MOD', 'kaskad')}**")
            st.sidebar.write(f"Es anlamli kod: **{ozet.get('es_anlamli_kod', 0)}**")
            st.sidebar.caption(
                "Iki tetigi var: (1) birinci katmanin guveni dusukse, "
                "(2) cumlede birinci katmanin hic gormedigi kelimeler varsa "
                "- guven yuksek olsa bile. Ikincisi 'kablo calinmis' gibi "
                "vakalar icin: veride gecmeyen 'calinti' kelimesini "
                "katalogdaki HIRSIZLIK ile baglar.\n\n"
                "Eslesme zayifsa ayarlar/kod_aciklamalari.json icine es "
                "anlamli ekleyip `python 07_semantik_hazirla.py` calistirin."
            )
        else:
            st.sidebar.warning(
                "Katman acik ama hazir degil:\n\n"
                "```\npip install sentence-transformers\n"
                "python 07_semantik_hazirla.py\n```"
            )

    if st.sidebar.button("Modeli yeniden yukle"):
        st.cache_resource.clear()
        st.cache_data.clear()
        motor.motoru_yukle(zorla=True)
        yeniden_calistir()


if __name__ == "__main__":
    main()