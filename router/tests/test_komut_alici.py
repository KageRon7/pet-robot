"""
Uygulama → router komutlarını (sözleşme D2) dener: paket çevirme, komutların yönlendirilmesi,
gerçek UDP ile uçtan uca, oyun modu, avatar aç/kapa, nötr ve klip oynatma.
Çalıştırma (ana klasörden): python -m pytest router/tests/test_komut_alici.py -v
"""

import asyncio
import json
import socket

from contracts import AppCmd
from router import animasyon, avatar_gonderici, beyin_istemcisi
from router.komut_alici import KomutIsleyici, KomutProtokolu, komut_dinle, paketi_cevir
from router.tests import faz0_demo


# Her komutu bir listeye yazan sahte işleyici: hangi fonksiyonun çağrıldığını görmek için.
def sahte_isleyici():
    cagrilar = []

    async def oyun(acik):
        cagrilar.append(("oyun", acik))

    async def klip(ad):
        cagrilar.append(("klip", ad))
        return True

    async def notr():
        cagrilar.append(("notr", None))

    isleyici = KomutIsleyici(
        beyin_sec=lambda tur: cagrilar.append(("beyin", tur)),
        avatar_ac=lambda acik: cagrilar.append(("avatar", acik)),
        oyun_modu=oyun,
        klip_oynat=klip,
        notr=notr,
    )
    return isleyici, cagrilar


# Sözleşmeye uygun bir komut paketi hazırlar.
def paket(cmd, value=None, seq=1) -> bytes:
    return json.dumps({"type": "command", "seq": seq, "cmd": cmd, "value": value}).encode()


class SahteHAL:
    def __init__(self, adlar):
        self.adlar = set(adlar)
        self.oynanan = []
        self.notr_sayisi = 0

    def bilinen(self, ad):
        return ad in self.adlar

    def klip_adlari(self):
        return set(self.adlar)

    async def duygu_oynat(self, ad, kaynak, sure_s):
        self.oynanan.append(ad)


def test_gecerli_paket_cevrilir():
    komut = paketi_cevir(paket("play_clip", "hapsirma", seq=7))
    assert komut is not None and komut.cmd == AppCmd.PLAY_CLIP and komut.value == "hapsirma" and komut.seq == 7


def test_bozuk_paketler_yok_sayilir():
    assert paketi_cevir(b"{bozuk") is None
    assert paketi_cevir(paket("dans_et", None)) is None  # liste dışı komut
    assert paketi_cevir(paket("set_brain", "gpt")) is None  # liste dışı beyin
    assert paketi_cevir(paket("game_mode", "evet")) is None  # bool olmalı
    assert paketi_cevir(paket("neutral", "x")) is None  # null olmalı
    assert paketi_cevir(b"{" + b" " * 2000 + b"}") is None  # çok büyük


def test_her_komut_dogru_fonksiyona_gider():
    isleyici, cagrilar = sahte_isleyici()

    async def calistir():
        for cmd, value in [("set_brain", "sahte"), ("set_avatar", False), ("game_mode", True),
                           ("play_clip", "hapsirma"), ("neutral", None)]:
            await isleyici.isle(paketi_cevir(paket(cmd, value)))

    asyncio.run(calistir())
    assert cagrilar == [("beyin", "sahte"), ("avatar", False), ("oyun", True), ("klip", "hapsirma"), ("notr", None)]


def test_hata_veren_komut_routeri_durdurmaz():
    async def bozuk(_):
        raise RuntimeError("bozuldu")

    isleyici, _ = sahte_isleyici()
    isleyici._klip_oynat = bozuk
    asyncio.run(isleyici.isle(paketi_cevir(paket("play_clip", "x"))))  # hata fırlatmamalı


def test_baska_bilgisayardan_gelen_paket_yok_sayilir():
    isleyici, cagrilar = sahte_isleyici()

    async def calistir():
        protokol = KomutProtokolu(isleyici)
        protokol.datagram_received(paket("neutral"), ("192.168.1.20", 5000))
        protokol.datagram_received(paket("neutral"), ("127.0.0.1", 5000))
        await asyncio.sleep(0.01)

    asyncio.run(calistir())
    assert cagrilar == [("notr", None)]


