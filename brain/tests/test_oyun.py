# Ortak oyun alışması (brain/oyun.py) testleri. Saklambaçtan bağımsız: ileride eklenecek her oyun aynı kurallarla çalışır.
# Çalıştırma (repo kökünden):  python -m pytest brain/tests/test_oyun.py

import pytest

from brain.oyun import OyunAlismasi, OyunDurumu, oyun_siddeti, oyun_suruyor, oyunu_bitir, sikildi, tur_say, yoruldu

AYAR = OyunAlismasi(tur_araligi_s=30.0, tur_artis=0.1, azalma_turu=5, tur_azalis=0.18, en_fazla_tur=10)


# Turları 6 sn arayla oynatır, her turun şiddetini döner (None = tepki yok).
def oyna(ayar, tur_sayisi, temel=0.7):
    o = OyunDurumu()
    return [oyun_siddeti(temel, tur_say(o, i * 6.0, ayar), ayar) for i in range(tur_sayisi)]


def test_art_arda_turlar_sayilir():
    o = OyunDurumu()
    assert [tur_say(o, sn, AYAR) for sn in (0, 5, 10, 15)] == [1, 2, 3, 4]


def test_uzun_ara_verince_oyun_yeniden_baslar():
    o = OyunDurumu()
    tur_say(o, 0, AYAR)
    tur_say(o, 5, AYAR)
    assert tur_say(o, 5 + 31, AYAR) == 1  # 30 sn'den uzun ara
    assert not oyun_suruyor(o, 36 + 31, AYAR)


def test_isinma_yorulma_sikilma():
    s = oyna(AYAR, 12, temel=0.5)  # 0.5'ten başlar ki 5. tura kadar 1'e çarpmasın
    assert s[0] < s[1] < s[2] < s[3] < s[4]  # 1-5: ısınma
    assert s[4] > s[5] > s[6] > s[7] > s[8] > s[9]  # 6-10: yorulma
    assert s[9] >= AYAR.en_az_siddet  # en az şiddetin altına inmez
    assert s[10] is None and s[11] is None  # 11+: sıkıldı


def test_siddet_1i_gecmez():
    assert max(x for x in oyna(AYAR, 10, temel=0.9) if x is not None) <= 1.0


def test_sikildi_tur_basinda_bilinir():
    o = OyunDurumu()
    for i in range(AYAR.en_fazla_tur):
        assert not sikildi(o, i * 6.0, AYAR)
        tur_say(o, i * 6.0, AYAR)
    assert sikildi(o, AYAR.en_fazla_tur * 6.0, AYAR)
    assert not sikildi(o, AYAR.en_fazla_tur * 6.0 + 60, AYAR)  # ara verince geçer


def test_yoruldu_sadece_azalma_ile_sinir_arasinda():
    assert [yoruldu(t, AYAR) for t in (5, 6, 10, 11)] == [False, True, True, False]


def test_oyunu_bitir_sifirlar():
    o = OyunDurumu()
    tur_say(o, 0, AYAR)
    tur_say(o, 5, AYAR)
    oyunu_bitir(o)
    assert (o.tur, o.son) == (0, None)
    assert tur_say(o, 6, AYAR) == 1


# Başka bir oyun başka değerlerle aynı mantığı kullanabilir (örnek: kısa bir oyun).
@pytest.mark.parametrize("ayar, sikilma_turu", [
    (OyunAlismasi(azalma_turu=2, en_fazla_tur=4), 5),
    (OyunAlismasi(azalma_turu=3, en_fazla_tur=3), 4),  # hiç yorulmadan sıkılır
])
def test_baska_oyun_kendi_degerleriyle(ayar, sikilma_turu):
    s = oyna(ayar, sikilma_turu)
    assert all(x is not None for x in s[:-1])
    assert s[-1] is None
