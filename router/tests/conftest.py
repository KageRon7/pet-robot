"""router testleri için ortak ayarlar (pytest bu dosyayı kendiliğinden okur)."""

import pytest

from router import avatar_gonderici


# Testler sırasında avatara gerçek UDP paketi gitmesin: bilgisayarda avatar açıksa testler
# onu oynatmasın diye her testte "kapalı avatar" kullanılır. Avatar testleri kendi göndericisini kurar.
@pytest.fixture(autouse=True)
def avatar_kapali():
    avatar_gonderici.avatar_ayarla(avatar_gonderici.KapaliAvatar())
    yield
    avatar_gonderici.avatar_ayarla(None)