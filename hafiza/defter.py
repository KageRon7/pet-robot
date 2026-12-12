"""Kedinin kalıcı defteri (SQLite).

Beyin hesaplar, bu dosya sadece saklar. Burada puan, seviye ya da sayaç hesabı YOKTUR.
Deftere görüntü girmez: ikili veri sütunu yok, metinler kısa ve kontrol edilerek yazılır.

Kullanım:
    arsiv = SqliteDefter()
    defter = arsiv.yukle()      # None ise kedi sıfırdan başlar
    arsiv.kaydet(defter)        # günlük HARİÇ her şeyi yazar
    arsiv.not_ekle(GunlukNotu(zaman, "Bugün güldü", "smile"))

Fonksiyonlar senkrondur. Döngüyü bekletmek istemezsen:
    await asyncio.to_thread(arsiv.kaydet, defter)
"""

from __future__ import annotations

import json
import logging
import math
import re
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

log = logging.getLogger(__name__)

SURUM = 1
GUNLUK_SINIRI = 100  # yukle() en fazla bu kadar not getirir
METIN_SINIRI = 500
SEBEP_SINIRI = 200
AD_SINIRI = 80
BEKLEME_S = 1.0  # dosya başka yerde kilitliyse en fazla bu kadar beklenir
VARSAYILAN_YOL = Path(__file__).resolve().parent.parent / "veri" / "kedi_defteri.db"  # veri/ git'e girmez

# 64 ve daha uzun, boşluksuz harf-rakam dizisi normal cümlede olmaz; kodlanmış dosyaya benzer.
KODLANMIS_VERI = re.compile(r"[A-Za-z0-9+/=_\-]{64,}")

SEMA = (
    "CREATE TABLE bag (id INTEGER PRIMARY KEY CHECK (id = 1), exp INTEGER NOT NULL, seviye INTEGER NOT NULL) STRICT",
    f"CREATE TABLE son_exp_zamani (olay TEXT PRIMARY KEY CHECK (length(olay) <= {AD_SINIRI}), zaman TEXT NOT NULL) STRICT",
    f"""CREATE TABLE aliskanlik (
        durum TEXT NOT NULL CHECK (length(durum) <= {AD_SINIRI}),
        tepki TEXT NOT NULL CHECK (length(tepki) <= {AD_SINIRI}),
        ise_yarama INTEGER NOT NULL, deneme INTEGER NOT NULL, son_zaman TEXT NOT NULL,
        PRIMARY KEY (durum, tepki)) STRICT""",
    f"""CREATE TABLE gunluk (id INTEGER PRIMARY KEY, zaman TEXT NOT NULL,
        metin TEXT NOT NULL CHECK (length(metin) <= {METIN_SINIRI}),
        sebep TEXT NOT NULL CHECK (length(sebep) <= {SEBEP_SINIRI})) STRICT""",
    f"""CREATE TABLE ayar (anahtar TEXT PRIMARY KEY CHECK (length(anahtar) <= {AD_SINIRI}),
        deger TEXT NOT NULL CHECK (length(deger) <= {METIN_SINIRI})) STRICT""",
)
TABLOLAR = {"bag", "son_exp_zamani", "aliskanlik", "gunluk", "ayar"}


@dataclass
class Aliskanlik:
    """Bir durumda bir tepkinin kaç kez denendiği ve kaç kez işe yaradığı (sayıları beyin verir)."""

    durum: str
    tepki: str
    ise_yarama: int
    deneme: int
    son_zaman: datetime


@dataclass
class GunlukNotu:
    """Günlükteki tek satır."""

    zaman: datetime
    metin: str
    sebep: str = ""


@dataclass
class Defter:
    """Kedinin açılışta geri alacağı her şey."""

    exp: int = 0
    seviye: int = 0
    son_exp_zamani: dict[str, datetime] = field(default_factory=dict)
    aliskanliklar: list[Aliskanlik] = field(default_factory=list)
    gunluk: list[GunlukNotu] = field(default_factory=list)  # eskiden yeniye
    ayarlar: dict[str, str | int | float | bool] = field(default_factory=dict)
    surum: int = SURUM


class _BozukDefter(Exception):
    """Dosya okunuyor ama içi beklediğimiz gibi değil."""


# Metni kontrol eder: kısa, düz yazı olmalı. Hata mesajına metnin kendisi yazılmaz.
def _metin(deger: object, sinir: int) -> str:
    if not isinstance(deger, str):
        raise ValueError("metin bekleniyordu")
    if len(deger) > sinir:
        raise ValueError(f"metin {sinir} karakterden uzun")
    if any(ord(c) < 32 and c not in "\n\t" for c in deger):
        raise ValueError("metinde ikili veri var")
    if "data:image" in deger.lower() or KODLANMIS_VERI.search(deger):
        raise ValueError("metin kodlanmış dosyaya benziyor")
    return deger


