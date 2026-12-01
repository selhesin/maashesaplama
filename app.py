from datetime import date, timedelta
import xml.etree.ElementTree as ET
import pandas as pd
import requests
import streamlit as st

st.set_page_config(page_title="Finansal Modelleme - Kur & Bordro", layout="wide")
st.title("Finansal Modelleme Modulu (TCMB Kur & Bordro)")

AYLAR = [
    "Ocak", "Subat", "Mart", "Nisan", "Mayis", "Haziran",
    "Temmuz", "Agustos", "Eylul", "Ekim", "Kasim", "Aralik"
]


@st.cache_data(ttl=3600)
def tcmb_kur_getir(hedef_tarih: date):
    headers = {"User-Agent": "Mozilla/5.0"}
    for gun_farki in range(10):
        tarih = hedef_tarih - timedelta(days=gun_farki)
        if tarih == date.today():
            url = "https://www.tcmb.gov.tr/kurlar/today.xml"
        else:
            url = f"https://www.tcmb.gov.tr/kurlar/{tarih.strftime('%Y%m')}/{tarih.strftime('%d%m%Y')}.xml"

        try:
            r = requests.get(url, headers=headers, timeout=8)
            if r.status_code == 200 and r.content:
                root = ET.fromstring(r.content)
                kurlar = {"baz_tarih": tarih}
                for cur in root.findall("Currency"):
                    kod = cur.attrib.get("CurrencyCode")
                    if kod in ("USD", "EUR"):
                        kurlar[kod] = {
                            "Doviz Alis": float((cur.findtext("ForexBuying") or "0").replace(",", ".")),
                            "Doviz Satis": float((cur.findtext("ForexSelling") or "0").replace(",", ".")),
                            "Efektif Alis": float((cur.findtext("BanknoteBuying") or "0").replace(",", ".")),
                            "Efektif Satis": float((cur.findtext("BanknoteSelling") or "0").replace(",", ".")),
                        }
                if "USD" in kurlar and "EUR" in kurlar:
                    return kurlar
        except Exception:
            continue
    return None


def gelir_vergisi_2026(matrah: float) -> float:
    dilimler = [
        (190000.0, 0.15),
        (210000.0, 0.20),
        (1100000.0, 0.27),
        (3800000.0, 0.35),
    ]
    vergi = 0.0
    kalan = max(0.0, matrah)
    for limit, oran in dilimler:
        dilim_tutar = min(kalan, limit)
        vergi += dilim_tutar * oran
        kalan -= dilim_tutar
        if kalan <= 0:
            break
    if kalan > 0:
        vergi += kalan * 0.40
    return vergi


def brutten_nete(
    brut: float,
    kumulatif_onceki: float = 0.0,
    sgk_isveren_oran: float = 0.1975,
    gv_istisna: float = 4211.33,
    dv_istisna: float = 250.70,
    sgk_tavan: float = 297270.0,
) -> dict:
    sgk_matrah = min(max(0.0, brut), sgk_tavan)
    sgk_isci = sgk_matrah * 0.14
    issizlik_isci = sgk_matrah * 0.01

    gv_matrah = max(0.0, brut - sgk_isci - issizlik_isci)
    kumulatif_yeni = kumulatif_onceki + gv_matrah

    hesaplanan_gv = max(
        0.0,
        gelir_vergisi_2026(kumulatif_yeni) - gelir_vergisi_2026(kumulatif_onceki)
    )
    odenecek_gv = max(0.0, hesaplanan_gv - gv_istisna)

    hesaplanan_dv = brut * 0.00759
    odenecek_dv = max(0.0, hesaplanan_dv - dv_istisna)

    toplam_kesinti = sgk_isci + issizlik_isci + odenecek_gv + odenecek_dv
    net_maas = brut - toplam_kesinti

    sgk_isveren = sgk_matrah * sgk_isveren_oran
    issizlik_isveren = sgk_matrah * 0.02
    isveren_maliyeti = brut + sgk_isveren + issizlik_isveren

    return {
        "brut": brut,
        "sgk_isci": sgk_isci,
        "issizlik_isci": issizlik_isci,
        "gv_matrah": gv_matrah,
        "kumulatif_yeni": kumulatif_yeni,
        "odenecek_gv": odenecek_gv,
        "odenecek_dv": odenecek_dv,
        "toplam_kesinti": toplam_kesinti,
        "net_maas": net_maas,
        "isveren_maliyeti": isveren_maliyeti,
    }


