"""Kedinin kalıcı defteri (SQLite).

Beyin hesaplar, bu dosya sadece saklar. Burada puan, seviye ya da sayaç hesabı YOKTUR.
Defterin biçimi sözleşme H'dedir (contracts/hafiza.py): Defter, Aliskanlik, GunlukNotu oradan gelir.
Deftere görüntü girmez: ikili veri sütunu yok, metinler sözleşmenin kontrolünden geçer.

Kullanım:
    arsiv = SqliteDefter()
    defter = arsiv.yukle()      # None ise kedi sıfırdan başlar
    arsiv.kaydet(defter)        # günlük HARİÇ her şeyi yazar
    arsiv.not_ekle(GunlukNotu(zaman=time.time(), metin="Bugün güldü", sebep="smile"))

Fonksiyonlar senkrondur. Döngüyü bekletmek istemezsen:
    await asyncio.to_thread(arsiv.kaydet, defter)
"""

from __future__ import annotations

import json
import logging
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from contracts.hafiza import (
    AD_SINIRI,
    DEFTER_SURUMU,
    GUNLUK_SINIRI,
    METIN_SINIRI,
    SEBEP_SINIRI,
    SEVIYE_SINIRI,
    Aliskanlik,
    Defter,
    GunlukNotu,
)

log = logging.getLogger(__name__)

BEKLEME_S = 1.0  # dosya başka yerde kilitliyse en fazla bu kadar beklenir
VARSAYILAN_YOL = Path(__file__).resolve().parent.parent / "veri" / "kedi_defteri.db"  # veri/ git'e girmez

SEMA = (
    f"""CREATE TABLE bag (id INTEGER PRIMARY KEY CHECK (id = 1), exp REAL NOT NULL,
        seviye TEXT NOT NULL CHECK (length(seviye) <= {SEVIYE_SINIRI}), uykuculuk REAL NOT NULL) STRICT""",
    f"CREATE TABLE son_exp_zamani (olay TEXT PRIMARY KEY CHECK (length(olay) <= {AD_SINIRI}), zaman REAL NOT NULL) STRICT",
    f"""CREATE TABLE aliskanlik (
        durum TEXT NOT NULL CHECK (length(durum) <= {AD_SINIRI}),
        tepki TEXT NOT NULL CHECK (length(tepki) <= {AD_SINIRI}),
        ise_yarama INTEGER NOT NULL, deneme INTEGER NOT NULL, son_zaman REAL NOT NULL,
        PRIMARY KEY (durum, tepki)) STRICT""",
    f"""CREATE TABLE gunluk (id INTEGER PRIMARY KEY, zaman REAL NOT NULL,
        metin TEXT NOT NULL CHECK (length(metin) <= {METIN_SINIRI}),
        sebep TEXT NOT NULL CHECK (length(sebep) <= {SEBEP_SINIRI})) STRICT""",
    f"""CREATE TABLE ayar (anahtar TEXT PRIMARY KEY CHECK (length(anahtar) <= {AD_SINIRI}),
        deger TEXT NOT NULL CHECK (length(deger) <= {METIN_SINIRI})) STRICT""",
)
SUTUNLAR = {  # açılışta dosyanın bu yapıda olduğu kontrol edilir
    "bag": {"id": "INTEGER", "exp": "REAL", "seviye": "TEXT", "uykuculuk": "REAL"},
    "son_exp_zamani": {"olay": "TEXT", "zaman": "REAL"},
    "aliskanlik": {"durum": "TEXT", "tepki": "TEXT", "ise_yarama": "INTEGER", "deneme": "INTEGER", "son_zaman": "REAL"},
    "gunluk": {"id": "INTEGER", "zaman": "REAL", "metin": "TEXT", "sebep": "TEXT"},
    "ayar": {"anahtar": "TEXT", "deger": "TEXT"},
}