# Sayının sıfır ya da pozitif tam sayı olduğunu kontrol eder.
def _sayi(deger: object) -> int:
    if isinstance(deger, bool) or not isinstance(deger, int) or not 0 <= deger < 2**63:
        raise ValueError("sıfır ya da pozitif tam sayı bekleniyordu")
    return deger


# Zamanı UTC metnine çevirir. Saat dilimi yazmayan zaman, bilgisayarın yerel saati sayılır.
def _zaman_yaz(zaman: datetime) -> str:
    if not isinstance(zaman, datetime):
        raise ValueError("datetime bekleniyordu")
    return zaman.astimezone(timezone.utc).isoformat()


# Defterdeki metni tekrar UTC datetime yapar.
def _zaman_oku(metin: str) -> datetime:
    return datetime.fromisoformat(metin).astimezone(timezone.utc)


# Ayar değerini kontrol edip JSON metnine çevirir (sadece metin, sayı, doğru/yanlış).
def _ayar_yaz(deger: object) -> str:
    if isinstance(deger, str):
        _metin(deger, METIN_SINIRI)
    elif not isinstance(deger, (bool, int, float)) or (isinstance(deger, float) and not math.isfinite(deger)):
        raise ValueError("ayar değeri metin, sayı ya da doğru/yanlış olmalı")
    return json.dumps(deger, ensure_ascii=False)


