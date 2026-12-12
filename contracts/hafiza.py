"""Sözleşme H: kedinin defteri (kalıcı hafıza). Beyin ile defter deposu arasındaki ortak kural.

12 Aralık (Ferhat onayı). İki taraf da bu dosyadaki modelleri kullanır, kendi Defter sınıfını yazmaz:
- Beyin (Azat, brain/): defterin İÇİNİ hesaplar (EXP, seviye, uykuculuk, alışkanlık, günlük).
- Depo (Mustafa, hafiza/): defteri SADECE saklar ve geri verir. Hesap yapmaz, değer değiştirmez.

Kurallar:
1. Tek defter biçimi bu dosyadaki `Defter`dir. Alan eklemek ya da değiştirmek sözleşme değişikliğidir
   (Ferhat onayı) ve `DEFTER_SURUMU` bir artar.
2. Zamanlar her yerde Unix zamanı (saniye, ondalıklı sayı), A ve B sözleşmelerindeki `t` gibi.
   datetime saklanmaz, saat dilimi derdi olmaz.
3. EXP ondalıklı sayıdır (ör. 12.5); depo onu yuvarlamadan, tam sayıya çevirmeden saklar.
4. Seviye beynin EXP'den hesapladığı seviyenin ADIdır (ör. "Arkadaş"); depo sadece saklar.
5. Gidiş-dönüş kuralı: kaydet(d) günlük HARİÇ her şeyi yazar, günlüğe not_ekle(n) ile tek tek not eklenir.
   İkisi de başarılıysa yukle() aynı değerleri (yazılan notlar dahil) geri verir.
6. Depo fonksiyonları asla hata fırlatmaz: yukle() -> Defter | None, kaydet() -> bool, not_ekle() -> bool.
   Defter yoksa, bozuksa ya da sürümü farklıysa yukle() None döner; kedi sıfırdan başlar.
7. Gizlilik: deftere sadece sayı ve kısa düz metin girer. Görüntü, ekran görüntüsü, ikili veri
   ya da kodlanmış dosya ASLA girmez; bu modeller böyle metni reddeder.
"""

from __future__ import annotations

import math
import re
from typing import Protocol

from pydantic import ConfigDict, Field, field_validator, model_validator

from .common import ContractModel

DEFTER_SURUMU = 1  # defterin biçimi değişirse artar; eski sürüm okunmaz
AD_SINIRI = 80  # olay adı, alışkanlık durum/tepki adı, ayar adı
METIN_SINIRI = 500  # günlük metni, ayar metni
SEBEP_SINIRI = 200  # günlük notunun sebebi
SEVIYE_SINIRI = 40  # seviye adı
GUNLUK_SINIRI = 100  # yukle() en fazla bu kadar günlük notu getirir (en yeniler)

# 64 ve daha uzun, boşluksuz harf-rakam dizisi normal cümlede olmaz; kodlanmış dosyaya benzer.
_KODLANMIS_VERI = re.compile(r"[A-Za-z0-9+/=_\-]{64,}")


# Metnin kısa, düz yazı olduğunu kontrol eder; görüntü ya da kodlanmış dosya gibi görünürse reddeder.
def duz_metin(deger: str, sinir: int) -> str:
    if len(deger) > sinir:
        raise ValueError(f"metin {sinir} karakterden uzun")
    if any(ord(c) < 32 and c not in "\n\t" for c in deger):
        raise ValueError("metinde ikili veri var")
    if "data:image" in deger.lower() or _KODLANMIS_VERI.search(deger):
        raise ValueError("metin kodlanmış dosyaya benziyor")
    return deger


class _DefterParcasi(ContractModel):
    """Defter parçalarının ortak ayarı: beyin alanları değiştirebilir, ama her değişiklik yine kontrol edilir."""

    model_config = ConfigDict(extra="forbid", frozen=False, validate_assignment=True)


class Aliskanlik(_DefterParcasi):
    """Bir durumda bir tepkinin kaç kez denendiği ve kaç kez işe yaradığı (alışkanlık defteri)."""

    durum: str = Field(min_length=1, max_length=AD_SINIRI, description='ör. "sad"')
    tepki: str = Field(min_length=1, max_length=AD_SINIRI, description='ör. "playful"')
    ise_yarama: int = Field(ge=0, description="kaç kez işe yaradı")
    deneme: int = Field(ge=0, description="kaç kez denendi")
    son_zaman: float = Field(ge=0, description="son deneme, Unix zamanı (sn)")

    # Ad alanları düz metin olmalı.
    @field_validator("durum", "tepki")
    @classmethod
    def _ad(cls, v: str) -> str:
        return duz_metin(v, AD_SINIRI)

    # İşe yarama sayısı deneme sayısını geçemez.
    @model_validator(mode="after")
    def _sayilar(self) -> "Aliskanlik":
        if self.ise_yarama > self.deneme:
            raise ValueError("ise_yarama, deneme sayısından büyük olamaz")
        return self


