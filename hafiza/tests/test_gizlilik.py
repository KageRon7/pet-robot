# Gizlilik testi: deftere görüntü, fotoğraf ya da ekran görüntüsü girmediğini kontrol eder.
import base64
import re
import sqlite3
import struct
import zlib
from datetime import datetime, timezone
from pathlib import Path

import pytest

from hafiza import Aliskanlik, Defter, GunlukNotu, SqliteDefter

T = datetime(2026, 12, 12, tzinfo=timezone.utc)
KOK = Path(__file__).resolve().parents[2]


# Gerçek bir PNG üretir (64x64 gri), ekran görüntüsü yerine geçer.
def png() -> bytes:
    def parca(tur: bytes, veri: bytes) -> bytes:
        return struct.pack(">I", len(veri)) + tur + veri + struct.pack(">I", zlib.crc32(tur + veri))

    satirlar = b"".join(b"\0" + bytes((x * y) % 256 for x in range(64)) for y in range(64))
    return (b"\x89PNG\r\n\x1a\n" + parca(b"IHDR", struct.pack(">IIBBBBB", 64, 64, 8, 0, 0, 0, 0))
            + parca(b"IDAT", zlib.compress(satirlar)) + parca(b"IEND", b""))


JPEG = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00" + bytes(range(256)) + b"\xff\xd9"

YUKLER = [
    png(),
    JPEG,
    base64.b64encode(png()).decode(),
    base64.encodebytes(JPEG).decode(),  # satırlara bölünmüş hâli
    "data:image/png;base64," + base64.b64encode(png()).decode(),
    "data:image/png;base64,iVBOR",  # küçük parça
    png().hex(),
    png().decode("latin-1"),
]


# Görüntü hangi metin alanından denenirse denensin yazılmaz.
@pytest.mark.parametrize("yuk", YUKLER)
def test_goruntu_hicbir_alana_girmez(tmp_path, yuk):
    a = SqliteDefter(tmp_path / "kedi.db")
    assert a.kaydet(Defter())
    assert not a.not_ekle(GunlukNotu(T, yuk))
    assert not a.not_ekle(GunlukNotu(T, "not", yuk))
    for defter in (
        Defter(exp=yuk),
        Defter(son_exp_zamani={"x": yuk}),
        Defter(aliskanliklar=[Aliskanlik(yuk, "t", 0, 0, T)]),
        Defter(aliskanliklar=[Aliskanlik("d", yuk, 0, 0, T)]),
        Defter(ayarlar={"foto": yuk}),
    ):
        assert not a.kaydet(defter)
    assert a.yukle() == Defter()


# Tablolarda ikili veri sütunu yok ve STRICT olduğu için zorla da yazılamaz.
def test_tablolarda_ikili_veri_yok(tmp_path):
    a = SqliteDefter(tmp_path / "kedi.db")
    a.kaydet(Defter())
    db = sqlite3.connect(a.yol)
    for (tablo,) in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall():
        turler = {s[2] for s in db.execute(f"PRAGMA table_info({tablo})")}
        assert turler <= {"TEXT", "INTEGER"}, tablo
    with pytest.raises(sqlite3.Error):
        db.execute("INSERT INTO gunluk (zaman, metin, sebep) VALUES ('z', ?, '')", (png(),))
    db.close()


# Projedeki hiçbir Python dosyası resim, video ya da ekran görüntüsü kaydeden bir çağrı içermez.
def test_kodda_goruntu_kaydi_yok():
    yasak = re.compile(r"\b(imwrite|VideoWriter|ImageGrab|grabWindow|grabScreen)\b")
    atla = {".venv", "venv", "tests", ".git"}
    bulunan = [
        str(dosya.relative_to(KOK))
        for dosya in KOK.rglob("*.py")
        if not atla & set(dosya.relative_to(KOK).parts) and yasak.search(dosya.read_text(encoding="utf-8", errors="ignore"))
    ]
    assert bulunan == []
