"""Pencere ekransız modda açılıyor ve durumu bütün odalara dağıtıyor mu?"""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402

pytest.importorskip("PySide6.QtWidgets")  # Qt yüklenemeyen makinede atla

from PySide6.QtWidgets import QApplication  # noqa: E402

from hub.durum import KediDurumu  # noqa: E402
from hub.pencere import AnaPencere  # noqa: E402


# Geliştirici modunda 4 oda olmalı ve bir durum hatasız dağıtılmalı.
def test_pencere_acilir_ve_dagitir():
    _ = QApplication.instance() or QApplication([])
    p = AnaPencere(gelistirici=True)
    assert len(p.odalar) == 4
    p.durum_dagit(KediDurumu(duygu="happy", siddet=0.8, neden="deneme"))
    assert "happy" in p.odalar[0].bilgi.text()