class SqliteDefter:
    """Defteri tek bir SQLite dosyasında tutar. Hiçbir fonksiyonu programı çökertmez."""

    # Dosya yolunu hatırlar. salt_okunur=True ise dosya yazılmaz ve yeri değiştirilmez.
    def __init__(self, yol: str | Path = VARSAYILAN_YOL, salt_okunur: bool = False):
        self.yol = Path(yol)
        self.salt_okunur = salt_okunur
        self._yazma_kapali = False  # okunamayan (ama belki sağlam) dosyanın üstüne yazmamak için

    # Açılışta son bilinenleri döner. Dosya yoksa, bozuksa ya da sürüm farklıysa None.
    def yukle(self) -> Defter | None:
        self._yazma_kapali = False
        try:
            if not self.yol.exists():
                return None
            with self._baglan() as db:
                if not self._semayi_kontrol_et(db):
                    return None  # boş dosya: henüz hiçbir şey yazılmamış
                return self._oku(db)
        except sqlite3.OperationalError as hata:
            # Kilitli ya da erişilemiyor: dosya sağlam olabilir, bu açılışta üstüne yazma.
            self._yazma_kapali = True
            log.warning("Defter şu an okunamıyor, bu oturumda yazılmayacak: %s", hata)
        except (sqlite3.DatabaseError, _BozukDefter, ValueError, TypeError) as hata:
            log.warning("Defter bozuk ya da sürümü farklı: %s", hata)
            self._kenara_al()
        except OSError as hata:
            self._yazma_kapali = True
            log.warning("Defter dosyasına erişilemedi: %s", hata)
        return None

    # Günlük dışındaki her şeyi yazar. Ya hepsi yazılır ya hiçbiri. Başarılıysa True.
    def kaydet(self, defter: Defter) -> bool:
        try:
            # Önce her şeyi kontrol et: tek hatalı alan varsa deftere hiç dokunma.
            bag = (_sayi(defter.exp), _sayi(defter.seviye))
            zamanlar = [(_metin(o, AD_SINIRI), _zaman_yaz(z)) for o, z in defter.son_exp_zamani.items()]
            aliskanliklar = [
                (_metin(a.durum, AD_SINIRI), _metin(a.tepki, AD_SINIRI),
                 _sayi(a.ise_yarama), _sayi(a.deneme), _zaman_yaz(a.son_zaman))
                for a in defter.aliskanliklar
            ]
            ayarlar = [(_metin(k, AD_SINIRI), _ayar_yaz(v)) for k, v in defter.ayarlar.items()]
        except (ValueError, TypeError, AttributeError) as hata:
            log.warning("Defter yazılmadı: %s", hata)
            return False

        # Günlük hariç bütün tabloları yeniler; _islem bunu tek transaction içinde çalıştırır.
        def yaz(db: sqlite3.Connection) -> None:
            db.execute("INSERT OR REPLACE INTO bag VALUES (1, ?, ?)", bag)
            db.execute("DELETE FROM son_exp_zamani")
            db.executemany("INSERT INTO son_exp_zamani VALUES (?, ?)", zamanlar)
            db.execute("DELETE FROM aliskanlik")
            db.executemany("INSERT INTO aliskanlik VALUES (?, ?, ?, ?, ?)", aliskanliklar)
            db.execute("DELETE FROM ayar")
            db.executemany("INSERT INTO ayar VALUES (?, ?)", ayarlar)

        return self._islem(yaz)

    # Günlüğe tek not ekler. Başarılıysa True. ("not" Python'da özel kelime, o yüzden "not_".)
    def not_ekle(self, not_: GunlukNotu) -> bool:
        try:
            satir = (_zaman_yaz(not_.zaman), _metin(not_.metin, METIN_SINIRI), _metin(not_.sebep, SEBEP_SINIRI))
        except (ValueError, TypeError, AttributeError) as hata:
            log.warning("Not yazılmadı: %s", hata)
            return False
        return self._islem(lambda db: db.execute("INSERT INTO gunluk (zaman, metin, sebep) VALUES (?, ?, ?)", satir))

    # Bağlantı açar, iş bitince mutlaka kapatır (Windows'ta açık dosya taşınamaz).
    @contextmanager
    def _baglan(self):
        if self.salt_okunur:
            db = sqlite3.connect(self.yol.resolve().as_uri() + "?mode=ro", uri=True, timeout=BEKLEME_S)
        else:
            db = sqlite3.connect(self.yol, timeout=BEKLEME_S)
        try:
            yield db
        finally:
            db.close()

    # Yazma işini tek bir transaction içinde yapar; hata olursa hiçbir şey değişmez.
    def _islem(self, yaz) -> bool:
        if self.salt_okunur or self._yazma_kapali:
            log.warning("Defter yazmaya kapalı")
            return False
        try:
            self.yol.parent.mkdir(parents=True, exist_ok=True)
            self._bozuksa_kenara_al()
            if self._yazma_kapali:
                return False
            with self._baglan() as db, db:  # içteki "db": sonunda commit, hatada rollback
                db.execute("BEGIN IMMEDIATE")
                if not self._semayi_kontrol_et(db):
                    for komut in SEMA:
                        db.execute(komut)
                    db.execute(f"PRAGMA user_version = {SURUM}")
                yaz(db)
            return True
        except (sqlite3.Error, _BozukDefter, OSError, OverflowError) as hata:
            log.warning("Defter yazılamadı: %s", hata)
            return False

    # Yazmadan önce: dosya bozuksa kenara alır ki yenisi açılabilsin.
    def _bozuksa_kenara_al(self) -> None:
        if not self.yol.exists():
            return
        try:
            with self._baglan() as db:
                self._semayi_kontrol_et(db)
        except sqlite3.OperationalError:
            return  # kilitli olabilir; yazma denemesi kendi hatasını verir
        except (sqlite3.DatabaseError, _BozukDefter):
            self._kenara_al()

    # Boş dosyada False, sağlam defterde True döner; başka her durumda hata fırlatır.
    def _semayi_kontrol_et(self, db: sqlite3.Connection) -> bool:
        surum = db.execute("PRAGMA user_version").fetchone()[0]
        tablolar = {s[0] for s in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        if surum == 0 and not tablolar:
            return False
        if surum != SURUM or not TABLOLAR <= tablolar:
            raise _BozukDefter(f"beklenen sürüm {SURUM}, bulunan {surum}")
        return True

    # Tabloları okuyup Defter nesnesi kurar. Henüz bağ satırı yoksa None.
    def _oku(self, db: sqlite3.Connection) -> Defter | None:
        bag = db.execute("SELECT exp, seviye FROM bag WHERE id = 1").fetchone()
        if bag is None:
            return None
        notlar = db.execute(
            "SELECT zaman, metin, sebep FROM gunluk ORDER BY id DESC LIMIT ?", (GUNLUK_SINIRI,)
        ).fetchall()
        return Defter(
            exp=bag[0],
            seviye=bag[1],
            son_exp_zamani={o: _zaman_oku(z) for o, z in db.execute("SELECT olay, zaman FROM son_exp_zamani")},
            aliskanliklar=[
                Aliskanlik(d, t, i, n, _zaman_oku(z))
                for d, t, i, n, z in db.execute("SELECT * FROM aliskanlik ORDER BY durum, tepki")
            ],
            gunluk=[GunlukNotu(_zaman_oku(z), m, s) for z, m, s in reversed(notlar)],
            ayarlar={k: json.loads(v) for k, v in db.execute("SELECT anahtar, deger FROM ayar")},
        )

    # Sorunlu dosyayı silmeden yeniden adlandırır; olmazsa üstüne yazmayı kapatır.
    def _kenara_al(self) -> None:
        if self.salt_okunur:
            return
        damga = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f")
        yedek = self.yol.with_name(f"{self.yol.stem}.bozuk-{damga}{self.yol.suffix}")
        try:
            self.yol.rename(yedek)
            # Yarım kalmış işlem dosyası varsa o da gitsin; yoksa yeni deftere karışabilir.
            gunce = self.yol.with_name(self.yol.name + "-journal")
            if gunce.exists():
                gunce.rename(yedek.with_name(yedek.name + "-journal"))
            log.warning("Eski defter şuraya alındı: %s", yedek)
        except OSError as hata:
            self._yazma_kapali = True
            log.warning("Eski defter taşınamadı, bu oturumda yazılmayacak: %s", hata)
