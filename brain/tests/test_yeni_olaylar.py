# Sözleşme 0.2 (8 Aralık) ile gelen 19 yeni olayın davranış testleri.
# Çalıştırma (repo kökünden):  python -m pytest brain/tests/test_yeni_olaylar.py

from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from brain.ayarlar import VARSAYILAN, Ayarlar
from brain.davranis import DINLENME, ILGILENME, KOSE, KUSME, UYKU, DavranisBeyni
from contracts import OBJECT_EVENTS, BrainContext, EventType, clip_id

T0 = datetime(2026, 12, 9, 12, 0, 0)
YENI_OLAYLAR = [
    "hand_near", "face_covered", "face_uncovered", "head_down_long", "answer_yes", "answer_no",
    "room_dark", "room_bright", "second_face_appeared", "second_face_gone", "hand_wave", "thumbs_up",
    "middle_finger", "stop", "shush", "salute", "object_appeared", "object_gone", "object_shown",
]


# Verilen saniyede bir B1 kurar. olaylar: [(olay_adı, kaç_sn_önce), ...] ya da (ad, sn_önce, label)
def b1(sn, olaylar=(), masada=30):
    liste = []
    for o in olaylar:
        olay = {"event": o[0], "ago_s": o[1]}
        if len(o) > 2:
            olay["label"] = o[2]
        elif o[0] in OBJECT_EVENTS:
            olay["label"] = "cup"
        liste.append(olay)
    return BrainContext.model_validate({
        "now": (T0 + timedelta(seconds=sn)).isoformat(),
        "current_mood": {"emotion": "idle", "intensity": 0.3},
        "session": {"user_present_minutes": masada, "last_break_minutes_ago": masada},
        "recent_events": liste,
    })


# Rastgelelik kapalı ayarlar: "bazen tepki verme" olmasın ki testler kesin sonuç versin.
def kesin(**degisiklik):
    return replace(VARSAYILAN, sessiz_taban_olasilik=0.0, sessiz_alisma_katsayisi=0.0, **degisiklik)


def beyin():
    return DavranisBeyni(kesin(), tohum=1)


# Beyni sn aralığında saniye saniye tikletir, (saniye, karar) çiftlerini döner.
def tiklet(b, bas, son):
    sonuc = []
    for sn in range(bas, son + 1):
        k = b.isle(b1(sn), tik=True)
        if k is not None:
            sonuc.append((sn, k))
    return sonuc


# ---------------------------------------------------------------- ayar dosyası

def test_19_olay_sozlesmede_ve_hepsinin_tepkisi_var():
    assert len(YENI_OLAYLAR) == 19
    for ad in YENI_OLAYLAR:
        EventType(ad)  # sözleşmede yoksa hata verir
        assert ad in VARSAYILAN.tepkiler or ad in ("face_covered", "face_uncovered"), ad


def test_ayarlardaki_klip_adlari_motion_clips_icinde_var():
    klasor = Path(__file__).resolve().parents[2] / "motion" / "clips"
    var_olanlar = {clip_id(y.stem) for y in klasor.glob("*.json")}
    ay = VARSAYILAN
    tepkiler = [*ay.tepkiler.values(), *ay.esya_tepkileri.values(), *ay.uzuntu, *ay.karsilama.values(),
                ay.barisma_tepkisi, ay.kusme_bitis_tepkisi, ay.saklambac_kapandi, ay.saklambac_ce,
                ay.saklambac_cosku, ay.saklambac_uzun, ay.karanlikta_uyanma, ay.kose_cikis_tepkisi,
                ay.sikilma_tepkisi, ay.uyku_tepkisi]
    for t in tepkiler:
        assert t.klip is None or clip_id(t.klip) in var_olanlar, t  # router da clip_id ile arar


def test_esya_tepkileri_sozlesmedeki_esyalar():
    from contracts import ObjectLabel
    for label in VARSAYILAN.esya_tepkileri:
        ObjectLabel(label)


