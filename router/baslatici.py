"""
Tek tık başlatıcı: avatarı, router'ı (beyin onun içinde), kamerayı ve takılıysa robotu
kendiliğinden açar, izler, çökeni yeniden açar ve hepsini düzgün kapatır. Kimse komut yazmaz.

Tek başına:  python -m router.baslatici        (Ctrl+C ile hepsi kapanır)
Hub'dan:     b = Baslatici(durum_degisti=fonksiyon); b.baslat(); ... b.durdur()

Kamera -> router borusunu (|) başlatıcı kendisi kurar: kameranın her satırını okuyup router'ın
girişine yazar. Böylece kamera çökse bile router kapanmaz, sadece kamera yeniden açılır.
Logs: pet-robot/logs/<parça>.log
"""

import os
import socket
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

from router.robot_bul import robot_portu_bul

KOK = Path(__file__).resolve().parent.parent
LOG_KLASORU = KOK / "logs"
KOMUT_PORTU = 5556  # router'ın D2 portu; doluysa başka bir router zaten açık
# Windows: alt süreçlere konsol penceresi açma, Ctrl+C de onlara gitmesin (kapanışı biz yönetiyoruz)
KONSOLSUZ = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
EN_FAZLA_COKME = 3  # 1 dakikada bundan fazla çökerse yeniden açmayı bırak


@dataclass
class Parca:
    ad: str
    komut: list[str]
    hazir_isareti: str  # stdout'ta bu yazı görülünce parça "hazir" sayılır
    hazir_sure_s: float  # bu sürede hazır olmazsa "takildi" uyarısı
    durum: str = "kapali"  # kapali | basliyor | hazir | takildi | yeniden | coktu
    surec: subprocess.Popen | None = None
    acilis: float = 0.0
    cokmeler: list[float] = field(default_factory=list)