def netten_brute(
    hedef_net: float,
    kumulatif_onceki: float = 0.0,
    sgk_isveren_oran: float = 0.1975,
    gv_istisna: float = 4211.33,
    dv_istisna: float = 250.70,
    sgk_tavan: float = 297270.0,
) -> dict:
    alt = 1000.0
    ust = 3000000.0

    for _ in range(80):
        orta = (alt + ust) / 2.0
        sonuc = brutten_nete(
            brut=orta,
            kumulatif_onceki=kumulatif_onceki,
            sgk_isveren_oran=sgk_isveren_oran,
            gv_istisna=gv_istisna,
            dv_istisna=dv_istisna,
            sgk_tavan=sgk_tavan,
        )
        if sonuc["net_maas"] < hedef_net:
            alt = orta
        else:
            ust = orta
        if abs(ust - alt) < 0.001:
            break

    final_brut = round((alt + ust) / 2.0, 2)
    return brutten_nete(
        brut=final_brut,
        kumulatif_onceki=kumulatif_onceki,
        sgk_isveren_oran=sgk_isveren_oran,
        gv_istisna=gv_istisna,
        dv_istisna=dv_istisna,
        sgk_tavan=sgk_tavan,
    )


sekme_kur, sekme_bordro = st.tabs(["TCMB Kur Cevirici", "Bordro (Brut <-> Net)"])

with sekme_kur:
    st.subheader("TCMB USD / EUR Tarihsel ve Guncel Kur Karsiligi")
    c1, c2 = st.columns(2)
    with c1:
        secilen_tarih = st.date_input(
            "Islem Tarihi",
            value=date.today(),
            min_value=date.today() - timedelta(days=730),
            max_value=date.today(),
        )
        doviz = st.selectbox("Doviz Cinsi", ["USD", "EUR"])
    with c2:
        kur_tipi = st.selectbox(
            "TCMB Kur Tipi",
            ["Doviz Alis", "Doviz Satis", "Efektif Alis", "Efektif Satis"],
        )
        yon_kur = st.selectbox("Hesaplama Yonu", ["Doviz -> TL", "TL -> Doviz"])

    tutar_kur = st.number_input("Tutar", min_value=0.0, value=1000.0, step=50.0, format="%.2f", key="tutar_kur")
    veri = tcmb_kur_getir(secilen_tarih)

    if veri and doviz in veri:
        kur = veri[doviz][kur_tipi]
        baz_tarih = veri["baz_tarih"]
        if baz_tarih != secilen_tarih:
            st.caption(f"Not: {secilen_tarih.strftime('%d.%m.%Y')} tatil/hafta sonu oldugu icin {baz_tarih.strftime('%d.%m.%Y')} kuru kullanildi.")

        m1, m2 = st.columns(2)
        m1.metric(f"TCMB {doviz} ({kur_tipi})", f"{kur:,.4f} TL")
        if kur > 0:
            if yon_kur == "Doviz -> TL":
                m2.metric("TL Karsiligi", f"{(tutar_kur * kur):,.2f} TL")
            else:
                m2.metric(f"{doviz} Karsiligi", f"{(tutar_kur / kur):,.2f} {doviz}")
    else:
        st.warning("TCMB kur verisine ulasilamadi.")