@pytest.mark.parametrize("ad", [a for a in YENI_OLAYLAR if a != "face_uncovered"])
def test_her_yeni_olaya_sozlesmeye_uyan_tepki(ad):
    k = beyin().isle(b1(0, [(ad, 0)]))
    assert k is not None and 0 < k.intensity <= 1


def test_hizli_ayarlar_gecerli():
    ay = Ayarlar.hizli()
    assert ay.kusme_s < VARSAYILAN.kusme_s and ay.karanlik_uyku_s < VARSAYILAN.karanlik_uyku_s


# ---------------------------------------------------------------- örnek tepkiler

def test_el_sallayinca_mutlu_ve_ilgilenir():
    b = beyin()
    k = b.isle(b1(0, [("hand_wave", 0)]))
    assert k.emotion == "happy" and b.durum.basamak == ILGILENME


def test_ikinci_kisi_gelince_merakli():
    assert beyin().isle(b1(0, [("second_face_appeared", 0)])).emotion == "curious"


def test_oyun_topu_gosterince_oyunbaz_bilinmeyen_esyada_merakli():
    assert beyin().isle(b1(0, [("object_shown", 0, "sports ball")])).emotion == "playful"
    assert beyin().isle(b1(0, [("object_shown", 0, "laptop")])).emotion == "curious"


def test_ayni_anda_iki_farkli_esya_iki_olaydir():
    b = beyin()
    b.isle(b1(0, [("object_appeared", 0, "cup"), ("object_appeared", 0, "book")]))
    assert {a for a, _ in b.durum.gorulen} == {"object_appeared:cup", "object_appeared:book"}


def test_esyaya_alisma_esya_bazinda():
    b = beyin()
    # Her eşya ayrı sayılır: dördüncü farklı eşya da tam şiddetle karşılanır.
    for sn, label in enumerate(["cup", "book", "bowl", "laptop"]):
        k = b.isle(b1(sn * 10, [("object_shown", 0, label)]))
    assert k.intensity >= VARSAYILAN.tepkiler["object_shown"].siddet
    assert "object_shown:cup" in b.durum.alisma and "object_shown" not in b.durum.alisma


# ---------------------------------------------------------------- oda ışığı

def test_oda_kararinca_uykulu_ve_uyku_cabuk_gelir():
    b = beyin()
    assert b.isle(b1(0, [("room_dark", 0)])).emotion == "sleepy"
    gelenler = tiklet(b, 1, int(VARSAYILAN.karanlik_uyku_s) + 1)
    assert b.durum.basamak == UYKU
    assert gelenler[-1][1].reason.startswith("Oda karanlık")


def test_uyurken_isik_acilirsa_irkilerek_uyanir():
    b = beyin()
    b.isle(b1(0, [("room_dark", 0)]))
    tiklet(b, 1, 70)
    assert b.durum.basamak == UYKU
    k = b.isle(b1(71, [("room_bright", 0)]))
    assert k.emotion == "startled" and k.clip == "irkilerek_uyanma"
    assert b.durum.oda_karanlik is False


def test_uyumuyorken_isik_acilirsa_sadece_merak():
    assert beyin().isle(b1(0, [("room_bright", 0)])).emotion == "curious"


# ---------------------------------------------------------------- küsme

def test_orta_parmakta_kusup_koseye_cekilir():
    b = beyin()
    k = b.isle(b1(0, [("middle_finger", 0)]))
    assert k.emotion == "sad"
    assert b.durum.basamak == KOSE and b.durum.kose_sebebi == KUSME


def test_kus_kedi_bakisi_ve_hemen_barismayi_umursamaz():
    b = beyin()
    b.isle(b1(0, [("middle_finger", 0)]))
    assert b.isle(b1(5, [("looking_at_robot_long", 0)])) is None
    assert b.isle(b1(8, [("hand_wave", 0)])) is None  # kusme_en_az_s (15 sn) dolmadı
    assert b.durum.basamak == KOSE


def test_kus_kedi_el_sallayinca_barisir():
    b = beyin()
    b.isle(b1(0, [("middle_finger", 0)]))
    k = b.isle(b1(30, [("hand_wave", 0)]))
    assert k.clip == "tsundere" and b.durum.basamak == ILGILENME


