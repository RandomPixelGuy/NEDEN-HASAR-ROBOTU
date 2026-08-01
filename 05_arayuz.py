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

    for aday in adaylar:
        simge, etiket = guc_rengi(aday["nisbi_guc"])
        kutu_sol, kutu_sag = st.columns([5, 1])

        with kutu_sol:
            secildi = st.button(
                f"{simge}  {aday['neden']}  →  {aday['hasar']}",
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
    with st.expander("Model ne gordu?"):
        st.write("Modele giden metin (temizlenmis hali):")
        st.code(bilgi["islenmis_metin"] or "(bos)")
        st.write(f"Degerlendirilen aday sayisi: **{bilgi['aday_havuzu']}**")
        st.caption(
            "Metinden silinen kelimeler 'Kelime yonetimi' sekmesinden "
            "duzenlenebilir. Bir kelimenin silinmemesi gerektigini "
            "dusunuyorsaniz orada korunan listesine ekleyin."
        )


@st.cache_data(show_spinner=False)
def siparis_tipleri_getir():
    try:
        kisit = ortak.nesne_yukle(config.KATALOG_CIKTI)
        return sorted(kisit.get("tipe_gore_ciftler", {}).keys())
    except FileNotFoundError:
        return []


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
        st.code(ortak.metin_temizle(deneme) or "(temizlik sonrasi bos kaldi)")


def _yeniden_egitim_notu():
    st.info(
        "Yeni listeler kaydedildi. Modelin bunlari kullanmasi icin terminalde:\n\n"
        "```\npython 02_veri_hazirla.py\npython 03_model_egit.py\n```"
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

    # Model hazir mi?
    try:
        modeli_hazirla()
    except FileNotFoundError:
        st.error(
            "Model bulunamadi. Once asagidaki adimlari sirayla calistirin:\n\n"
            "```\n"
            "python 01_katalog_hazirla.py\n"
            "python 02_veri_hazirla.py\n"
            "python 03_model_egit.py\n"
            "```"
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
    st.sidebar.write(f"Aday havuzu: **{len(neden_listesi_getir())}** Neden")
    st.sidebar.write(f"**{len(hasar_listesi_getir())}** Hasar")
    st.sidebar.write(f"Kesif orani: **%{100*config.KESIF_ORANI:.0f}**")
    st.sidebar.caption(
        "Kesif orani, sistemin kendi onerilerini dogrulayan bir dongude "
        "sikismasini onler. Kapatmayin."
    )
    if st.sidebar.button("Modeli yeniden yukle"):
        st.cache_resource.clear()
        st.cache_data.clear()
        motor.motoru_yukle(zorla=True)
        yeniden_calistir()


if __name__ == "__main__":
    main()
