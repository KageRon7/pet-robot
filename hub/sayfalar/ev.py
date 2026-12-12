"""Kedinin Evi (ana ekran). Sahibi: Onur + Reşat."""

from __future__ import annotations

from PySide6.QtWidgets import QLabel

from hub.durum import KediDurumu
from hub.sayfalar import Sayfa


class EvSayfasi(Sayfa):
    """Kedinin o anki yüzü, duygusu, nedeni ve iki bedenin (robot, avatar) kartları."""

    baslik = "Kedinin Evi"
    sahip = "Onur + Reşat"
    yapilacaklar = ("Yapılacaklar: 1) Avatar'daki FaceRenderer'ı buraya koyup yüzü canlı çiz. "
                    "2) Duygu + neden yazısı. 3) Robot ve avatar kartı, aç/kapa düğmesi. "
                    "Görünüş: Kedi Merkezi tuvalindeki seçilen konsept.")

    # Odayı kurar ve geçici bilgi yazısını ekler.
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.bilgi = QLabel("Bekleniyor…")
        self.duzen.addWidget(self.bilgi)
        self.duzen.addStretch(1)

    # Gelen durumu geçici olarak düz yazıyla gösterir (gerçek tasarım gelene kadar).
    def durum_guncelle(self, durum: KediDurumu) -> None:
        self.bilgi.setText(
            f"Duygu: {durum.duygu} ({durum.siddet:.0%})\nNeden: {durum.neden}\n"
            f"Robot: {'açık' if durum.robot.acik else 'kapalı'} · Avatar: {'açık' if durum.avatar.acik else 'kapalı'}"
        )
