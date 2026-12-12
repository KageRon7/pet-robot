# Bağ (EXP) testleri: şiddet × yön, dakikada bir kuralı, kötü olay EXP düşürmez, seviyeler.
# Çalıştırma (repo kökünden):  python -m pytest brain/tests/test_bag.py

import pytest

from brain import davranis
from brain.ayarlar import VARSAYILAN
from brain.bag import exp_kazan, seviye_bul, yeni_defter
from brain.davranis import DavranisBeyni
from brain.hafiza import BellekKapi, Defter
from brain.tests.test_davranis import b1, kesin


# Temiz bir beyin ve onun başlangıç EXP'si.
def beyin_kur():
    beyin = DavranisBeyni(kesin(), tohum=1, kapi=BellekKapi())
    return beyin, beyin.defter.exp


# ---------------------------------------------------------------- saf hesap

def test_exp_siddet_carpi_yon():
    d = Defter(exp=30.0)
    assert exp_kazan(d, "hand_wave", 0.86, 0.4, 0.0, VARSAYILAN) == pytest.approx(0.344)
    assert d.exp == pytest.approx(30.344) and d.son_exp_zamani["hand_wave"] == 0.0


def test_kotu_ve_notr_olay_exp_dusurmez():
    d = Defter(exp=30.0)
    assert exp_kazan(d, "middle_finger", 0.6, -0.6, 0.0, VARSAYILAN) == 0.0
    assert exp_kazan(d, "angry", 0.3, -0.2, 0.0, VARSAYILAN) == 0.0
    assert exp_kazan(d, "yawn", 0.6, 0.0, 0.0, VARSAYILAN) == 0.0
    assert d.exp == 30.0 and d.son_exp_zamani == {}


def test_ayni_olay_dakikada_bir():
    d = Defter(exp=30.0)
    assert exp_kazan(d, "smile", 0.8, 0.5, 0.0, VARSAYILAN) > 0
    assert exp_kazan(d, "smile", 0.8, 0.5, 59.0, VARSAYILAN) == 0.0
    assert exp_kazan(d, "smile", 0.8, 0.5, 60.0, VARSAYILAN) > 0


def test_farkli_olaylar_birbirini_beklemez():
    d = Defter(exp=30.0)
    assert exp_kazan(d, "hand_wave", 0.8, 0.4, 0.0, VARSAYILAN) > 0
    assert exp_kazan(d, "smile", 0.8, 0.5, 10.0, VARSAYILAN) > 0
    assert exp_kazan(d, "object_shown:cup", 0.6, 0.2, 11.0, VARSAYILAN) > 0
    assert exp_kazan(d, "object_shown:book", 0.4, 0.2, 12.0, VARSAYILAN) > 0  # her eşya ayrı


def test_saat_geri_giderse_kilitlenmez():
    d = Defter(exp=30.0, son_exp_zamani={"smile": 10_000.0})
    assert exp_kazan(d, "smile", 0.8, 0.5, 100.0, VARSAYILAN) > 0


def test_seviyeler():
    assert seviye_bul(0, VARSAYILAN) == "Çekingen"
    assert seviye_bul(29.9, VARSAYILAN) == "Çekingen"
    assert seviye_bul(30, VARSAYILAN) == "Tanıdık"
    assert seviye_bul(120, VARSAYILAN) == "Arkadaş"
    assert seviye_bul(300, VARSAYILAN) == "Yakın dost"
    assert seviye_bul(600, VARSAYILAN) == "Can dostu"
    assert seviye_bul(5000, VARSAYILAN) == "Can dostu"
    assert yeni_defter(VARSAYILAN).seviye == "Tanıdık"


def test_seviye_atlayinca_deftere_yazilir():
    d = Defter(exp=119.9, seviye="Tanıdık")
    exp_kazan(d, "smile", 0.8, 0.5, 0.0, VARSAYILAN)
    assert d.seviye == "Arkadaş"


# ---------------------------------------------------------------- beyinle birlikte

def test_ilk_el_sallama_belgedeki_ornek():
    # Belge: puan 0.8 × alışma 1.0 × keyif ~1.08 ≈ 0.86 şiddet, × yön 0.4 ≈ +0.34 EXP
    beyin, bas = beyin_kur()
    beyin.isle(b1(0, [("hand_wave", 0)]))
    assert beyin.defter.exp - bas == pytest.approx(0.8 * 1.08 * 0.4, abs=0.01)


def test_beyinde_dakikada_bir_kurali():
    beyin, _ = beyin_kur()
    beyin.isle(b1(0, [("hand_wave", 0)]))
    sonra_1 = beyin.defter.exp
    beyin.isle(b1(10, [("hand_wave", 10), ("hand_wave", 0)]))  # 10 sn sonra tekrar
    assert beyin.defter.exp == sonra_1
    beyin.isle(b1(20, [("hand_wave", 20), ("hand_wave", 10), ("smile", 0)]))  # farklı olay
    assert beyin.defter.exp > sonra_1


def test_alisilmis_olay_daha_az_exp():
    beyin, bas = beyin_kur()
    beyin.isle(b1(0, [("hand_wave", 0)]))
    ilk = beyin.defter.exp - bas
    beyin.isle(b1(120, [("hand_wave", 0)]))  # 2 dk sonra, biraz alıştı
    ikinci = beyin.defter.exp - bas - ilk
    assert 0 < ikinci < ilk


def test_orta_parmak_exp_dusurmez_ama_kusme_klibi_oynar():
    beyin, _ = beyin_kur()
    beyin.isle(b1(0, [("smile", 0)]))
    exp = beyin.defter.exp
    k = beyin.isle(b1(100, [("middle_finger", 0)]))
    assert k.clip == "orta_parmaga_kusup_arkasini_donme"
    for sn in range(160, 700, 60):
        beyin.isle(b1(sn, [("middle_finger", 0)]))
    assert beyin.defter.exp == exp


def test_kizginlik_exp_dusurmez():
    beyin, bas = beyin_kur()
    for sn in range(0, 600, 30):
        beyin.isle(b1(sn, [("angry", 0)]))
    assert beyin.defter.exp == bas


def test_tepki_yoksa_exp_yok():
    # Köşedeki (küs) kedi uzun bakışı umursamaz: tepki yok, EXP de yok.
    beyin, bas = beyin_kur()
    beyin.isle(b1(0, [("middle_finger", 0)]))
    beyin.isle(b1(5, [("looking_at_robot_long", 0)]))
    assert beyin.defter.exp == bas


def test_uyku_sikilma_yokluk_exp_degistirmez():
    beyin, bas = beyin_kur()
    for sn in range(0, 900, 5):
        beyin.isle(b1(sn, [], masada=0), tik=True)
    beyin.isle(b1(900, [("user_left", 0)], masada=0))
    assert beyin.defter.exp == bas


def test_bag_durumu_ekran_icin():
    davranis.sifirla(kesin(), tohum=1)
    davranis.decide(b1(0, [("smile", 0)]))
    durum = davranis.bag_durumu()
    assert durum["seviye"] == "Tanıdık" and durum["exp"] > 30.0
