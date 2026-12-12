"""StatHesaplayici testleri (Qt gerekmez)."""

from hub.statlar import StatHesaplayici


# Paylar şiddete göre hesaplanmalı ve toplamları 1 olmalı.
def test_paylar_toplami_bir():
    h = StatHesaplayici()
    h.ekle("happy", 0.8, zaman=100)
    h.ekle("sad", 0.2, zaman=101)
    p = h.paylar()
    assert abs(sum(p.values()) - 1) < 1e-9
    assert p["happy"] > p["sad"]


# Pencere dışındaki eski kararlar hesaba katılmamalı.
def test_eski_kayit_atilir():
    h = StatHesaplayici(pencere_s=10)
    h.ekle("sad", 1.0, zaman=0)
    h.ekle("happy", 1.0, zaman=100)
    assert h.paylar() == {"happy": 1.0}


# Bağ puanı asla düşmemeli.
def test_bag_puani_dusmez():
    h = StatHesaplayici()
    once = h.bag_puani
    h.ekle("sad", 1.0, zaman=1)
    assert h.bag_puani >= once
