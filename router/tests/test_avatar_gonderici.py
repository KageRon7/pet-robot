"""Avatar bağlantısı testleri: router -> ekrandaki kedi (UDP). Çalıştırmak: python -m pytest router/tests/test_avatar_gonderici.py -v"""

import asyncio
import json
import socket

import pytest

from router import animasyon, avatar_gonderici
from router.avatar_gonderici import BAKIS_HZ, AvatarGonderici, KapaliAvatar


# Gerçek bir UDP dinleyici açar (avatarın yerine geçer); boş bir portu işletim sistemi seçer.
@pytest.fixture
def dinleyici():
    soket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    soket.bind(("127.0.0.1", 0))
    soket.settimeout(1.0)
    yield soket
    soket.close()


# Dinleyiciye gelen bir paketi okuyup JSON olarak döner.
def paket_al(soket) -> dict:
    veri, _ = soket.recvfrom(4096)
    return json.loads(veri.decode("utf-8"))


# Dinleyicide bekleyen paket var mı? (bekletmeden bakar)
def paket_var_mi(soket) -> bool:
    soket.settimeout(0.05)
    try:
        soket.recvfrom(4096)
        return True
    except socket.timeout:
        return False


# Sadece listeye yazan sahte HAL (animasyon testleri için).
class SahteHAL:
    def __init__(self, adlar: set[str]) -> None:
        self._adlar = adlar

    def bilinen(self, ad: str) -> bool:
        return ad in self._adlar

    def klip_adlari(self) -> set[str]:
        return set(self._adlar)

    async def duygu_oynat(self, ad: str, kaynak: str, sure_s: float) -> None:
        pass


# --- Gönderici ---

# Ruh hali avatarın beklediği JSON biçiminde gider.
def test_ruh_hali_paketi(dinleyici):
    g = AvatarGonderici(port=dinleyici.getsockname()[1])
    assert g.ruh_hali_gonder("happy")
    assert paket_al(dinleyici) == {"emotion": "happy", "clip": None}


# Belirli bir klip istendiyse adı da gider.
def test_klip_adi_gider(dinleyici):
    g = AvatarGonderici(port=dinleyici.getsockname()[1])
    g.ruh_hali_gonder("happy", "hapsirma")
    assert paket_al(dinleyici) == {"emotion": "happy", "clip": "hapsirma"}


# 7 duygudan biri olmayan değer gitmez, yerine idle gider (sabit listeler kapalıdır).
def test_liste_disi_duygu_idle_olur(dinleyici):
    g = AvatarGonderici(port=dinleyici.getsockname()[1])
    g.ruh_hali_gonder("smile")
    assert paket_al(dinleyici)["emotion"] == "idle"


# Avatar kapalıyken (kimse dinlemiyor) gönderim çökmez, router devam eder.
def test_avatar_kapaliyken_cokmez():
    bos = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    bos.bind(("127.0.0.1", 0))
    port = bos.getsockname()[1]
    bos.close()  # artık bu portu kimse dinlemiyor
    g = AvatarGonderici(port=port)
    for _ in range(3):
        g.ruh_hali_gonder("happy")  # hata fırlatmamalı


# Yüz görüntünün sağ üstündeyse bakış YON_X/YON_Y'ye göre doğru tarafa gider.
def test_bakis_yonu(dinleyici):
    g = AvatarGonderici(port=dinleyici.getsockname()[1])
    g.bakis_gonder(1.0, 0.0, True, simdi=0.0)
    paket = paket_al(dinleyici)
    assert paket["look_x"] == pytest.approx(avatar_gonderici.YON_X)
    assert paket["look_y"] == pytest.approx(-avatar_gonderici.YON_Y)


# Yüz yoksa bakış gönderilmez (avatar fareyi takip etmeye döner).
def test_yuz_yoksa_bakis_yok(dinleyici):
    g = AvatarGonderici(port=dinleyici.getsockname()[1])
    assert not g.bakis_gonder(None, None, False, simdi=0.0)
    assert not paket_var_mi(dinleyici)


# Saniyede BAKIS_HZ'den fazla bakış gitmez.
def test_bakis_seyreltilir(dinleyici):
    g = AvatarGonderici(port=dinleyici.getsockname()[1])
    assert g.bakis_gonder(0.2, 0.5, True, simdi=0.0)
    assert not g.bakis_gonder(0.9, 0.5, True, simdi=0.5 / BAKIS_HZ)  # çok erken
    assert g.bakis_gonder(0.9, 0.5, True, simdi=1.5 / BAKIS_HZ)


# Bakış neredeyse hiç değişmediyse tekrar gönderilmez.
def test_ayni_bakis_tekrar_gitmez(dinleyici):
    g = AvatarGonderici(port=dinleyici.getsockname()[1])
    assert g.bakis_gonder(0.3, 0.5, True, simdi=0.0)
    assert not g.bakis_gonder(0.301, 0.5, True, simdi=1.0)


# .env'de AVATAR=kapali ise hiçbir şey gönderilmez.
def test_env_kapali(monkeypatch):
    monkeypatch.setenv("AVATAR", "kapali")
    avatar_gonderici.avatar_ayarla(None)
    assert isinstance(avatar_gonderici.avatar_al(), KapaliAvatar)


# --- Animasyon -> avatar ---

# Router'ın oynattığı her animasyon avatara da gider (kaydeden sahte gönderici ile).
class KaydedenAvatar(KapaliAvatar):
    def __init__(self) -> None:
        self.gidenler: list[tuple[str, str | None]] = []

    def ruh_hali_gonder(self, duygu: str, klip: str | None = None) -> bool:
        self.gidenler.append((duygu, klip))
        return True


# Bir animasyon oynatır ve avatara gidenleri döner.
def _oynat(hal_adlari: set[str], ad: str, klip: str | None = None):
    kayit = KaydedenAvatar()
    avatar_gonderici.avatar_ayarla(kayit)
    animasyon.hal_ayarla(SahteHAL(hal_adlari))
    asyncio.run(animasyon.animasyon_oynat(ad, kaynak="test", klip=klip))
    return kayit.gidenler


# Duyguyla oynayan animasyonda avatara duygu gider, klip gitmez (avatar kendi klibini seçer).
def test_duygu_avatara_gider():
    assert _oynat({"happy", "idle"}, "happy") == [("happy", None)]


# Refleksteki "smile" avatara "happy" olarak gider (7 duygudan biri).
def test_smile_happy_olur():
    assert _oynat({"happy", "idle"}, "smile") == [("happy", None)]


# Beyin belirli bir klip isterse klip adı ve klibin duygu etiketi gider.
def test_istenen_klip_ve_etiketi_gider(monkeypatch):
    monkeypatch.setattr(animasyon, "_duygular", {"hapsirma": "playful"})
    assert _oynat({"happy", "hapsirma", "idle"}, "happy", klip="hapsirma") == [("playful", "hapsirma")]


# Avatar göndericisi bozulsa bile animasyon oynamaya devam eder.
def test_avatar_hatasi_animasyonu_durdurmaz():
    class BozukAvatar(KapaliAvatar):
        def ruh_hali_gonder(self, duygu, klip=None):
            raise RuntimeError("bozuk")

    oynanan = []

    class KaydedenHAL(SahteHAL):
        async def duygu_oynat(self, ad, kaynak, sure_s):
            oynanan.append(ad)

    avatar_gonderici.avatar_ayarla(BozukAvatar())
    animasyon.hal_ayarla(KaydedenHAL({"happy", "idle"}))
    asyncio.run(animasyon.animasyon_oynat("happy", kaynak="test"))
    assert oynanan == ["happy"]