def test_kusluk_suresi_dolunca_kendiliginden_cikar():
    b = beyin()
    b.isle(b1(0, [("middle_finger", 0)]))
    gelenler = tiklet(b, 1, int(VARSAYILAN.kusme_s) + 1)
    assert len(gelenler) == 1 and "Küslüğü geçti" in gelenler[0][1].reason
    assert b.durum.basamak == DINLENME


def test_orta_parmak_her_seferinde_kusturur_alisma_yok():
    ay = replace(VARSAYILAN, sessiz_taban_olasilik=1.0, sessiz_en_fazla=1.0)  # normalde hep sessiz kalırdı
    b = DavranisBeyni(ay, tohum=1)
    for sn in (0, 400, 800):
        assert b.isle(b1(sn, [("middle_finger", 0)])) is not None
        assert b.durum.basamak == KOSE
        b.isle(b1(sn + 300, [("user_left", 0)]))  # köşeden çıksın


# ---------------------------------------------------------------- saklambaç

def test_saklambac_kapaninca_merak_acilinca_ce():
    b = beyin()
    assert b.isle(b1(0, [("face_covered", 0)])).emotion == "curious"
    k = b.isle(b1(3, [("face_uncovered", 0)]))
    assert k.emotion == "playful" and "1. tur" in k.reason


def test_saklambac_turlar_arttikca_cosar():
    b = beyin()
    kararlar = []
    for tur in range(4):
        sn = tur * 8
        b.isle(b1(sn, [("face_covered", 0)]))
        kararlar.append(b.isle(b1(sn + 3, [("face_uncovered", 0)])))
    assert [k.emotion for k in kararlar] == ["playful", "playful", "happy", "happy"]
    assert kararlar[1].intensity > kararlar[0].intensity
    assert "4. tur" in kararlar[3].reason


def test_saklambac_uzun_saklaninca_oyun_sayilmaz():
    b = beyin()
    b.isle(b1(0, [("face_covered", 0)]))
    k = b.isle(b1(VARSAYILAN.saklambac_en_uzun_s + 5, [("face_uncovered", 0)]))
    assert k.emotion == "curious" and b.durum.saklambac.tur == 0


def test_saklambac_turlar_arasi_uzun_olursa_sayac_sifirlanir():
    b = beyin()
    b.isle(b1(0, [("face_covered", 0)]))
    b.isle(b1(2, [("face_uncovered", 0)]))
    b.isle(b1(100, [("face_covered", 0)]))
    k = b.isle(b1(102, [("face_uncovered", 0)]))
    assert "1. tur" in k.reason


def test_saklambac_hic_sessiz_kalmaz():
    # Alışma en yüksekken bile, tur sınırına kadar her tura tepki verir.
    ay = replace(VARSAYILAN, sessiz_taban_olasilik=1.0, sessiz_en_fazla=1.0)
    b = DavranisBeyni(ay, tohum=1)
    for sn in range(0, 6 * ay.saklambac_alisma.en_fazla_tur, 6):
        assert b.isle(b1(sn, [("face_covered", 0)])) is not None
        assert b.isle(b1(sn + 2, [("face_uncovered", 0)])) is not None


def test_saklambac_5_turdan_sonra_tepki_azalir():
    b = beyin()
    siddetler = []
    for i in range(VARSAYILAN.saklambac_alisma.en_fazla_tur):
        b.isle(b1(i * 6, [("face_covered", 0)]))
        siddetler.append(b.isle(b1(i * 6 + 2, [("face_uncovered", 0)])).intensity)
    azalma = VARSAYILAN.saklambac_alisma.azalma_turu
    yorgun = siddetler[azalma - 1:]  # 5. turdan 10. tura
    assert all(a > s for a, s in zip(yorgun, yorgun[1:])), siddetler  # her tur bir öncekinden az
    assert siddetler[-1] < 0.3  # 10. turda tepki çok kısık


