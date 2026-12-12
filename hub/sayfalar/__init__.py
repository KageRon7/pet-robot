"""Uygulamanın odaları. Her oda ayrı dosyada, böylece herkes kendi dosyasında çalışır ve çakışma olmaz."""

from __future__ import annotations

from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from hub.durum import KediDurumu


class Sayfa(QWidget):
    """Bütün odaların ortak atası. Her oda durum_guncelle() ile yeni bilgiyi alır."""

    baslik = "Sayfa"
    sahip = "?"
    yapilacaklar = ""

    # Odayı kurar: üstte başlık, altta "kim ne yapacak" notu.
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.duzen = QVBoxLayout(self)
        baslik = QLabel(f"<h2>{self.baslik}</h2>")
        not_ = QLabel(f"<i>Sahibi: {self.sahip}</i><br>{self.yapilacaklar}")
        not_.setWordWrap(True)
        self.duzen.addWidget(baslik)
        self.duzen.addWidget(not_)

    # Yeni kedi durumu gelince çağrılır. Her oda bunu kendine göre doldurur.
    def durum_guncelle(self, durum: KediDurumu) -> None:
        pass
