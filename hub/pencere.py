"""Ana pencere: solda oda düğmeleri, sağda seçilen oda."""

from __future__ import annotations

from PySide6.QtWidgets import QHBoxLayout, QMainWindow, QPushButton, QStackedWidget, QVBoxLayout, QWidget

from hub.durum import KediDurumu
from hub.sayfalar import Sayfa
from hub.sayfalar.ev import EvSayfasi
from hub.sayfalar.gelistirici import GelistiriciSayfasi
from hub.sayfalar.ozellestirme import OzellestirmeSayfasi
from hub.sayfalar.statlar import StatlarSayfasi


class AnaPencere(QMainWindow):
    """Kedi Merkezi'nin penceresi. Gelen her durumu bütün odalara dağıtır."""

    # Pencereyi ve odaları kurar. gelistirici=True ise gizli oda da görünür.
    def __init__(self, gelistirici: bool = False) -> None:
        super().__init__()
        self.setWindowTitle("Kedi Merkezi")
        self.resize(1100, 720)

        odalar: list[Sayfa] = [EvSayfasi(), StatlarSayfasi(), OzellestirmeSayfasi()]
        if gelistirici:
            odalar.append(GelistiriciSayfasi())
        self.odalar = odalar

        self.yigin = QStackedWidget()
        menu = QVBoxLayout()
        for sira, oda in enumerate(odalar):
            self.yigin.addWidget(oda)
            dugme = QPushButton(oda.baslik)
            dugme.setMinimumHeight(44)
            dugme.clicked.connect(lambda _=False, s=sira: self.yigin.setCurrentIndex(s))
            menu.addWidget(dugme)
        menu.addStretch(1)

        govde = QWidget()
        duzen = QHBoxLayout(govde)
        duzen.addLayout(menu)
        duzen.addWidget(self.yigin, 1)
        self.setCentralWidget(govde)

    # Yeni durumu bütün odalara iletir. Bir oda hata verirse diğerleri çalışmaya devam eder.
    def durum_dagit(self, durum: KediDurumu) -> None:
        for oda in self.odalar:
            try:
                oda.durum_guncelle(durum)
            except Exception as hata:  # bir odanın hatası uygulamayı düşürmesin
                print(f"[Kedi Merkezi] {oda.baslik} odası hata verdi: {hata}")
