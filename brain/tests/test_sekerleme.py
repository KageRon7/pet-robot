# Şekerleme testleri: kullanıcı masadayken kedi arada uyur, uyurken EXP kazanılmaz.
# Çalıştırma (repo kökünden):  python -m pytest brain/tests/test_sekerleme.py

import pytest

from brain.ayarlar import VARSAYILAN
from brain.davranis import DINLENME, UYKU, DavranisBeyni
from brain.hafiza import BellekKapi, Defter
from brain.tests.test_davranis import b1, kesin
from brain.uyku_karakteri import karakter_adi, profil, uykuculugu_guncelle


# Uyku ve sıkılma araya girmesin diye uzun tutulmuş, şekerlemesi kısa ve kesin ayarlar.
def ayar(**degisiklik):
    temel = {
        "uyku_s": 10_000.0,
        "sekerleme_aralik_s": (600.0, 600.0),  # 10 dk uyanık kalınca şekerleme
        "sekerleme_en_az_s": 120.0,
        "sekerleme_en_cok_s": 1000.0,
        "ilgi_isteme_aralik_s": (50_000.0, 50_000.0),
        "kendi_eylem_aralik_s": (50_000.0, 50_000.0),
        "uykuculuk_adim": 0.0,  # karakter kaymasın: süreler kesin olsun (karakter testleri aşağıda)
    }
    temel.update(degisiklik)
    return kesin(**temel)


# Beyni bas..son arasında saniye saniye tikletir; şekerleme kararı geldiği saniyeyi döner.
def sekerlemeye_kadar(beyin, bas=0, son=2000):
    for sn in range(bas, son):
        k = beyin.isle(b1(sn), tik=True)
        if k is not None and k.reason.startswith("Şekerleme:"):
            return sn, k
    return None, None


def test_masadayken_uyanik_kalinca_sekerleme_baslar():
    beyin = DavranisBeyni(ayar(), tohum=1, kapi=BellekKapi())
    sn, k = sekerlemeye_kadar(beyin)
    assert sn is not None and 595 <= sn <= 605
    assert k.emotion == "sleepy" and k.clip == "derin_uyku"
    assert beyin.durum.basamak == UYKU and beyin.durum.sekerleme


def test_uyku_suresi_uyanik_surenin_yarisi_yani_ucte_bir():
    beyin = DavranisBeyni(ayar(), tohum=1, kapi=BellekKapi())
    sn, k = sekerlemeye_kadar(beyin)
    # ~600 sn uyanık → ~300 sn uyku: toplamın üçte biri
    assert 290 <= k.duration_s <= 310
    assert abs(k.duration_s / (sn + k.duration_s) - 1 / 3) < 0.02


def test_en_az_ve_en_cok_sure():
    beyin = DavranisBeyni(ayar(sekerleme_en_az_s=500.0), tohum=1, kapi=BellekKapi())
    _, k = sekerlemeye_kadar(beyin)
    assert k.duration_s == 500  # 300 hesaplandı ama en az 500
    beyin = DavranisBeyni(ayar(sekerleme_en_cok_s=200.0), tohum=1, kapi=BellekKapi())
    _, k = sekerlemeye_kadar(beyin)
    assert k.duration_s == 200


def test_en_kisa_sure_dolmadan_hicbir_sey_uyandirmaz_ve_exp_yok():
    beyin = DavranisBeyni(ayar(), tohum=1, kapi=BellekKapi())
    sn, _ = sekerlemeye_kadar(beyin)
    exp = beyin.defter.exp
    k = beyin.isle(b1(sn + 30, [("smile", 0)]))
    assert k is None and beyin.durum.basamak == UYKU
    beyin.isle(b1(sn + 60, [("hand_wave", 0)]))
    assert beyin.defter.exp == exp


def test_en_kisa_sureden_sonra_olay_uyandirir_ama_exp_vermez():
    beyin = DavranisBeyni(ayar(), tohum=1, kapi=BellekKapi())
    sn, _ = sekerlemeye_kadar(beyin)
    exp = beyin.defter.exp
    k = beyin.isle(b1(sn + 150, [("smile", 0)]))  # en az 120 sn doldu
    assert k is not None and k.emotion == "happy"
    assert not beyin.durum.sekerleme and beyin.durum.basamak != UYKU
    assert beyin.defter.exp == exp  # uyandıran olay EXP getirmez
    beyin.isle(b1(sn + 220, [("hand_wave", 0)]))  # artık uyanık: EXP gelir
    assert beyin.defter.exp > exp


def test_sure_dolunca_yavasca_uyanir():
    beyin = DavranisBeyni(ayar(), tohum=1, kapi=BellekKapi())
    sn, k = sekerlemeye_kadar(beyin)
    uyanma = None
    for s in range(sn + 1, sn + int(k.duration_s) + 5):
        karar = beyin.isle(b1(s), tik=True)
        if karar is not None:
            uyanma = (s, karar)
            break
    assert uyanma is not None
    assert uyanma[0] >= sn + k.duration_s and uyanma[1].clip == "yavas_uyanma"
    assert beyin.durum.basamak == DINLENME and not beyin.durum.sekerleme


def test_ikinci_sekerleme_de_gelir():
    beyin = DavranisBeyni(ayar(), tohum=1, kapi=BellekKapi())
    sn, k = sekerlemeye_kadar(beyin)
    sn2, _ = sekerlemeye_kadar(beyin, sn + 1, sn + 2000)
    assert sn2 is not None and sn2 > sn + k.duration_s + 590


