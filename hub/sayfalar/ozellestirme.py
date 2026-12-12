"""Özelleştirme odası. Sahibi: Ferhat + Tuğra."""

from __future__ import annotations

from hub.sayfalar import Sayfa


class OzellestirmeSayfasi(Sayfa):
    """Kedinin adı, göz rengi ve kişiliği (ne kadar uykucu, ne kadar oyunbaz)."""

    baslik = "Özelleştirme"
    sahip = "Ferhat + Tuğra"
    yapilacaklar = ("Yapılacaklar: 1) Ad ve göz rengi alanları (avatar hemen değişir; robot yüzü için Eda'yla konuş, "
                    "renkler karta yüklenirken sabitleniyor). 2) Kişilik kaydırıcıları brain/ayarlar.py değerlerine bağlanır. "
                    "3) Ayarlar bir dosyaya kaydedilir (görüntü yok, sadece ayar).")

    # Odayı kurar (şimdilik sadece başlık ve not).
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.duzen.addStretch(1)