with sekme_bordro:
    st.subheader("Bordro ve Isveren Maliyeti Hesaplayici")
    with st.sidebar:
        st.header("Bordro Parametreleri")
        yon_bordro = st.radio("Bordro Hesaplama Yonu", ["Brutten Nete", "Netten Brute"])
        baslangic_ayi = st.selectbox("Baslangic Ayi", AYLAR, index=0)
        kumulatif_baslangic = st.number_input(
            "Devreden Kumulatif GV Matrahi (TL)",
            min_value=0.0,
            value=0.0,
            step=10000.0,
        )
        sgk_isveren_oran = st.selectbox("SGK Isveren Payi Orani", [0.1675, 0.1975, 0.2175], index=1)
        sgk_tavan = st.number_input("SGK Tavani (TL)", min_value=33030.0, value=297270.0, step=1000.0)
        gv_istisna = st.number_input("Aylik Asgari Ucret GV Istisnasi (TL)", min_value=0.0, value=4211.33, step=50.0)
        dv_istisna = st.number_input("Aylik Asgari Ucret DV Istisnasi (TL)", min_value=0.0, value=250.70, step=10.0)

    b1, b2, b3 = st.columns(3)
    with b1:
        tutar_bordro = st.number_input(
            "Hedef Net Ucret (TL)" if yon_bordro == "Netten Brute" else "Aylik Brut Ucret (TL)",
            min_value=1000.0,
            value=55000.0 if yon_bordro == "Netten Brute" else 70000.0,
            step=1000.0,
            key="tutar_bordro",
        )
    with b2:
        zam_orani = st.number_input("Yil Ici Ara Zam Orani (%)", min_value=0.0, value=0.0, step=5.0)
    with b3:
        zam_ayi = st.selectbox("Zam Uygulanacak Ay", ["Yok"] + AYLAR, index=0)

    satirlar = []
    kumulatif_gv = kumulatif_baslangic
    aktif_tutar = tutar_bordro
    zam_uygulandi = False
    baslangic_idx = AYLAR.index(baslangic_ayi)

    for ay in AYLAR[baslangic_idx:]:
        if zam_ayi == ay and not zam_uygulandi and zam_orani > 0:
            aktif_tutar = aktif_tutar * (1.0 + zam_orani / 100.0)
            zam_uygulandi = True

        if yon_bordro == "Netten Brute":
            hesap = netten_brute(
                hedef_net=aktif_tutar,
                kumulatif_onceki=kumulatif_gv,
                sgk_isveren_oran=sgk_isveren_oran,
                gv_istisna=gv_istisna,
                dv_istisna=dv_istisna,
                sgk_tavan=sgk_tavan,
            )
        else:
            hesap = brutten_nete(
                brut=aktif_tutar,
                kumulatif_onceki=kumulatif_gv,
                sgk_isveren_oran=sgk_isveren_oran,
                gv_istisna=gv_istisna,
                dv_istisna=dv_istisna,
                sgk_tavan=sgk_tavan,
            )

        kumulatif_gv = hesap["kumulatif_yeni"]
        satirlar.append({
            "Ay": ay,
            "Brut (TL)": round(hesap["brut"], 2),
            "SGK Isci (TL)": round(-hesap["sgk_isci"], 2),
            "Issizlik Isci (TL)": round(-hesap["issizlik_isci"], 2),
            "Aylik GV Matrahi (TL)": round(hesap["gv_matrah"], 2),
            "Kumulatif GV Matrahi (TL)": round(hesap["kumulatif_yeni"], 2),
            "Odenecek GV (TL)": round(-hesap["odenecek_gv"], 2),
            "Odenecek DV (TL)": round(-hesap["odenecek_dv"], 2),
            "Net Maas (TL)": round(hesap["net_maas"], 2),
            "Isveren Maliyeti (TL)": round(hesap["isveren_maliyeti"], 2),
        })

    df_bordro = pd.DataFrame(satirlar)
    ilk_ay = df_bordro.iloc[0]

    k1, k2, k3, k4 = st.columns(4)
    k1.metric(f"{ilk_ay['Ay']} Brut", f"{ilk_ay['Brut (TL)']:,.2f} TL")
    k2.metric(f"{ilk_ay['Ay']} Net", f"{ilk_ay['Net Maas (TL)']:,.2f} TL")
    k3.metric(f"{ilk_ay['Ay']} Isveren Maliyeti", f"{ilk_ay['Isveren Maliyeti (TL)']:,.2f} TL")
    k4.metric("Donem Toplam Isveren Maliyeti", f"{df_bordro['Isveren Maliyeti (TL)'].sum():,.2f} TL")

    st.dataframe(df_bordro, use_container_width=True, hide_index=True)