# Bilgisayarda boş bir UDP portu bulur (testler gerçek 5556'yı kullanmasın).
def bos_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_udp_ile_uctan_uca():
    isleyici, cagrilar = sahte_isleyici()
    port = bos_port()

    async def calistir():
        tasima = await komut_dinle(isleyici, port=port)
        assert tasima is not None
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.sendto(paket("game_mode", True), ("127.0.0.1", port))
            s.sendto(b"bozuk", ("127.0.0.1", port))
            s.sendto(paket("play_clip", "hapsirma", seq=2), ("127.0.0.1", port))
        for _ in range(50):
            if len(cagrilar) >= 2:
                break
            await asyncio.sleep(0.02)
        tasima.close()

    asyncio.run(calistir())
    assert cagrilar == [("oyun", True), ("klip", "hapsirma")]


def test_port_doluysa_router_devam_eder():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.bind(("127.0.0.1", 0))
        dolu = s.getsockname()[1]
        assert asyncio.run(komut_dinle(sahte_isleyici()[0], port=dolu)) is None


def test_oyun_modunda_kedi_uyur_ve_tepki_vermez():
    hal = SahteHAL({"idle", "sleepy", "happy"})
    animasyon.hal_ayarla(hal)
    animasyon._son_secim.clear()
    karar = type("Karar", (), {"emotion": "happy", "duration_s": 2.0, "reason": "test", "clip": None})()
    try:
        asyncio.run(faz0_demo.oyun_modu_ayarla(True))
        assert faz0_demo.oyun_modu() and hal.oynanan == ["sleepy"]
        asyncio.run(faz0_demo.karari_oyna(karar, "tik"))
        assert hal.oynanan == ["sleepy"]  # oyun modunda beyin kararı oynamaz
        asyncio.run(faz0_demo.oyun_modu_ayarla(False))
        assert hal.oynanan == ["sleepy", "idle"]
        asyncio.run(faz0_demo.karari_oyna(karar, "tik"))
        assert hal.oynanan[-1] == "happy"
    finally:
        faz0_demo._oyun_modu = False
        faz0_demo._son_oynanan = None


def test_klip_adiyla_oynar_bilinmeyen_yok_sayilir():
    hal = SahteHAL({"idle", "hapsirma"})
    animasyon.hal_ayarla(hal)
    assert asyncio.run(animasyon.uygulamadan_klip_oynat("hapsirma"))
    assert not asyncio.run(animasyon.uygulamadan_klip_oynat("yok_boyle_klip"))
    assert hal.oynanan == ["hapsirma"]


def test_notr_hal_destekliyorsa_neutral_gider():
    hal = SahteHAL({"idle"})
    hal.notr = lambda: setattr(hal, "notr_sayisi", hal.notr_sayisi + 1)
    animasyon.hal_ayarla(hal)
    asyncio.run(animasyon.notre_don())
    assert hal.notr_sayisi == 1 and hal.oynanan == []
    sade = SahteHAL({"idle"})  # simülatör: notr yok, idle oynar
    animasyon.hal_ayarla(sade)
    asyncio.run(animasyon.notre_don())
    assert sade.oynanan == ["idle"]


def test_avatar_ac_kapat():
    avatar_gonderici.avatar_ac_kapat(True)
    assert avatar_gonderici.avatar_acik_mi()
    avatar_gonderici.avatar_ac_kapat(False)
    assert not avatar_gonderici.avatar_acik_mi()


def test_beyin_calisirken_degisir():
    eski = (beyin_istemcisi._claude_beyin, beyin_istemcisi._secim_yapildi, beyin_istemcisi._beyin_turu)
    try:
        assert beyin_istemcisi.beyin_ayarla("sahte") == "sahte"
        assert beyin_istemcisi._claude_beynini_al() is not None
        assert beyin_istemcisi.beyin_ayarla("kurallar") == "kurallar"
        assert beyin_istemcisi._claude_beynini_al() is None
        assert beyin_istemcisi.beyin_ayarla("gpt") == "kurallar"  # liste dışı: değişmez
    finally:
        beyin_istemcisi._claude_beyin, beyin_istemcisi._secim_yapildi, beyin_istemcisi._beyin_turu = eski