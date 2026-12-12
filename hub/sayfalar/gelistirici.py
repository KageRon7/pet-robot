"""Geliştirici odası (normal kullanıcıdan gizli). Sahibi: Eda (+ Kaan senkron verisi için)."""

from __future__ import annotations

from PySide6.QtWidgets import QLabel

from hub.durum import KediDurumu
from hub.sayfalar import Sayfa


class GelistiriciSayfasi(Sayfa):
    """Robot ile avatar aynı anda aynı şeyi mi yapıyor? Gecikmeler, "aldım" cevapları, elle deneme."""

    baslik = "Geliştirici odası"
    sahip = "Eda (+ Kaan)"
    yapilacaklar = ("Yapılacaklar: 1) Senkron tablosu: robot ve avatarın oynattığı klip aynı mı, aradaki fark kaç ms. "
                    "2) Robotun ack ('aldım') cevapları. 3) Elle duygu/klip gönderme düğmeleri. 4) Sahte olay gönderme. 5) Log.")

    # Odayı ve geçici senkron yazısını kurar.
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.bilgi = QLabel("Bekleniyor…")
        self.duzen.addWidget(self.bilgi)
        self.duzen.addStretch(1)

    # Robot ve avatarın aynı klibi oynayıp oynamadığını ve gecikmeleri yazar.
    def durum_guncelle(self, durum: KediDurumu) -> None:
        r, a = durum.robot, durum.avatar
        ayni = "EVET" if r.oynayan_klip == a.oynayan_klip else "HAYIR"
        self.bilgi.setText(
            f"Aynı klip mi: {ayni}\nRobot: {r.oynayan_klip} · {r.gecikme_ms or 0:.0f} ms\n"
            f"Avatar: {a.oynayan_klip} · {a.gecikme_ms or 0:.0f} ms"
        )
