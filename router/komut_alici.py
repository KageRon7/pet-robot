"""
Uygulamadan (avatar + Hub) router'a gelen komutlar: sözleşme D2 (contracts/arayuz.py).

Ne işe yarar: Router 127.0.0.1:5556'da UDP dinler. Gelen her paket tek bir JSON komuttur:
    {"type": "command", "seq": 7, "cmd": "play_clip", "value": "hapsirma"}

Komutlar (kapalı liste):
    set_brain  "kurallar" | "claude" | "sahte"  -> beyni çalışırken değiştirir
    set_avatar true | false                     -> ekrandaki kediye paket gönderilsin mi
    game_mode  true | false                     -> kedi köşesinde uyusun, oyunu bölmesin
    play_clip  klip adı                         -> o klibi oynat (bilinmeyen ad yok sayılır)
    neutral    null                             -> robot nötr poza dönsün

Kurallar:
- Cevap yoktur; sonuç router'ın loglarında (ileride D1 status mesajında) görünür.
- Sadece bu bilgisayardan (127.0.0.1) gelen paket kabul edilir, diğerleri yok sayılır.
- Bozuk JSON, liste dışı komut ya da yanlış türde value -> loglanır, yok sayılır. Router asla durmaz.
- Port doluysa (ikinci router açık vb.) router komutsuz çalışmaya devam eder.

Port .env'de KOMUT_PORT ile değiştirilebilir (varsayılan 5556).
"""

import asyncio
import os
from typing import Awaitable, Callable

from pydantic import ValidationError

from contracts import COMMAND_HOST, COMMAND_PORT, AppCmd, AppCommand

YEREL_ADRESLER = {"127.0.0.1", "::1", "localhost"}
EN_BUYUK_PAKET = 1024  # bundan büyük paket komut olamaz, okunmadan atılır


# Gelen ham paketi D2 komutuna çevirir. Bozuksa sebebini yazar ve None döner.
def paketi_cevir(veri: bytes) -> AppCommand | None:
    if len(veri) > EN_BUYUK_PAKET:
        print(f"[KOMUT] çok büyük paket ({len(veri)} bayt) yok sayıldı")
        return None
    try:
        return AppCommand.from_json(veri)
    except (ValidationError, ValueError) as hata:
        ilk = hata.errors()[0].get("msg", "") if isinstance(hata, ValidationError) else str(hata)
        print(f"[KOMUT] geçersiz komut yok sayıldı: {ilk}")
        return None


class KomutIsleyici:
    """Geçerli bir D2 komutunu router'daki ilgili fonksiyona iletir.

    Fonksiyonlar dışarıdan verilebilir (testlerde sahteleri kullanılır); verilmezse gerçek router
    fonksiyonları kullanılır. Hepsi hata toleranslıdır: bir komut bozulursa sadece loglanır.
    """

    # Her komut için çağrılacak fonksiyonları hazırlar.
    def __init__(
        self,
        beyin_sec: Callable[[str], object] | None = None,
        avatar_ac: Callable[[bool], object] | None = None,
        oyun_modu: Callable[[bool], Awaitable[None]] | None = None,
        klip_oynat: Callable[[str], Awaitable[bool]] | None = None,
        notr: Callable[[], Awaitable[None]] | None = None,
    ) -> None:
        if None in (beyin_sec, avatar_ac, oyun_modu, klip_oynat, notr):
            from router.animasyon import notre_don, uygulamadan_klip_oynat
            from router.avatar_gonderici import avatar_ac_kapat
            from router.beyin_istemcisi import beyin_ayarla
            from router.tests.faz0_demo import oyun_modu_ayarla

        self._beyin_sec = beyin_sec or beyin_ayarla
        self._avatar_ac = avatar_ac or avatar_ac_kapat
        self._oyun_modu = oyun_modu or oyun_modu_ayarla
        self._klip_oynat = klip_oynat or uygulamadan_klip_oynat
        self._notr = notr or notre_don

    # Komutu çalıştırır. Hiçbir zaman hata fırlatmaz.
    async def isle(self, komut: AppCommand) -> None:
        print(f"[KOMUT] #{komut.seq} {komut.cmd.value} {komut.value!r}")
        try:
            if komut.cmd == AppCmd.SET_BRAIN:
                # Claude istemcisi kurulurken ağ/dosya işi olabilir: router'ı dondurmasın.
                await asyncio.to_thread(self._beyin_sec, komut.value)
            elif komut.cmd == AppCmd.SET_AVATAR:
                self._avatar_ac(bool(komut.value))
            elif komut.cmd == AppCmd.GAME_MODE:
                await self._oyun_modu(bool(komut.value))
            elif komut.cmd == AppCmd.PLAY_CLIP:
                await self._klip_oynat(str(komut.value))
            elif komut.cmd == AppCmd.NEUTRAL:
                await self._notr()
        except Exception as hata:
            print(f"[KOMUT] #{komut.seq} {komut.cmd.value} çalıştırılamadı: {hata!r}")


class KomutProtokolu(asyncio.DatagramProtocol):
    """asyncio'nun UDP dinleyicisi: her paketi çevirir ve işleyiciye ayrı görev olarak verir."""

    # İşleyiciyi saklar; çalışan görevleri tutar ki Python onları silmesin.
    def __init__(self, isleyici: KomutIsleyici) -> None:
        self.isleyici = isleyici
        self.gorevler: set[asyncio.Task] = set()

    # Her UDP paketi geldiğinde asyncio bunu çağırır. Burada beklenmez, iş ayrı göreve verilir.
    def datagram_received(self, veri: bytes, adres) -> None:
        if adres[0] not in YEREL_ADRESLER:
            print(f"[KOMUT] {adres[0]} adresinden gelen paket yok sayıldı (sadece 127.0.0.1)")
            return
        komut = paketi_cevir(veri)
        if komut is None:
            return
        gorev = asyncio.get_running_loop().create_task(self.isleyici.isle(komut))
        self.gorevler.add(gorev)
        gorev.add_done_callback(self.gorevler.discard)

    # Windows'ta karşı taraf kapalıyken bile gelebilen ağ hatası: sadece yazıp geç.
    def error_received(self, hata: Exception) -> None:
        print(f"[KOMUT] UDP hatası: {hata!r}")


# Dinlenecek port: .env KOMUT_PORT, yoksa sözleşmedeki 5556.
def komut_portu() -> int:
    try:
        return int(os.environ.get("KOMUT_PORT", COMMAND_PORT))
    except ValueError:
        return COMMAND_PORT


# 127.0.0.1'de D2 komutlarını dinlemeye başlar. Kapatmak için dönen nesnenin close()'u çağrılır.
# Port açılamazsa (dolu vb.) uyarı yazar ve None döner; router komutsuz çalışmaya devam eder.
async def komut_dinle(
    isleyici: KomutIsleyici | None = None, port: int | None = None
) -> asyncio.DatagramTransport | None:
    port = komut_portu() if port is None else port
    try:
        tasima, _ = await asyncio.get_running_loop().create_datagram_endpoint(
            lambda: KomutProtokolu(isleyici or KomutIsleyici()),
            local_addr=(COMMAND_HOST, port),
        )
    except OSError as hata:
        print(f"[KOMUT] {COMMAND_HOST}:{port} dinlenemedi ({hata}), uygulama komutları kapalı")
        return None
    print(f"[KOMUT] uygulama komutları {COMMAND_HOST}:{port} portunda dinleniyor")
    return tasima