"""Uygulamanın ekranlara dağıttığı "kedinin şu anki hâli" bilgisi.

ŞİMDİLİK TASLAK: Bu yapı henüz resmi sözleşme değil (contracts/ içinde değil).
Ferhat onaylayınca contracts/ altına taşınacak. O zamana kadar herkes bu alanları kullanır,
böylece sahte veriyle çalışan ekranlar gerçek veriye geçince değişmez.
"""

from __future__ import annotations

import random
import time
from dataclasses import dataclass, field

from PySide6.QtCore import QObject, QTimer, Signal

# Beynin seçebildiği 7 duygu (contracts.common.Emotion ile aynı liste).
DUYGULAR = ("idle", "happy", "curious", "sleepy", "sad", "playful", "startled")


@dataclass
class BedenDurumu:
    """Bir bedenin (robot ya da avatar) durumu: açık mı, ne oynatıyor, son komut ne zaman gitti."""

    acik: bool = False
    bagli: bool = False
    oynayan_klip: str | None = None
    son_komut_zamani: float | None = None  # time.time() cinsinden
    gecikme_ms: float | None = None  # komut gidip "aldım" cevabı gelene kadar geçen süre


@dataclass
class KediDurumu:
    """Ekranların ihtiyaç duyduğu her şey tek pakette."""

    duygu: str = "idle"
    siddet: float = 0.3
    neden: str = ""
    klip: str | None = None
    zaman: float = field(default_factory=time.time)
    robot: BedenDurumu = field(default_factory=BedenDurumu)
    avatar: BedenDurumu = field(default_factory=BedenDurumu)
    son_olaylar: list[tuple[str, float]] = field(default_factory=list)  # (olay adı, kaç sn önce)


class SahteKaynak(QObject):
    """Gerçek bağlantı hazır olana kadar her 2 saniyede rastgele bir KediDurumu üretir.

    Kaan'ın gerçek kaynağı da aynı sinyali (durum_geldi) yayacak, ekranlar farkı anlamayacak.
    """

    durum_geldi = Signal(object)

    # Kaynağı kurar ve zamanlayıcıyı hazırlar (henüz başlatmaz).
    def __init__(self, aralik_ms: int = 2000, parent=None) -> None:
        super().__init__(parent)
        self._zamanlayici = QTimer(self)
        self._zamanlayici.setInterval(aralik_ms)
        self._zamanlayici.timeout.connect(self._uret)

    # Sahte veri akışını başlatır.
    def baslat(self) -> None:
        self._zamanlayici.start()
        self._uret()

    # Sahte veri akışını durdurur.
    def durdur(self) -> None:
        self._zamanlayici.stop()

    # Rastgele bir durum üretip sinyalle ekranlara yollar.
    def _uret(self) -> None:
        duygu = random.choice(DUYGULAR)
        simdi = time.time()
        robot_gecikme = random.uniform(20, 80)
        avatar_gecikme = random.uniform(5, 30)
        self.durum_geldi.emit(KediDurumu(
            duygu=duygu,
            siddet=round(random.uniform(0.2, 1.0), 2),
            neden="(sahte veri) beynin gerekçesi burada görünecek",
            klip=duygu,
            zaman=simdi,
            robot=BedenDurumu(True, True, duygu, simdi, robot_gecikme),
            avatar=BedenDurumu(True, True, duygu, simdi, avatar_gecikme),
            son_olaylar=[("smile", 3.0), ("looking_at_robot_long", 60.0), ("user_arrived", 720.0)],
        ))