def test_saklambac_belli_turdan_sonra_sikilir():
    b = beyin()
    sinir = VARSAYILAN.saklambac_alisma.en_fazla_tur
    for i in range(sinir):
        assert b.isle(b1(i * 6, [("face_covered", 0)])) is not None
        assert b.isle(b1(i * 6 + 2, [("face_uncovered", 0)])) is not None
    # Sınırdan sonra: ne kapatmaya ne açmaya tepki
    for i in range(sinir, sinir + 3):
        assert b.isle(b1(i * 6, [("face_covered", 0)])) is None
        assert b.isle(b1(i * 6 + 2, [("face_uncovered", 0)])) is None


def test_saklambac_ara_verince_yeniden_baslar():
    b = beyin()
    sinir = VARSAYILAN.saklambac_alisma.en_fazla_tur
    for i in range(sinir + 2):
        b.isle(b1(i * 6, [("face_covered", 0)]))
        b.isle(b1(i * 6 + 2, [("face_uncovered", 0)]))
    sonra = (sinir + 2) * 6 + 60  # 30 sn'den uzun ara
    assert b.isle(b1(sonra, [("face_covered", 0)])) is not None
    k = b.isle(b1(sonra + 2, [("face_uncovered", 0)]))
    assert "1. tur" in k.reason


# ---------------------------------------------------------------- dur / şşş

@pytest.mark.parametrize("ad, ayar", [("stop", "dur_sessizlik_s"), ("shush", "sus_sessizlik_s")])
def test_dur_ve_sus_kendi_eylemlerini_susturur(ad, ayar):
    b = beyin()
    b.isle(b1(0, [(ad, 0)]))
    sure = int(getattr(VARSAYILAN, ayar))
    assert tiklet(b, 1, sure - 1) == []
    assert b.durum.sessizlik_bitis == pytest.approx((T0 + timedelta(seconds=sure)).timestamp())


# ---------------------------------------------------------------- Tuğra'nın 7 klibi (Ferhat, 10 Ara)

def _saklambac_turu(tur):
    # tur. "ce-ee"nin kararını döner (turlar 5 sn arayla)
    b = beyin()
    for i in range(tur):
        b.isle(b1(i * 5, [("face_covered", 0)]))
        k = b.isle(b1(i * 5 + 2, [("face_uncovered", 0)]))
    return k


def _uzuntu_son_adimi():
    # Üzüntü merdiveninin 3. adımı: köşeye çekilme
    b = beyin()
    for sn in (0, 30, 60):
        k = b.isle(b1(sn, [("sad", 0)]))
    return k


@pytest.mark.parametrize("ad, karar, klip", [
    ("kızgın kullanıcı", lambda: beyin().isle(b1(0, [("angry", 0)])), "koseye_cekilme"),
    ("üzüntü merdiveni son adım", _uzuntu_son_adimi, "koseye_cekilme"),
    ("orta parmak", lambda: beyin().isle(b1(0, [("middle_finger", 0)])), "orta_parmaga_kusup_arkasini_donme"),
    ("el sallama", lambda: beyin().isle(b1(0, [("hand_wave", 0)])), "el_sallamaya_karsilik_selam"),
    ("asker selamı", lambda: beyin().isle(b1(0, [("salute", 0)])), "asker_selamina_karsilik_selam"),
    ("oyun kolu", lambda: beyin().isle(b1(0, [("object_shown", 0, "game controller")])), "oyun_koluna_heyecanla_bakma"),
    ("saklambaç 1. tur", lambda: _saklambac_turu(1), "saklambacta_ce_ee"),
    ("saklambaç 4. tur (coşku)", lambda: _saklambac_turu(4), "saklambacta_ce_ee"),
    ("şşş", lambda: beyin().isle(b1(0, [("shush", 0)])), "sss_e_kulak_indirip_susma"),
])
def test_tugranin_klipleri_dogru_olaya_bagli(ad, karar, klip):
    k = karar()
    assert k is not None and k.clip == klip, ad


def test_kizgin_kullanicida_kedi_urkmez_sakin_ve_kisik():
    k = beyin().isle(b1(0, [("angry", 0)]))
    assert k.emotion == "idle" and k.intensity <= 0.4