class _BozukDefter(Exception):
    """Dosya okunuyor ama içi beklediğimiz gibi değil."""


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
            # Liste ve sözlük içine sonradan eklenenler kontrolden kaçabilir, o yüzden baştan doğrula.
            d = Defter.model_validate(defter.model_dump(warnings=False))
        except (ValueError, TypeError, AttributeError) as hata:
            log.warning("Defter yazılmadı, sözleşmeye uymuyor (%s)", type(hata).__name__)
            return False

        # Günlük hariç bütün tabloları yeniler; _islem bunu tek transaction içinde çalıştırır.
        def yaz(db: sqlite3.Connection) -> None:
            db.execute("INSERT OR REPLACE INTO bag VALUES (1, ?, ?, ?)", (d.exp, d.seviye, d.uykuculuk))
            db.execute("DELETE FROM son_exp_zamani")
            db.executemany("INSERT INTO son_exp_zamani VALUES (?, ?)", d.son_exp_zamani.items())
            db.execute("DELETE FROM aliskanlik")
            db.executemany(
                "INSERT INTO aliskanlik VALUES (?, ?, ?, ?, ?)",
                [(a.durum, a.tepki, a.ise_yarama, a.deneme, a.son_zaman) for a in d.aliskanliklar],
            )
            db.execute("DELETE FROM ayar")
            db.executemany(
                "INSERT INTO ayar VALUES (?, ?)",
                [(k, json.dumps(v, ensure_ascii=False)) for k, v in d.ayarlar.items()],
            )

        return self._islem(yaz)

    # Günlüğe tek not ekler. Başarılıysa True. ("not" Python'da özel kelime, o yüzden "not_".)
    def not_ekle(self, not_: GunlukNotu) -> bool:
        try:
            n = GunlukNotu.model_validate(not_.model_dump(warnings=False))
        except (ValueError, TypeError, AttributeError) as hata:
            log.warning("Not yazılmadı, sözleşmeye uymuyor (%s)", type(hata).__name__)
            return False
        satir = (n.zaman, n.metin, n.sebep)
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
                    db.execute(f"PRAGMA user_version = {DEFTER_SURUMU}")
                yaz(db)
            return True
        except (sqlite3.Error, _BozukDefter, OSError, OverflowError, UnicodeError) as hata:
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
        if surum != DEFTER_SURUMU or not SUTUNLAR.keys() <= tablolar:
            raise _BozukDefter(f"beklenen sürüm {DEFTER_SURUMU}, bulunan {surum}")
        for tablo, sutunlar in SUTUNLAR.items():
            if {s[1]: s[2] for s in db.execute(f"PRAGMA table_info({tablo})")} != sutunlar:
                raise _BozukDefter(f"{tablo} tablosunun yapısı farklı")
        return True

    # Tabloları okuyup Defter nesnesi kurar. Henüz bağ satırı yoksa None.
    def _oku(self, db: sqlite3.Connection) -> Defter | None:
        bag = db.execute("SELECT exp, seviye, uykuculuk FROM bag WHERE id = 1").fetchone()
        if bag is None:
            return None
        notlar = db.execute(
            "SELECT zaman, metin, sebep FROM gunluk ORDER BY id DESC LIMIT ?", (GUNLUK_SINIRI,)
        ).fetchall()
        return Defter(
            exp=bag[0],
            seviye=bag[1],
            uykuculuk=bag[2],
            son_exp_zamani=dict(db.execute("SELECT olay, zaman FROM son_exp_zamani")),
            aliskanliklar=[  # yazıldığı sırayla gelir, yoksa geri okunan liste farklı görünür
                Aliskanlik(durum=d, tepki=t, ise_yarama=i, deneme=n, son_zaman=z)
                for d, t, i, n, z in db.execute("SELECT * FROM aliskanlik ORDER BY rowid")
            ],
            gunluk=[GunlukNotu(zaman=z, metin=m, sebep=s) for z, m, s in reversed(notlar)],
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
