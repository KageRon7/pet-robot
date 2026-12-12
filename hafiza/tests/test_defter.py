# SqliteDefter testleri: kaydet/yükle, bozuk dosya, yarım yazma, sayfalar.
import sqlite3
from datetime import datetime, timedelta, timezone

from hafiza import Aliskanlik, Defter, GunlukNotu, SqliteDefter
from hafiza.sayfalar import bag_metni, gunluk_metni

T = datetime(2026, 12, 12, 12, 0, tzinfo=timezone.utc)


# Testlerde kullanılan dolu bir defter.
def ornek() -> Defter:
    return Defter(
        exp=40,
        seviye=2,
        son_exp_zamani={"smile": T},
        aliskanliklar=[Aliskanlik("yawn", "esneme_taklidi", 3, 5, T)],
        ayarlar={"ses": False, "ad": "Pamuk", "hiz": 1.5},
    )


# Geçici klasörde yeni bir arşiv açar.
def arsiv(tmp_path) -> SqliteDefter:
    return SqliteDefter(tmp_path / "kedi.db")


# Dosya yoksa None döner ve dosya oluşturulmaz.
def test_dosya_yoksa_none(tmp_path):
    assert arsiv(tmp_path).yukle() is None
    assert not (tmp_path / "kedi.db").exists()


# Yazılan her şey yeni bir oturumda aynen geri gelir.
def test_kaydet_yukle(tmp_path):
    assert arsiv(tmp_path).kaydet(ornek())
    assert arsiv(tmp_path).yukle() == ornek()


# Saat dilimli zaman UTC olarak geri döner.
def test_zaman_utc(tmp_path):
    defter = Defter(son_exp_zamani={"smile": T.astimezone(timezone(timedelta(hours=3)))})
    arsiv(tmp_path).kaydet(defter)
    zaman = arsiv(tmp_path).yukle().son_exp_zamani["smile"]
    assert zaman == T and zaman.utcoffset() == timedelta(0)


# kaydet günlüğe dokunmaz; yukle son 100 notu eskiden yeniye getirir.
def test_gunluk_son_100(tmp_path):
    a = arsiv(tmp_path)
    a.kaydet(ornek())
    for i in range(105):
        assert a.not_ekle(GunlukNotu(T + timedelta(minutes=i), f"not {i}", "smile"))
    a.kaydet(ornek())
    notlar = a.yukle().gunluk
    assert len(notlar) == 100
    assert (notlar[0].metin, notlar[-1].metin) == ("not 5", "not 104")


# Bozuk dosya: None döner, eski dosya silinmez, yenisi yazılabilir.
def test_bozuk_dosya(tmp_path):
    yol = tmp_path / "kedi.db"
    yol.write_bytes(b"bu bir veritabani degil" * 100)
    a = arsiv(tmp_path)
    assert a.yukle() is None
    assert len(list(tmp_path.glob("kedi.bozuk-*.db"))) == 1
    assert a.kaydet(ornek()) and a.yukle() == ornek()


# yukle çağrılmadan yazılsa bile bozuk dosya kenara alınır.
def test_bozuk_dosyaya_dogrudan_yazma(tmp_path):
    (tmp_path / "kedi.db").write_bytes(b"x" * 500)
    assert arsiv(tmp_path).kaydet(ornek())
    assert len(list(tmp_path.glob("kedi.bozuk-*.db"))) == 1


# Sürüm uyuşmuyorsa None döner ve eski dosya saklanır.
def test_surum_farkli(tmp_path):
    a = arsiv(tmp_path)
    a.kaydet(ornek())
    db = sqlite3.connect(a.yol)
    db.execute("PRAGMA user_version = 99")
    db.close()
    assert a.yukle() is None
    assert len(list(tmp_path.glob("kedi.bozuk-*.db"))) == 1


# Yazmanın ortasında hata olursa eski kayıt aynen kalır.
def test_yazma_ya_hep_ya_hic(tmp_path):
    a = arsiv(tmp_path)
    a.kaydet(ornek())
    yeni = ornek()
    yeni.exp = 999
    yeni.aliskanliklar = yeni.aliskanliklar * 2  # aynı anahtar iki kez: veritabanı reddeder
    assert not a.kaydet(yeni)
    assert a.yukle() == ornek()


# Dosya kilitliyse None döner ve sağlam kaydın üstüne sıfır yazılmaz.
def test_kilitli_dosya_ezilmez(tmp_path):
    a = arsiv(tmp_path)
    a.kaydet(ornek())
    kilit = sqlite3.connect(a.yol)
    kilit.execute("BEGIN EXCLUSIVE")
    assert a.yukle() is None
    kilit.close()
    assert not a.kaydet(Defter())
    assert a.yukle() == ornek()


# Salt okunur arşiv yazmaz ve bozuk dosyayı yerinden oynatmaz.
def test_salt_okunur(tmp_path):
    yol = tmp_path / "kedi.db"
    yol.write_bytes(b"bozuk" * 100)
    a = SqliteDefter(yol, salt_okunur=True)
    assert a.yukle() is None and not a.kaydet(ornek())
    assert yol.read_bytes() == b"bozuk" * 100


# Sayfalar beynin verdiği sayıları aynen gösterir.
def test_sayfalar(tmp_path):
    a = arsiv(tmp_path)
    a.kaydet(ornek())
    a.not_ekle(GunlukNotu(T, "Bugün güldü", "smile"))
    defter = a.yukle()
    assert "Seviye: 2" in bag_metni(defter) and "3 / 5" in bag_metni(defter)
    assert "Bugün güldü  (smile)" in gunluk_metni(defter)
    assert bag_metni(None) and gunluk_metni(None)
