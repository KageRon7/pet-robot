import json
import logging
import random
from pathlib import Path
from typing import Dict, Optional
from PySide6.QtCore import QObject, Signal
from PySide6.QtNetwork import QUdpSocket, QHostAddress

from motion.klip import KlipYukleyici, Klip

logger = logging.getLogger(__name__)


class PetRobotKoprusu(QObject):
    duygu_komutu_geldi = Signal(str)
    bakis_komutu_geldi = Signal(float, float)

    def __init__(
        self,
        clips_klasoru: Path,
        avatar_clips_klasoru: Optional[Path] = None,
        port: int = 5555,
        parent=None,
    ):
        super().__init__(parent)
        self.clips_klasoru = clips_klasoru
        self.avatar_clips_klasoru = avatar_clips_klasoru

        self.klipler: Dict[str, Klip] = KlipYukleyici.klasorden_yukle(self.clips_klasoru)
        if self.avatar_clips_klasoru and self.avatar_clips_klasoru.is_dir():
            self.klipler.update(KlipYukleyici.klasorden_yukle(self.avatar_clips_klasoru))

        self.aktif_duygu: str = "idle"
        self.aktif_ruh_hali: str = "idle"
        self.port = port

        print(f"[Köprü] Yüklü klipler ({len(self.klipler)}): {sorted(self.klipler.keys())}")

        self.udp_socket = QUdpSocket(self)
        if self.udp_socket.bind(QHostAddress.SpecialAddress.Any, self.port):
            self.udp_socket.readyRead.connect(self._veri_oku)
            print(f"[Köprü] UDP dinleyicisi {self.port} portunda aktif!")
        else:
            print(f"[Köprü HATA] {self.port} portuna bağlanılamadı! Hata: {self.udp_socket.errorString()}")

    def mevcut_duygulari_getir(self) -> list[str]:
        return sorted(self.klipler.keys())

    def klip_getir(self, klip_adi: str) -> Optional[Klip]:
        if klip_adi in self.klipler:
            self.aktif_duygu = klip_adi
            self.aktif_ruh_hali = self.klipler[klip_adi].duygu
            return self.klipler[klip_adi]
        return self.klipler.get("idle")

    def _klip_adiyla_bul(self, klip_adi: str) -> Optional[str]:
        hedef = klip_adi.strip().lower()
        return next((k for k in self.klipler.keys() if k.lower() == hedef), None)

    def _ruh_haline_gore_klip_sec(self, ruh_hali: str) -> Optional[str]:
        hedef = ruh_hali.strip().lower()
        adaylar = [
            ad for ad, klip in self.klipler.items()
            if klip.duygu == hedef and klip.tur == "mood"
        ]
        if adaylar:
            return random.choice(adaylar)
        return self._klip_adiyla_bul(hedef) or ("idle" if "idle" in self.klipler else None)

    def _veri_oku(self):
        while self.udp_socket.hasPendingDatagrams():
            boyut = self.udp_socket.pendingDatagramSize()
            veri, _, _ = self.udp_socket.readDatagram(boyut)
            try:
                metin = bytes(veri).decode("utf-8").strip()
                mesaj = json.loads(metin)
                if isinstance(mesaj, dict):
                    self.router_komutu_isle(mesaj)
            except (UnicodeDecodeError, json.JSONDecodeError) as hata:
                print(f"[Köprü HATA] Geçersiz JSON paketi: {hata}")

    def router_komutu_isle(self, mesaj: dict) -> Optional[Klip]:
        if "look_x" in mesaj or "look_y" in mesaj:
            try:
                lx = max(-1.0, min(1.0, float(mesaj.get("look_x", 0.0))))
                ly = max(-1.0, min(1.0, float(mesaj.get("look_y", 0.0))))
                self.bakis_komutu_geldi.emit(lx, ly)
            except (TypeError, ValueError):
                pass

        istenen_klip = mesaj.get("clip")
        hedef_duygu = mesaj.get("emotion")

        if hedef_duygu:
            self.aktif_ruh_hali = str(hedef_duygu).strip().lower()

        secilen_anahtar: Optional[str] = None

        if istenen_klip:
            secilen_anahtar = self._klip_adiyla_bul(str(istenen_klip))
            if not secilen_anahtar:
                print(f"[Köprü UYARI] '{istenen_klip}' klibi bulunamadı, '{self.aktif_ruh_hali}' ruh haline göre seçiliyor.")

        if not secilen_anahtar and (istenen_klip or hedef_duygu):
            secilen_anahtar = self._ruh_haline_gore_klip_sec(self.aktif_ruh_hali)

        if secilen_anahtar:
            self.aktif_duygu = secilen_anahtar
            print(f"[Köprü] Klip uygulanıyor: {secilen_anahtar} (ruh hali: {self.aktif_ruh_hali})")
            self.duygu_komutu_geldi.emit(secilen_anahtar)
            return self.klipler[secilen_anahtar]

        return None