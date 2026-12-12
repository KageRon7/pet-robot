"""Hafıza kapısı: kedinin "defteri"ni yükleyen ve kaydeden küçük bölüm.

Beyin defterle sadece iki fonksiyon üzerinden konuşur:
  yukle()         -> Defter | None   Açılışta. Defter yoksa ya da bozuksa None (hata fırlatmaz).
  kaydet(defter)  -> bool            Bir şey değişince. Başarısız olursa False (hata fırlatmaz).

Kapının arkası değişebilir: şimdilik bellekte (BellekKapi) ya da basit bir JSON dosyasında
(JsonKapi). Mustafa'nın SQLite defteri hazır olunca aynı iki fonksiyonu sağlayan bir sınıf
yazılır; beynin geri kalanı değişmez.

Gizlilik: deftere sadece sayı ve kısa metin girer. Görüntü, fotoğraf, ekran görüntüsü asla.
Hesap tek yerde, beyinde yapılır: defter sadece saklar.
"""

from __future__ import annotations

import copy
import json
import logging
import math
import os
import tempfile
from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
from pathlib import Path

log = logging.getLogger(__name__)

DEFTER_SURUMU = 1  # defterin yapısı değişirse artır; eski sürüm okunmaz, kedi sıfırdan başlar


@dataclass
class Defter:
    """Kedinin kalıcı hafızası. Alanları sadece beyin değiştirir."""

    surum: int = DEFTER_SURUMU
    exp: float = 0.0  # bağ puanı (EXP); başlangıç değerini beyin verir (ayarlar.baslangic_exp)
    seviye: str = ""  # beynin EXP'den hesapladığı seviye; ekran göstersin diye yazılır
    # Olay adı (eşyalarda "olay:eşya") -> o olayın en son EXP verdiği an (Unix zamanı, sn).
    # "Aynı iyi olay dakikada bir" kuralı için saklanır; program yeniden açılınca kural atlatılmasın.
    son_exp_zamani: dict[str, float] = field(default_factory=dict)
    # Uyku karakteri: 0 hareketli ... 1 uykucu. Kullanıcının ilgisiyle yavaşça değişir.
    uykuculuk: float = 0.5


# --------------------------------------------------------------------------- doğrulama


def _sayi_mi(deger: object) -> bool:
    # Değer gerçek ve sonlu bir sayı mı? (True/False ve NaN/sonsuz sayılmaz)
    return isinstance(deger, (int, float)) and not isinstance(deger, bool) and math.isfinite(deger)


def sozlukten_defter(veri: object) -> Defter | None:
    """Okunan ham veriyi (sözlük) Defter'e çevirir. Bir şey yanlışsa None döner, hata fırlatmaz."""
    if not isinstance(veri, dict) or veri.get("surum") != DEFTER_SURUMU:
        return None
    exp = veri.get("exp")
    seviye = veri.get("seviye", "")
    zamanlar = veri.get("son_exp_zamani", {})
    if not _sayi_mi(exp) or not isinstance(seviye, str) or not isinstance(zamanlar, dict):
        return None
    temiz = {str(k): float(v) for k, v in zamanlar.items() if isinstance(k, str) and _sayi_mi(v)}
    uykuculuk = veri.get("uykuculuk", 0.5)  # eski defterde yoksa dengeli
    if not _sayi_mi(uykuculuk):
        uykuculuk = 0.5
    uykuculuk = max(0.0, min(1.0, float(uykuculuk)))
    return Defter(
        surum=DEFTER_SURUMU, exp=float(exp), seviye=seviye, son_exp_zamani=temiz, uykuculuk=uykuculuk
    )


def defter_sozluk(defter: Defter) -> dict:
    """Defter'i kaydedilebilir düz bir sözlüğe çevirir (JSON ya da veritabanı için)."""
    return asdict(defter)


# --------------------------------------------------------------------------- kapı


