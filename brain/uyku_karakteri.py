"""Uyku karakteri: kedinin ne kadar uykucu olduğu, kullanıcının ilgisiyle şekillenir.

Zar yok, kullanıcı seçmiyor. Her kedi "dengeli" (uykuculuk 0.5) başlar:
  - Kullanıcı kediyle çok ilgileniyorsa kedi zamanla daha az uyur (uykuculuk 0'a doğru).
  - Pek ilgilenmiyorsa kedi zamanla daha çok uyur (uykuculuk 1'e doğru).
Uykuculuk defterde saklanır, yani kedi kapanıp açılınca karakterini hatırlar.
Her şekerlemenin başında bir kez, küçük bir adımla güncellenir; kedi bir günde karakter değiştirmez.
"""

from __future__ import annotations

from typing import NamedTuple

from brain.ayarlar import Ayarlar


class SekerlemeProfili(NamedTuple):
    """Uykuculuğa göre hesaplanmış şekerleme ayarları."""

    aralik_s: tuple[float, float]  # bu kadar uyanık kalınca şekerleme başlar (rastgele)
    oran: float  # uyku süresi = uyanık süre × oran
    en_az_s: float
    en_cok_s: float


def _carpan(uykuculuk: float, hareketli: float, uykucu: float) -> float:
    # 0.5'te 1 (bugünkü ayar), 0'da "hareketli" çarpanı, 1'de "uykucu" çarpanı; arası doğrusal.
    u = max(0.0, min(1.0, uykuculuk))
    if u < 0.5:
        return 1.0 + (0.5 - u) / 0.5 * (hareketli - 1.0)
    return 1.0 + (u - 0.5) / 0.5 * (uykucu - 1.0)


def profil(uykuculuk: float, ay: Ayarlar) -> SekerlemeProfili:
    """Uykuculuk değerinden şekerleme ayarlarını hesaplar. 0.5 = ayarlar.py'deki sekerleme_* değerleri."""
    h, u = ay.hareketli_carpanlar, ay.uykucu_carpanlar  # (aralık, oran, en az, en çok)
    c = [_carpan(uykuculuk, h[i], u[i]) for i in range(4)]
    return SekerlemeProfili(
        aralik_s=(ay.sekerleme_aralik_s[0] * c[0], ay.sekerleme_aralik_s[1] * c[0]),
        oran=ay.sekerleme_orani * c[1],
        en_az_s=ay.sekerleme_en_az_s * c[2],
        en_cok_s=ay.sekerleme_en_cok_s * c[3],
    )


def uykuculugu_guncelle(uykuculuk: float, ilgi_sayisi: int, uyanik_s: float, ay: Ayarlar) -> tuple[float, str]:
    """Son uyanık dönemdeki ilgiye bakıp uykuculuğu biraz kaydırır. (yeni değer, sebep metni) döner.

    ilgi_sayisi: bu dönemde kedinin tepki verdiği iyi olay sayısı (gülümseme, el sallama...).
    uyanik_s:    bu dönemde kullanıcı masadayken kedinin uyanık geçirdiği süre.
    Saatte ay.ilgi_hedef_saatlik kadar ilgi "normal" sayılır: uykuculuk değişmez.
    """
    saat = uyanik_s / 3600.0
    if saat < 0.1:
        return uykuculuk, ""  # çok kısa dönem: karar vermek için yetersiz
    oran = ilgi_sayisi / saat
    hedef = ay.ilgi_hedef_saatlik
    fark = max(-1.0, min(1.0, (hedef - oran) / hedef))  # artı: az ilgi, eksi: çok ilgi
    yeni = round(max(0.0, min(1.0, uykuculuk + ay.uykuculuk_adim * fark)), 4)
    if fark >= 0.5:
        sebep = "az ilgi gördü, uykucu oluyor"
    elif fark <= -0.5:
        sebep = "çok ilgi gördü, daha az uyuyor"
    else:
        sebep = ""
    return yeni, sebep


def karakter_adi(uykuculuk: float) -> str:
    """Ekranda gösterilecek kısa karakter adı (sayı gösterilmez)."""
    if uykuculuk < 0.3:
        return "hareketli"
    if uykuculuk > 0.7:
        return "uykucu"
    return "dengeli"
