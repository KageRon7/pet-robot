"""Statlar odası. Sahibi: Azat."""

from __future__ import annotations

from PySide6.QtWidgets import QLabel

from hub.durum import KediDurumu
from hub.sayfalar import Sayfa
from hub.statlar import StatHesaplayici


class StatlarSayfasi(Sayfa):
    """Mutluluk, üzgünlük, ilgi gibi çubuklar ve hiç düşmeyen bağ puanı."""

    baslik = "Statlar"
    sahip = "Azat"
    yapilacaklar = ("Yapılacaklar: 1) hub/statlar.py içindeki hesabı bitir (bağ puanı kuralı, 'ilgi' nasıl ölçülür). "
                    "2) Her duygu için bir çubuk (QProgressBar). 3) Testleri hub/tests/test_statlar.py'ye ekle.")

    # Odayı ve hesaplayıcıyı kurar.
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.hesap = StatHesaplayici()
        self.bilgi = QLabel("Henüz karar yok")
        self.duzen.addWidget(self.bilgi)
        self.duzen.addStretch(1)

    # Her yeni kararı hesaplayıcıya ekler ve payları yazar.
    def durum_guncelle(self, durum: KediDurumu) -> None:
        self.hesap.ekle(durum.duygu, durum.siddet, durum.zaman)
        satirlar = [f"{d}: {p:.0%}" for d, p in sorted(self.hesap.paylar().items(), key=lambda x: -x[1])]
        satirlar.append(f"Bağ puanı: {self.hesap.bag_puani:.1f}")
        self.bilgi.setText("\n".join(satirlar))
