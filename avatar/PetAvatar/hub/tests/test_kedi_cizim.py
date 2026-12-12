"""Kutu kedi çizim ve poz testleri (hub/kedi/cizim.py, pozlar.py)."""

import math
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

import pytest  # noqa: E402
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter  # noqa: E402

from hub.kedi.cizim import KURKLER, KediEfektleri, kedi_ciz, renk_karistir  # noqa: E402
from hub.kedi.pozlar import POZLAR, Ifade, Kedi, ik  # noqa: E402

_app = QGuiApplication.instance() or QGuiApplication([])


def _calistir(kedi, ifade, sure=2.0, dt=1 / 60):
    for _ in range(int(sure / dt)):
        kedi.ifade_uygula(ifade, dt)
        kedi.guncelle(dt)


def _ciz(kedi):
    img = QImage(600, 400, QImage.Format.Format_ARGB32)
    img.fill(QColor(0, 0, 0, 0))
    p = QPainter(img)
    kedi_ciz(p, kedi)
    p.end()
    return img


def _dolu_piksel(img):
    n = 0
    for y in range(0, img.height(), 4):
        for x in range(0, img.width(), 4):
            if img.pixelColor(x, y).alpha() > 0:
                n += 1
    return n


def test_on_dort_poz_var_ve_alanlar_tam():
    assert len(POZLAR) == 14
    for ad, p in POZLAR.items():
        assert set(p) == {"S", "H", "hd", "ff", "hf", "tb", "tc", "ht"}, ad


def test_kurk_paletleri_ayni_anahtarlara_sahip():
    anahtarlar = set(KURKLER["klasik"])
    for ad, c in KURKLER.items():
        assert set(c) == anahtarlar, ad


def test_renk_karistir():
    assert renk_karistir("#000000", "#ffffff", 0) == "#000000"
    assert renk_karistir("#000000", "#ffffff", 1) == "#ffffff"
    assert renk_karistir("#000000", "#ffffff", 0.5) == "#808080"


def test_ik_bacak_boyunu_asmaz():
    j, end = ik((0, 0), (500, 0), 24, 26, "back")
    assert math.hypot(*end) <= 24 + 26
    assert abs(math.hypot(*j) - 24) < 1e-6


@pytest.mark.parametrize("poz", list(POZLAR))
def test_her_poz_kararli_ve_cizilir(poz):
    kedi = Kedi(x=300, y=330)
    _calistir(kedi, Ifade(poz=poz))
    for k in ("S", "H", "hd"):
        assert kedi.P[k][0] == pytest.approx(POZLAR[poz][k][0], abs=0.5)
    assert all(math.isfinite(r) for r in kedi.tail_r)
    assert _dolu_piksel(_ciz(kedi)) > 200


def test_yurume_hedefe_ulasir_ve_yon_degisir():
    kedi = Kedi(x=100, y=330)
    _calistir(kedi, Ifade(hareket=True, hedef=(400, 330), hiz=110), sure=1)
    assert kedi.dir == 1 and kedi.walk_amt > 0.5
    _calistir(kedi, Ifade(hareket=True, hedef=(400, 330), hiz=110), sure=5)
    assert abs(kedi.x - 400) < 10
    _calistir(kedi, Ifade(hareket=True, hedef=(150, 330), hiz=110), sure=1)
    assert kedi.dir == -1


def test_zipla_ve_yere_in():
    inenler = []
    kedi = Kedi(x=300, y=330, yere_indi=lambda k: inenler.append(k.T))
    kedi.sicra(450, 330)
    _calistir(kedi, Ifade(poz="leap"), sure=1.5)
    assert inenler and kedi.jump == 0


def test_kurklerin_hepsi_ve_daginik_tuy_cizilir():
    for ad in KURKLER:
        kedi = Kedi(x=300, y=330, kurk=ad, daginiklik=1.0, kabarma=1.0)
        _calistir(kedi, Ifade(poz="sit"), sure=0.5)
        assert _dolu_piksel(_ciz(kedi)) > 200


def test_efektler_kalp_z_balon():
    kedi = Kedi(x=300, y=330)
    ef = KediEfektleri()
    ef.kalp(kedi)
    ef.zzz(kedi)
    ef.soyle(kedi, "miyav")
    img = QImage(600, 400, QImage.Format.Format_ARGB32)
    img.fill(QColor(0, 0, 0, 0))
    p = QPainter(img)
    ef.ciz(p, kedi)
    p.end()
    assert _dolu_piksel(img) > 0
    for _ in range(200):
        ef.guncelle(1 / 60)
    assert not ef.parcalar and ef.balon is None