class HafizaKapisi(ABC):
    """Bütün defter türlerinin uyması gereken arayüz. Beyin sadece bunu bilir."""

    # Açılışta son kaydedilen defteri döner. Defter yoksa ya da okunamıyorsa None döner.
    @abstractmethod
    def yukle(self) -> Defter | None: ...

    # Defteri kalıcı olarak yazar. Başardıysa True, başaramadıysa False döner.
    @abstractmethod
    def kaydet(self, defter: Defter) -> bool: ...


class BellekKapi(HafizaKapisi):
    """Sahte defter: bellekte tutar, program kapanınca unutur. Testler ve varsayılan kullanım için."""

    # Boş bir bellek defteri kurar. kayit_sayisi kaç kez kaydedildiğini sayar (testler için).
    def __init__(self) -> None:
        self._veri: dict | None = None
        self.kayit_sayisi = 0

    # Kaydedilmiş sözlüğü doğrulayıp Defter olarak verir; hiç kayıt yoksa None.
    def yukle(self) -> Defter | None:
        if self._veri is None:
            return None
        return sozlukten_defter(copy.deepcopy(self._veri))

    # Defterin bir kopyasını bellekte saklar (sonradan yapılan değişiklik kaydı bozmasın).
    def kaydet(self, defter: Defter) -> bool:
        self._veri = copy.deepcopy(defter_sozluk(defter))
        self.kayit_sayisi += 1
        return True


class JsonKapi(HafizaKapisi):
    """Basit kalıcı defter: tek bir JSON dosyası. SQLite gelene kadar kullanılır."""

    # Dosya yolunu alır. Dosyanın henüz var olması gerekmez.
    def __init__(self, yol: str | os.PathLike) -> None:
        self.yol = Path(yol)

    # Dosyayı okur. Yoksa None. Bozuksa dosyayı ".bozuk" uzantısıyla kenara alır ve None döner.
    def yukle(self) -> Defter | None:
        if not self.yol.exists():
            return None
        try:
            veri = json.loads(self.yol.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, ValueError) as hata:
            log.warning("Hafıza dosyası okunamadı (%r), kedi sıfırdan başlıyor", hata)
            self._kenara_al()
            return None
        defter = sozlukten_defter(veri)
        if defter is None:
            log.warning("Hafıza dosyası bozuk ya da eski sürüm, kedi sıfırdan başlıyor")
            self._kenara_al()
        return defter

    # Önce geçici dosyaya yazar, sonra adını değiştirir: yazma yarıda kesilirse eski dosya bozulmaz.
    def kaydet(self, defter: Defter) -> bool:
        gecici = None
        try:
            self.yol.parent.mkdir(parents=True, exist_ok=True)
            fd, gecici = tempfile.mkstemp(prefix=self.yol.name, suffix=".tmp", dir=self.yol.parent)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(defter_sozluk(defter), f, ensure_ascii=False, indent=2)
            os.replace(gecici, self.yol)
            return True
        except OSError as hata:
            log.warning("Hafıza dosyası yazılamadı (%r)", hata)
            if gecici is not None:
                try:
                    os.remove(gecici)
                except OSError:
                    pass
            return False

    # Bozuk dosyayı silmek yerine yanına yedek olarak taşır (sonra incelenebilsin).
    def _kenara_al(self) -> None:
        try:
            os.replace(self.yol, self.yol.with_name(self.yol.name + ".bozuk"))
        except OSError as hata:
            log.warning("Bozuk hafıza dosyası kenara alınamadı (%r)", hata)


def varsayilan_kapi() -> HafizaKapisi:
    """Ortam değişkenine göre kapıyı seçer: HAFIZA_DOSYASI doluysa JSON, boşsa bellek.

    .env örneği:  HAFIZA_DOSYASI=veri/kedi_defteri.json
    """
    try:
        from dotenv import load_dotenv

        load_dotenv()  # router .env'i beyni içe aktardıktan sonra okuyor; burada da okuyalım
    except ImportError:
        pass
    yol = os.environ.get("HAFIZA_DOSYASI", "").strip()
    return JsonKapi(yol) if yol else BellekKapi()