class GunlukNotu(_DefterParcasi):
    """Günlükteki tek satır (Bağ/Günlük sayfasında gösterilir)."""

    zaman: float = Field(ge=0, description="Unix zamanı (sn)")
    metin: str = Field(min_length=1, max_length=METIN_SINIRI)
    sebep: str = Field(default="", max_length=SEBEP_SINIRI, description="olay adı ya da kısa sebep")

    # Metinler düz yazı olmalı.
    @field_validator("metin")
    @classmethod
    def _metin(cls, v: str) -> str:
        return duz_metin(v, METIN_SINIRI)

    @field_validator("sebep")
    @classmethod
    def _sebep(cls, v: str) -> str:
        return duz_metin(v, SEBEP_SINIRI)


class Defter(_DefterParcasi):
    """Kedinin kalıcı hafızası. Değerleri sadece beyin hesaplar; depo sadece saklar."""

    surum: int = DEFTER_SURUMU
    exp: float = Field(default=0.0, ge=0, description="bağ puanı, ondalıklı (ör. 12.5)")
    seviye: str = Field(default="", max_length=SEVIYE_SINIRI, description='seviye adı, ör. "Arkadaş"')
    # Olay adı (eşyalarda "olay:eşya") -> o olayın en son EXP verdiği an (Unix sn).
    son_exp_zamani: dict[str, float] = Field(default_factory=dict)
    uykuculuk: float = Field(default=0.5, ge=0, le=1, description="0 hareketli ... 1 uykucu")
    aliskanliklar: list[Aliskanlik] = Field(default_factory=list)
    gunluk: list[GunlukNotu] = Field(default_factory=list, description="eskiden yeniye")
    ayarlar: dict[str, str | bool | int | float] = Field(default_factory=dict)

    # Sürüm bu sözleşmeninkiyle aynı olmalı; farklıysa defter okunmaz.
    @field_validator("surum")
    @classmethod
    def _surum(cls, v: int) -> int:
        if v != DEFTER_SURUMU:
            raise ValueError(f"defter sürümü {v}, beklenen {DEFTER_SURUMU}")
        return v

    @field_validator("exp", "uykuculuk")
    @classmethod
    def _sonlu(cls, v: float) -> float:
        if not math.isfinite(v):
            raise ValueError("sayı sonlu olmalı")
        return v

    @field_validator("seviye")
    @classmethod
    def _seviye(cls, v: str) -> str:
        return duz_metin(v, SEVIYE_SINIRI)

    # EXP zamanları: anahtar kısa düz metin, değer sıfır ya da pozitif Unix zamanı.
    @field_validator("son_exp_zamani")
    @classmethod
    def _zamanlar(cls, v: dict[str, float]) -> dict[str, float]:
        for anahtar, zaman in v.items():
            duz_metin(anahtar, AD_SINIRI)
            if not anahtar or not math.isfinite(zaman) or zaman < 0:
                raise ValueError("son_exp_zamani: boş ad ya da geçersiz zaman")
        return v

    # Ayarlar: ad ve metin değerler düz yazı, sayılar sonlu.
    @field_validator("ayarlar")
    @classmethod
    def _ayarlar(cls, v: dict) -> dict:
        for anahtar, deger in v.items():
            duz_metin(anahtar, AD_SINIRI)
            if isinstance(deger, str):
                duz_metin(deger, METIN_SINIRI)
            elif isinstance(deger, float) and not math.isfinite(deger):
                raise ValueError("ayar değeri sonlu olmalı")
        return v


class DefterDeposu(Protocol):
    """Defteri saklayan her depo bu üç fonksiyonu sağlar (SQLite, JSON, bellek...). Hiçbiri hata fırlatmaz."""

    # Açılışta son kaydedilen defteri döner (günlüğün en yeni GUNLUK_SINIRI notu dahil); yoksa/bozuksa None.
    def yukle(self) -> Defter | None: ...

    # Defterin günlük HARİÇ her şeyini yazar. Ya hepsi yazılır ya hiçbiri. Başarılıysa True.
    def kaydet(self, defter: Defter) -> bool: ...

    # Günlüğe tek not ekler. Başarılıysa True. ("not" Python'da özel kelime, o yüzden "not_".)
    def not_ekle(self, not_: GunlukNotu) -> bool: ...
