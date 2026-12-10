"""Sözleşme 0.2 için router testleri: yeni olaylar, eşya adı, susma, baş yönü.

Çalıştırmak (ana klasörde): python -m pytest router/tests/test_router_yeni_olaylar.py -v
"""

import asyncio
import json

import pytest

from contracts import EventType
from router.beyin_istemcisi import BaglamTutucu
from router.canli import satiri_cevir
from router.kafa_takibi import BAS_OLU_BOLGE, YON_BAS, KafaTakipci
from router.tests import faz0_demo
from tools.fake_events.uretec import Mesaj
from contracts import PerceptionEvent


# Gözün yazacağı tek satırlık JSON'u taklit eder.
def satir(olay: str, label: str | None = None) -> str:
    mesaj = {"type": "event", "t": 1.0, "event": olay, "confidence": 0.8, "duration_s": 0}
    if label is not None:
        mesaj["label"] = label
    return json.dumps(mesaj)


# --- İş 1: yeni olaylar geri çevrilmez ---

# Eşya dışındaki her olay router'dan geçmeli.
@pytest.mark.parametrize("olay", [e.value for e in EventType if not e.value.startswith("object_")])
def test_her_olay_taninir(olay):
    assert satiri_cevir(satir(olay)) is not None


# Eşya olayı label ile gelirse geçer ve label kaybolmaz.
@pytest.mark.parametrize("olay", ["object_appeared", "object_gone", "object_shown"])
def test_esya_olayi_taninir(olay):
    mesaj = satiri_cevir(satir(olay, "cup"))
    assert mesaj is not None and mesaj.veri.label == "cup"


# --- İş 3: eşya adı beyne kadar gider ---

def test_esya_adi_b1e_gider():
    b = BaglamTutucu()
    b.olay_ekle(EventType.OBJECT_SHOWN, 100.0, "cup")
    b.olay_ekle(EventType.SMILE, 100.5)  # label'sız eski çağrı da çalışmalı
    olaylar = b.olustur(101.0).recent_events
    assert olaylar[0].label == "cup"
    assert olaylar[1].label is None


# --- İş 2: şşş / dur -> anında sus, beyne sorma ---

@pytest.mark.parametrize("olay", ["shush", "stop"])
def test_susturma_beyne_sormaz(olay, monkeypatch):
    oynanan, sorulan = [], []

    # Gerçek animasyon ve beyin yerine sadece listeye yazan sahteler.
    async def sahte_oynat(ad, kaynak, sure_s=0.0, klip=None):
        oynanan.append(ad)

    monkeypatch.setattr(faz0_demo, "animasyon_oynat", sahte_oynat)
    monkeypatch.setattr(faz0_demo, "arka_planda", lambda coro: (sorulan.append(1), coro.close()))
    monkeypatch.setattr(faz0_demo, "_sus_bitis", 0.0)

    mesaj = Mesaj(kanal="A2", veri=PerceptionEvent(t=1.0, event=olay, confidence=0.8, duration_s=0))
    asyncio.run(faz0_demo.mesaji_isle(mesaj, BaglamTutucu()))

    assert oynanan == ["idle"]  # anında idle
    assert sorulan == []  # beyne soru gitmedi
    assert faz0_demo._sus_bitis > 0  # susma başladı


# --- İş 4: baş yönü kafa takibinde ---

def _takipci():
    return KafaTakipci(gonder=lambda *a: None, idle_don=lambda: None, klip_oynuyor=lambda s: False)


def test_bas_donunce_kedi_de_doner():
    pan, _ = _takipci().hedef_acilar(0.5, 0.5, bas_yaw=30.0)  # yüz ortada, kullanıcı başını çevirdi
    assert pan != 0
    assert (pan > 0) == (YON_BAS > 0)  # işaret YON_BAS ile aynı


def test_kucuk_bas_donusu_yok_sayilir():
    assert _takipci().hedef_acilar(0.5, 0.5, bas_yaw=BAS_OLU_BOLGE - 1) == (0.0, 0.0)


def test_eski_goz_bas_bilgisi_yok():
    assert _takipci().hedef_acilar(0.5, 0.5) == (0.0, 0.0)



# Baş yönü yuz_geldi'den gonder'e kadar ulaşmalı (sadece hedef_acilar'ı denemek yetmez).
def test_bas_yonu_yuz_geldiden_gecer():
    gonderilen = []
    t = KafaTakipci(gonder=lambda p, ti, ms: gonderilen.append(p), idle_don=lambda: None,
                    klip_oynuyor=lambda s: False)
    t.yuz_geldi(0.5, 0.5, True, True, 0.0, bas_yaw=30.0, bas_pitch=None)
    assert gonderilen and gonderilen[0] != 0