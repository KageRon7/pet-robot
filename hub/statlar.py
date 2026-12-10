"""Statlar: beynin kararlarından kedinin gün içi hâlini hesaplar. (Sahibi: Azat)

Qt'ye bağlı değildir, böylece pytest ile kolayca denenir.
Kural (Ferhat'a önerilen): statlar ayna gibidir, ceza yoktur. "Bağ" puanı sadece artar, asla düşmez.
"""

from __future__ import annotations

import time
from collections import deque


class StatHesaplayici:
    """Son kararları hafızada tutar ve her duygunun payını hesaplar."""

    # Hesaplayıcıyı kurar. pencere_s: kaç saniyelik geçmişe bakılacağı (varsayılan 1 saat).
    def __init__(self, pencere_s: float = 3600.0) -> None:
        self.pencere_s = pencere_s
        self._kayitlar: deque[tuple[float, str, float]] = deque()
        self.bag_puani = 0.0

    # Beynin yeni bir kararını kaydeder (zaman, duygu, şiddet).
    def ekle(self, duygu: str, siddet: float, zaman: float | None = None) -> None:
        zaman = time.time() if zaman is None else zaman
        self._kayitlar.append((zaman, duygu, siddet))
        self._eskileri_at(zaman)
        # TODO (Azat): bağ puanı nasıl artsın? Şimdilik her karar küçük bir artı.
        self.bag_puani += 0.1

    # Pencere dışına düşen eski kayıtları siler.
    def _eskileri_at(self, simdi: float) -> None:
        while self._kayitlar and simdi - self._kayitlar[0][0] > self.pencere_s:
            self._kayitlar.popleft()

    # Her duygunun son penceredeki payını 0-1 arası döndürür (şiddete göre ağırlıklı).
    def paylar(self) -> dict[str, float]:
        toplam: dict[str, float] = {}
        for _, duygu, siddet in self._kayitlar:
            toplam[duygu] = toplam.get(duygu, 0.0) + siddet
        genel = sum(toplam.values())
        if genel == 0:
            return {}
        return {d: v / genel for d, v in toplam.items()}
