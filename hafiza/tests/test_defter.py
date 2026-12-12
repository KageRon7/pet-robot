# SqliteDefter testleri: gidiş-dönüş, bozuk dosya, yarım yazma, günlük sayfası.
import sqlite3

from contracts import Aliskanlik, Defter, GunlukNotu
from hafiza import SqliteDefter
from hafiza.sayfalar import gunluk_metni

T = 1765540000.25  # Unix saniyesi


# Testlerde kullanılan dolu bir defter (günlüksüz).
def ornek() -> Defter:
    return Defter(
        exp=12.5,
        seviye="Arkadaş",
        son_exp_zamani={"smile": T, "object_shown:cup": T + 0.125},
        uykuculuk=0.537,
        aliskanliklar=[  # bilerek alfabetik değil: sıra da korunmalı
            Aliskanlik(durum="yawn", tepki="sleepy", ise_yarama=3, deneme=5, son_zaman=T),
            Aliskanlik(durum="sad", tepki="playful", ise_yarama=0, deneme=1, son_zaman=T + 0.1),
        ],
        ayarlar={"ses": False, "tema": "gece", "hiz": 1.0, "sayi": 3},
    )


# Geçici klasörde yeni bir arşiv açar.
def arsiv(tmp_path) -> SqliteDefter:
    return SqliteDefter(tmp_path / "kedi.db")


# Dosya yoksa None döner ve dosya oluşturulmaz.
def test_dosya_yoksa_none(tmp_path):
    assert arsiv(tmp_path).yukle() is None
    assert not (tmp_path / "kedi.db").exists()


# Kaydedilen defter, notlarıyla birlikte, yeni oturumda birebir aynı çıkar.
def test_gidis_donus_birebir(tmp_path):
    d = ornek()
    notlar = [GunlukNotu(zaman=T, metin="Bugün bana el salladı", sebep="hand_wave")]
    assert arsiv(tmp_path).kaydet(d)
    assert arsiv(tmp_path).not_ekle(notlar[0])
    geri = arsiv(tmp_path).yukle()
    assert geri == d.model_copy(update={"gunluk": notlar})
    assert geri.to_json() == d.model_copy(update={"gunluk": notlar}).to_json()  # türler de aynı (1.0 ile 1 ayrı)


# kaydet günlüğe dokunmaz; yukle son 100 notu eskiden yeniye getirir.
def test_gunluk_son_100(tmp_path):
    a = arsiv(tmp_path)
    a.kaydet(ornek())
    for i in range(105):
        assert a.not_ekle(GunlukNotu(zaman=T + i, metin=f"not {i}", sebep="smile"))
    a.kaydet(ornek())
    notlar = a.yukle().gunluk
    assert len(notlar) == 100
    assert (notlar[0].metin, notlar[-1].metin) == ("not 5", "not 104")


# Bozuk dosya: None döner, eski dosya silinmez, yenisi yazılabilir.
def test_bozuk_dosya(tmp_path):
    (tmp_path / "kedi.db").write_bytes(b"bu bir veritabani degil" * 100)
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


# Sürüm numarası aynı ama sütunlar farklıysa da dosya kenara alınır.
def test_sutunlar_farkli(tmp_path):
    a = arsiv(tmp_path)
    a.kaydet(ornek())
    db = sqlite3.connect(a.yol)
    db.execute("ALTER TABLE bag DROP COLUMN uykuculuk")
    db.close()
    assert a.yukle() is None
    assert len(list(tmp_path.glob("kedi.bozuk-*.db"))) == 1


# Yazmanın ortasında hata olursa eski kayıt aynen kalır.
def test_yazma_ya_hep_ya_hic(tmp_path):
    a = arsiv(tmp_path)
    a.kaydet(ornek())
    yeni = ornek()
    yeni.exp = 999.0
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


# Günlük sayfası notu gösterir; puan ve seviye göstermez.
def test_gunluk_sayfasi(tmp_path):
    a = arsiv(tmp_path)
    a.kaydet(ornek())
    a.not_ekle(GunlukNotu(zaman=T, metin="Bugün güldü", sebep="smile"))
    metin = gunluk_metni(a.yukle())
    assert "Bugün güldü  (smile)" in metin
    assert "12.5" not in metin and "Arkadaş" not in metin
    assert gunluk_metni(None) == "Henüz not yok."