def test_kullanici_yokken_sekerleme_sayaci_islemez():
    beyin = DavranisBeyni(ayar(), tohum=1, kapi=BellekKapi())
    beyin.isle(b1(0, [("user_left", 0)], masada=0))
    for sn in range(1, 1500):
        k = beyin.isle(b1(sn, [("user_left", sn)] if sn < 300 else [], masada=0), tik=True)
        assert k is None or not k.reason.startswith("Şekerleme:")


def test_rastgele_baslar():
    # Farklı tohumlarla şekerleme farklı anlarda başlar.
    anlar = set()
    for tohum in range(5):
        beyin = DavranisBeyni(ayar(sekerleme_aralik_s=(300.0, 900.0)), tohum=tohum, kapi=BellekKapi())
        sn, _ = sekerlemeye_kadar(beyin)
        anlar.add(sn)
    assert len(anlar) > 1


def test_kapatilabilir():
    beyin = DavranisBeyni(ayar(sekerleme_acik=False), tohum=1, kapi=BellekKapi())
    sn, _ = sekerlemeye_kadar(beyin)
    assert sn is None


# ---------------------------------------------------------------- uyku karakteri (uykuculuk)

def test_her_kedi_dengeli_baslar():
    beyin = DavranisBeyni(ayar(), tohum=1, kapi=BellekKapi())
    assert beyin.defter.uykuculuk == 0.5 and karakter_adi(0.5) == "dengeli"


def test_profil_uclar_ve_orta():
    orta = profil(0.5, VARSAYILAN)
    assert orta.aralik_s == VARSAYILAN.sekerleme_aralik_s and orta.oran == VARSAYILAN.sekerleme_orani
    hareketli, uykucu = profil(0.0, VARSAYILAN), profil(1.0, VARSAYILAN)
    assert hareketli.oran < orta.oran < uykucu.oran
    assert hareketli.aralik_s[0] > orta.aralik_s[0] > uykucu.aralik_s[0]
    assert hareketli.en_az_s < orta.en_az_s < uykucu.en_az_s
    # Toplam vaktin uykuya düşen payı: oran / (1 + oran)
    assert hareketli.oran / (1 + hareketli.oran) == pytest.approx(0.2, abs=0.02)
    assert uykucu.oran / (1 + uykucu.oran) == pytest.approx(0.45, abs=0.02)


def test_cok_ilgi_uykuculugu_dusurur_az_ilgi_artirir():
    cok, sebep_cok = uykuculugu_guncelle(0.5, 30, 3600, VARSAYILAN)  # saatte 30 ilgi
    az, sebep_az = uykuculugu_guncelle(0.5, 0, 3600, VARSAYILAN)  # hiç ilgi yok
    normal, _ = uykuculugu_guncelle(0.5, 6, 3600, VARSAYILAN)  # tam hedef
    assert cok < 0.5 < az and normal == 0.5
    assert "çok ilgi" in sebep_cok and "az ilgi" in sebep_az
    assert abs(az - 0.5) <= VARSAYILAN.uykuculuk_adim + 1e-9  # adım küçük


def test_kisa_donemde_karar_yok_ve_sinirlar():
    assert uykuculugu_guncelle(0.5, 0, 60, VARSAYILAN) == (0.5, "")
    assert uykuculugu_guncelle(1.0, 0, 3600, VARSAYILAN)[0] == 1.0
    assert uykuculugu_guncelle(0.0, 50, 3600, VARSAYILAN)[0] == 0.0


def test_ilgilenilmeyen_kedi_sekerlemede_uykucu_olur_ve_sebebe_yazilir():
    beyin = DavranisBeyni(ayar(uykuculuk_adim=0.1), tohum=1, kapi=BellekKapi())
    _, k = sekerlemeye_kadar(beyin)  # 10 dk hiç ilgi yok
    assert beyin.defter.uykuculuk == pytest.approx(0.6)
    assert "hafızadan: az ilgi gördü" in k.reason


def test_ilgilenilen_kedi_daha_az_uyur():
    beyin = DavranisBeyni(ayar(uykuculuk_adim=0.1), tohum=1, kapi=BellekKapi())
    olaylar = ("smile", "hand_wave", "thumbs_up", "salute")
    k = None
    for sn in range(2000):
        # Her 20 sn'de bir ilgi (sırayla farklı olaylar): saatte ~180 ilgi
        ev = [(olaylar[(sn // 20) % 4], 0)] if sn % 20 == 0 else []
        karar = beyin.isle(b1(sn, ev), tik=not ev)
        if karar is not None and karar.reason.startswith("Şekerleme:"):
            k = karar
            break
    assert k is not None and beyin.defter.uykuculuk == pytest.approx(0.4)
    assert "çok ilgi" in k.reason


def test_uykuculuk_kapanip_acilinca_hatirlanir():
    kapi = BellekKapi()
    kapi.kaydet(Defter(exp=50.0, uykuculuk=0.9))
    beyin = DavranisBeyni(ayar(), tohum=1, kapi=kapi)
    assert beyin.defter.uykuculuk == 0.9 and karakter_adi(0.9) == "uykucu"
    # Uykucu kedi daha erken uyur: eşik dengeli kedinin (600 sn) altında
    sn, _ = sekerlemeye_kadar(beyin)
    assert sn < 590
