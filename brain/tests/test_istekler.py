# İstek testleri: ihtiyaç düşünce kedi ister, ısrar etmez, uyurken ve küsken istemez.
# Çalıştırma (repo kökünden):  python -m pytest brain/tests/test_istekler.py

from brain import davranis
from brain.ayarlar import VARSAYILAN
from brain.davranis import DavranisBeyni
from brain.hafiza import BellekKapi
from brain.istekler import IHTIYACLAR, istek_sec
from brain.tests.test_davranis import b1, kesin

TAMAM = dict.fromkeys(IHTIYACLAR, 1.0)


# Tüm ihtiyaçlar tamamken sadece verilenleri değiştirir.
def ihtiyac(**degisen):
    return {**TAMAM, **degisen}


def test_her_ihtiyacin_klibi_var():
    beklenen = {
        "tokluk": "mama_isteme",
        "su": "su_isteme",
        "eglence": "oyun_isteme",
        "bakim": "oksanma_isteme",
        "enerji": "uyku_geldi",
        "tuvalet": "kum_kirli",
    }
    for ad, klip in beklenen.items():
        k = istek_sec(ihtiyac(**{ad: 0.1}), 0.0, {}, VARSAYILAN)
        assert k.clip == klip and ad in k.reason


def test_ihtiyaclar_tamamsa_istek_yok():
    assert istek_sec(TAMAM, 0.0, {}, VARSAYILAN) is None
    assert istek_sec(ihtiyac(tokluk=0.3), 0.0, {}, VARSAYILAN) is None  # eşikte: henüz istemez


def test_en_dusuk_ihtiyac_istenir():
    k = istek_sec(ihtiyac(tokluk=0.2, su=0.05), 0.0, {}, VARSAYILAN)
    assert k.clip == "su_isteme"


def test_esitlikte_sira_gecerli():
    k = istek_sec(ihtiyac(eglence=0.1, tokluk=0.1), 0.0, {}, VARSAYILAN)
    assert k.clip == "mama_isteme"


def test_ayni_istek_isrars_tekrarlanmaz_digeri_gelir():
    son = {}
    assert istek_sec(ihtiyac(tokluk=0.1, su=0.2), 0.0, son, VARSAYILAN).clip == "mama_isteme"
    # 1 dk sonra mama yine istenmez, sıradaki düşük ihtiyaç (su) istenir
    assert istek_sec(ihtiyac(tokluk=0.1, su=0.2), 60.0, son, VARSAYILAN).clip == "su_isteme"
    assert istek_sec(ihtiyac(tokluk=0.1, su=0.2), 120.0, son, VARSAYILAN) is None
    # 5 dk dolunca mama yeniden istenir
    assert istek_sec(ihtiyac(tokluk=0.1, su=0.2), 301.0, son, VARSAYILAN).clip == "mama_isteme"


def test_bozuk_veri_istek_dogurmaz():
    assert istek_sec({"tokluk": "aç", "su": -1, "bilinmeyen": 0.0, "eglence": True}, 0.0, {}, VARSAYILAN) is None


def test_uyurken_ve_kusken_istemez():
    assert istek_sec(ihtiyac(tokluk=0.0), 0.0, {}, VARSAYILAN, uyuyor=True) is None
    assert istek_sec(ihtiyac(tokluk=0.0), 0.0, {}, VARSAYILAN, kus=True) is None


def test_beyinle_kusken_istemez_kusluk_gecince_ister():
    beyin = DavranisBeyni(kesin(), tohum=1, kapi=BellekKapi())
    beyin.isle(b1(0, [("middle_finger", 0)]))
    t0 = b1(0).now.timestamp()
    assert beyin.istek(ihtiyac(tokluk=0.1), t0 + 5) is None
    beyin.isle(b1(200), tik=True)  # küslük 3 dk'da geçer
    assert beyin.istek(ihtiyac(tokluk=0.1), t0 + 200).clip == "mama_isteme"


def test_istek_exp_vermez_ve_bag_bozulmaz():
    beyin = DavranisBeyni(kesin(), tohum=1, kapi=BellekKapi())
    exp = beyin.defter.exp
    beyin.istek(ihtiyac(tokluk=0.0, su=0.0, eglence=0.0), 0.0)
    assert beyin.defter.exp == exp


def test_modul_fonksiyonu_cokmez():
    davranis.sifirla(kesin(), tohum=1)
    assert davranis.istek(ihtiyac(su=0.1), 0.0).clip == "su_isteme"
    assert davranis.istek(None, 0.0) is None  # bozuk girdi: hata yok