# Bu port boşsa True (kimse dinlemiyor).
def port_bos(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


class Baslatici:
    """Parçaları sırayla açar, izler, kapatır.

    avatar_ayri_surec=False: avatar zaten Hub'ın kendi sürecindeyse başlatıcı onu açmaz.
    durum_degisti(ad, durum, not_): her durum değişiminde çağrılır. ARKA THREAD'den gelir;
    Hub bunu bir Qt Signal'e bağlayıp arayüzü ana thread'de güncellemeli.
    """

    def __init__(self, avatar_ayri_surec: bool = True, kamera: bool = True, durum_degisti=None) -> None:
        self._bildir = durum_degisti or self._yaz
        self._kilit = threading.Lock()
        self._durduruluyor = threading.Event()
        self.robot_portu: str | None = None
        py = [sys.executable, "-u"]  # -u: çıktı beklemeden gelsin
        self.parcalar: dict[str, Parca] = {}
        if avatar_ayri_surec:
            self.parcalar["avatar"] = Parca(
                "avatar", py + [str(KOK / "avatar" / "PetAvatar" / "main.py")], "UDP dinleyicisi", 15
            )
        self.parcalar["router"] = Parca("router", [], "router hazır", 20)  # komut robota göre _ac'ta kurulur
        if kamera:
            self.parcalar["kamera"] = Parca(
                "kamera", py + [str(KOK / "computer_vision" / "goz.py"), "--track"], "{", 90
            )

    # ------------------------------------------------------------ dışarıya açık kısım

    # Her şeyi arka planda sırayla açar, hemen döner. Zaten açık bir Kutu varsa False.
    def baslat(self) -> bool:
        if not port_bos(KOMUT_PORTU):
            self._bildir("baslatici", "hata", f"{KOMUT_PORTU} portu dolu: Kutu zaten açık olabilir")
            return False
        self._durduruluyor.clear()
        threading.Thread(target=self._sirayla_ac, name="baslatici", daemon=True).start()
        return True

    # Ters sırayla kapatır: kamera -> router (İyi geceler + nötr) -> avatar. Bitince döner.
    def durdur(self) -> None:
        self._durduruluyor.set()
        with self._kilit:
            for ad, sure_s in (("kamera", 3), ("router", 10), ("avatar", 3)):
                if ad in self.parcalar:
                    self._kapat(self.parcalar[ad], sure_s)

    # Hub'ın göstermesi için: {"avatar": "hazir", "router": "basliyor", ...}
    def durumlar(self) -> dict[str, str]:
        return {ad: p.durum for ad, p in self.parcalar.items()}

    # ------------------------------------------------------------ açma

    def _sirayla_ac(self) -> None:
        threading.Thread(target=self._bekci, name="bekci", daemon=True).start()
        self.robot_portu = robot_portu_bul()
        self._bildir("robot", "bagli" if self.robot_portu else "yok", self.robot_portu or "")
        # Sıra: avatar önce (5555 dinlesin, Günaydın kaybolmasın), sonra router, en son kamera.
        for ad in ("avatar", "router", "kamera"):
            p = self.parcalar.get(ad)
            if p is None:
                continue
            with self._kilit:
                if self._durduruluyor.is_set():
                    return
                self._ac(p)
            if ad != "kamera":
                self._hazir_bekle(p)

    def _router_komutu(self) -> list[str]:
        komut = [sys.executable, "-u", "-m", "router.canli"]
        return komut + (["--robot", self.robot_portu] if self.robot_portu else ["--penceresiz"])

    def _ac(self, p: Parca) -> None:
        if p.ad == "router":
            p.komut = self._router_komutu()
        LOG_KLASORU.mkdir(exist_ok=True)
        log = open(LOG_KLASORU / f"{p.ad}.log", "a", encoding="utf-8")
        log.write(f"\n===== {time.strftime('%Y-%m-%d %H:%M:%S')} {' '.join(p.komut)}\n")
        log.flush()
        p.surec = subprocess.Popen(
            p.komut,
            cwd=KOK,  # goz.py model dosyalarını kök klasörde arıyor
            env=self._ortam(),
            stdin=subprocess.PIPE if p.ad == "router" else subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=log if p.ad == "kamera" else subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            creationflags=KONSOLSUZ,
        )
        p.acilis = time.monotonic()
        self._durum(p, "basliyor")
        threading.Thread(target=self._oku, args=(p, p.surec, log), name=f"oku-{p.ad}", daemon=True).start()

    @staticmethod
    def _ortam() -> dict[str, str]:
        ortam = dict(os.environ)
        ortam["PYTHONUTF8"] = "1"  # Türkçe karakterli print'ler Windows'ta bozulmasın
        ortam["PYTHONIOENCODING"] = "utf-8"
        return ortam

    def _hazir_bekle(self, p: Parca) -> None:
        bitis = time.monotonic() + p.hazir_sure_s
        while p.durum == "basliyor" and time.monotonic() < bitis and not self._durduruluyor.is_set():
            time.sleep(0.1)

    # ------------------------------------------------------------ çıktıları okuma

    # Bir parçanın stdout'unu satır satır okur. Kameranınkini router'a aktarır, diğerlerini loga yazar.
    def _oku(self, p: Parca, surec: subprocess.Popen, log) -> None:
        with log:
            for satir in surec.stdout:
                if p.durum == "basliyor" and p.hazir_isareti in satir:
                    self._durum(p, "hazir")
                if p.ad == "kamera":
                    self._routera_yaz(satir)
                else:
                    log.write(satir)
                    log.flush()

    def _routera_yaz(self, satir: str) -> None:
        r = self.parcalar["router"].surec
        if r is None or r.poll() is not None:
            return
        try:
            r.stdin.write(satir)
            r.stdin.flush()
        except (BrokenPipeError, OSError, ValueError):
            pass  # router o an yeniden açılıyor: bu satır kaybolur, sorun değil

    # ------------------------------------------------------------ izleme

    # Yarım saniyede bir: çöken var mı, takılan var mı, robot sonradan takıldı mı.
    def _bekci(self) -> None:
        son_arama = 0.0
        while not self._durduruluyor.wait(0.5):
            with self._kilit:
                if self._durduruluyor.is_set():
                    return
                simdi = time.monotonic()
                for p in self.parcalar.values():
                    if p.surec is None:
                        continue
                    kod = p.surec.poll()
                    if kod is not None:
                        self._bitti(p, kod)
                    elif p.durum == "basliyor" and simdi - p.acilis > p.hazir_sure_s:
                        self._durum(p, "takildi", f"{p.hazir_sure_s:.0f} sn'de hazır olmadı, logs/{p.ad}.log")
                router = self.parcalar["router"]
                if self.robot_portu is None and router.durum == "hazir" and simdi - son_arama > 3:
                    son_arama = simdi
                    port = robot_portu_bul()
                    if port:  # robot sonradan takıldı: router'ı robotla yeniden aç
                        self.robot_portu = port
                        self._bildir("robot", "bagli", port)
                        self._kapat(router, 10)
                        self._ac(router)

    # Bir süreç kendiliğinden kapandı. 0 = kullanıcı kapattı (kamerada q), yeniden açma.
    def _bitti(self, p: Parca, kod: int) -> None:
        p.surec = None
        if kod == 0:
            self._durum(p, "kapali", "kendisi kapandı")
            return
        simdi = time.monotonic()
        p.cokmeler = [t for t in p.cokmeler if simdi - t < 60] + [simdi]
        if len(p.cokmeler) > EN_FAZLA_COKME:
            self._durum(p, "coktu", f"1 dakikada {EN_FAZLA_COKME} kez çöktü, bırakıldı. logs/{p.ad}.log")
            return
        self._durum(p, "yeniden", f"çıkış kodu {kod}")
        self._ac(p)

    # ------------------------------------------------------------ kapatma

    def _kapat(self, p: Parca, nazik_s: float) -> None:
        surec, p.surec = p.surec, None  # önce boşalt ki bekçi bunu çökme sanmasın
        if surec is not None and surec.poll() is None:
            if p.ad == "router":
                try:
                    surec.stdin.close()  # kamera kapanmış gibi: İyi geceler, nötr, kendisi çıkar
                except OSError:
                    pass
            else:
                surec.terminate()
            try:
                surec.wait(nazik_s)
            except subprocess.TimeoutExpired:
                surec.kill()
                surec.wait()
        self._durum(p, "kapali")

    def _durum(self, p: Parca, durum: str, not_: str = "") -> None:
        p.durum = durum
        self._bildir(p.ad, durum, not_)

    @staticmethod
    def _yaz(ad: str, durum: str, not_: str = "") -> None:
        print(f"[BASLATICI] {ad}: {durum} {not_}".rstrip(), flush=True)


def main() -> None:
    from dotenv import load_dotenv

    load_dotenv(KOK / ".env")
    b = Baslatici()
    if not b.baslat():
        return
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("[BASLATICI] kapatılıyor...", flush=True)
        b.durdur()


if __name__ == "__main__":
    main()