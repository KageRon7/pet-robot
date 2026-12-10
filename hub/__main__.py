"""Kedi Merkezi'ni başlatır: python -m hub  (geliştirici odasıyla: python -m hub --gelistirici)"""

from __future__ import annotations

import argparse
import sys

from PySide6.QtWidgets import QApplication

from hub.durum import SahteKaynak
from hub.pencere import AnaPencere


# Uygulamayı açar, şimdilik sahte veri kaynağını pencereye bağlar.
def main() -> int:
    ayrac = argparse.ArgumentParser(description="Kedi Merkezi")
    ayrac.add_argument("--gelistirici", action="store_true", help="Geliştirici odasını göster")
    secenekler = ayrac.parse_args()

    uygulama = QApplication(sys.argv)
    pencere = AnaPencere(gelistirici=secenekler.gelistirici)
    kaynak = SahteKaynak(parent=pencere)  # Kaan'ın gerçek kaynağı gelince burası değişecek
    kaynak.durum_geldi.connect(pencere.durum_dagit)
    pencere.show()
    kaynak.baslat()
    return uygulama.exec()


if __name__ == "__main__":
    sys.exit(main())
