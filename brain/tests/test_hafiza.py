# Hafıza kapısı testleri: defter yükleniyor, kaydediliyor; yoksa ya da bozuksa beyin çökmüyor.
# Çalıştırma (repo kökünden):  python -m pytest brain/tests/test_hafiza.py

import json

from brain.davranis import DavranisBeyni
from brain.hafiza import (
    DEFTER_SURUMU,
    BellekKapi,
    Defter,
    HafizaKapisi,
    JsonKapi,
    sozlukten_defter,
    varsayilan_kapi,
)
from brain.tests.test_davranis import b1, kesin


# Her zaman hata fırlatan kapı: Mustafa'nın veritabanı bozulursa ne olur, onu dener.
class PatlayanKapi(HafizaKapisi):
    def yukle(self):
        raise RuntimeError("veritabanı açılmadı")

    def kaydet(self, defter):
        raise RuntimeError("disk dolu")


# ---------------------------------------------------------------- bellek kapısı

def test_bellek_kapi_bos_baslar():
    assert BellekKapi().yukle() is None


def test_bellek_kapi_kaydet_yukle():
    kapi = BellekKapi()
    assert kapi.kaydet(Defter(exp=42.5, seviye="Tanıdık", son_exp_zamani={"smile": 100.0}))
    d = kapi.yukle()
    assert d.exp == 42.5 and d.seviye == "Tanıdık" and d.son_exp_zamani == {"smile": 100.0}


def test_bellek_kapi_kopya_saklar():
    # Kaydettikten sonra defteri değiştirmek kaydı bozmamalı.
    kapi = BellekKapi()
    d = Defter(exp=10.0)
    kapi.kaydet(d)
    d.exp = 999.0
    assert kapi.yukle().exp == 10.0


# ---------------------------------------------------------------- JSON kapısı

def test_json_kapi_dosya_yoksa_none(tmp_path):
    assert JsonKapi(tmp_path / "yok.json").yukle() is None


def test_json_kapi_kaydet_yukle(tmp_path):
    kapi = JsonKapi(tmp_path / "alt" / "defter.json")  # klasör yoksa açılır
    assert kapi.kaydet(Defter(exp=130.0, seviye="Arkadaş", son_exp_zamani={"object_shown:cup": 5.0}))
    d = JsonKapi(tmp_path / "alt" / "defter.json").yukle()  # yeni nesne: "program yeniden açıldı"
    assert d.exp == 130.0 and d.seviye == "Arkadaş" and d.son_exp_zamani == {"object_shown:cup": 5.0}
    assert list((tmp_path / "alt").glob("*.tmp")) == []  # geçici dosya kalmadı


def test_json_kapi_bozuk_dosya_kenara_alinir(tmp_path):
    yol = tmp_path / "defter.json"
    yol.write_text("{bu json değil", encoding="utf-8")
    assert JsonKapi(yol).yukle() is None
    assert not yol.exists() and (tmp_path / "defter.json.bozuk").exists()


def test_json_kapi_eski_surum_ve_yanlis_tip_none(tmp_path):
    yol = tmp_path / "defter.json"
    yol.write_text(json.dumps({"surum": DEFTER_SURUMU + 1, "exp": 50}), encoding="utf-8")
    assert JsonKapi(yol).yukle() is None
    yol.write_text(json.dumps({"surum": DEFTER_SURUMU, "exp": "çok"}), encoding="utf-8")
    assert JsonKapi(yol).yukle() is None


def test_sozlukten_defter_bozuk_degerleri_eler():
    assert sozlukten_defter([1, 2]) is None
    assert sozlukten_defter({"surum": DEFTER_SURUMU, "exp": float("nan")}) is None
    assert sozlukten_defter({"surum": DEFTER_SURUMU, "exp": True}) is None
    d = sozlukten_defter({"surum": DEFTER_SURUMU, "exp": 5, "son_exp_zamani": {"smile": 1, "x": "y"}})
    assert d.exp == 5.0 and d.son_exp_zamani == {"smile": 1.0}


def test_varsayilan_kapi_ortam_degiskeni(monkeypatch, tmp_path):
    monkeypatch.setattr("dotenv.load_dotenv", lambda *a, **k: None)  # bilgisayardaki .env karışmasın
    monkeypatch.delenv("HAFIZA_DOSYASI", raising=False)
    assert isinstance(varsayilan_kapi(), BellekKapi)
    monkeypatch.setenv("HAFIZA_DOSYASI", str(tmp_path / "d.json"))
    assert isinstance(varsayilan_kapi(), JsonKapi)


# ---------------------------------------------------------------- beyin + kapı

def test_beyin_defter_yoksa_sifirdan_baslar():
    beyin = DavranisBeyni(kesin(), tohum=1, kapi=BellekKapi())
    assert beyin.defter.exp == 30.0 and beyin.defter.seviye == "Tanıdık"


def test_beyin_bozuk_dosyayla_cokmez(tmp_path):
    yol = tmp_path / "defter.json"
    yol.write_bytes(b"\xff\xfe\x00bozuk")
    beyin = DavranisBeyni(kesin(), tohum=1, kapi=JsonKapi(yol))
    assert beyin.defter.exp == 30.0
    assert beyin.isle(b1(0, [("smile", 0)])).emotion == "happy"


def test_beyin_patlayan_kapiyla_cokmez():
    beyin = DavranisBeyni(kesin(), tohum=1, kapi=PatlayanKapi())
    assert beyin.defter.exp == 30.0
    k = beyin.isle(b1(0, [("smile", 0)]))  # kaydet hata verir ama karar yine gelir
    assert k.emotion == "happy" and beyin.defter.exp > 30.0


def test_beyin_acilista_yukler_ve_seviyeyi_kendisi_hesaplar():
    kapi = BellekKapi()
    kapi.kaydet(Defter(exp=310.0, seviye="yanlış yazılmış"))
    beyin = DavranisBeyni(kesin(), tohum=1, kapi=kapi)
    assert beyin.defter.exp == 310.0 and beyin.defter.seviye == "Yakın dost"


def test_degisiklikte_kaydeder_degismezse_kaydetmez():
    kapi = BellekKapi()
    beyin = DavranisBeyni(kesin(), tohum=1, kapi=kapi)
    beyin.isle(b1(0, [("yawn", 0)]))  # yön 0: EXP yok, kayıt yok
    assert kapi.kayit_sayisi == 0
    beyin.isle(b1(1, [("yawn", 1), ("smile", 0)]))
    assert kapi.kayit_sayisi == 1 and kapi.yukle().exp == beyin.defter.exp


def test_kapanip_acilinca_hatirlar(tmp_path):
    yol = tmp_path / "defter.json"
    beyin = DavranisBeyni(kesin(), tohum=1, kapi=JsonKapi(yol))
    beyin.isle(b1(0, [("smile", 0)]))
    exp = beyin.defter.exp
    yeni = DavranisBeyni(kesin(), tohum=1, kapi=JsonKapi(yol))  # program yeniden açıldı
    assert yeni.defter.exp == exp > 30.0
    # Dakikada bir kuralı yeniden açılışta da geçerli: 10 sn sonra aynı gülümseme EXP vermez.
    yeni.isle(b1(10, [("smile", 0)]))
    assert yeni.defter.exp == exp


def test_beyin_hatasi_bagi_silmez(monkeypatch):
    beyin = DavranisBeyni(kesin(), tohum=1, kapi=BellekKapi())
    beyin.isle(b1(0, [("smile", 0)]))
    exp = beyin.defter.exp

    def bozuk_adim(*a, **k):
        raise ValueError("beklenmedik")

    monkeypatch.setattr("brain.davranis.adim", bozuk_adim)
    assert beyin.isle(b1(5, [])).reason == "Hata, bekleme durumu"
    assert beyin.defter.exp == exp


def test_deftere_sadece_sayi_ve_metin_girer(tmp_path):
    # Gizlilik: defterde görüntü ya da bayt verisi olamaz; her şey JSON'a düz yazılabilir.
    yol = tmp_path / "defter.json"
    beyin = DavranisBeyni(kesin(), tohum=1, kapi=JsonKapi(yol))
    beyin.isle(b1(0, [("smile", 0)]))
    veri = json.loads(yol.read_text(encoding="utf-8"))

    def dolas(x):
        if isinstance(x, dict):
            for k, v in x.items():
                assert isinstance(k, str)
                dolas(v)
        else:
            assert isinstance(x, (int, float, str)) and not isinstance(x, bool)
            assert not (isinstance(x, str) and len(x) > 200)

    dolas(veri)


def test_uykuculuk_saklanir_eksikse_dengeli():
    assert sozlukten_defter({"surum": DEFTER_SURUMU, "exp": 5}).uykuculuk == 0.5
    assert sozlukten_defter({"surum": DEFTER_SURUMU, "exp": 5, "uykuculuk": "x"}).uykuculuk == 0.5
    assert sozlukten_defter({"surum": DEFTER_SURUMU, "exp": 5, "uykuculuk": 7}).uykuculuk == 1.0
    kapi = BellekKapi()
    kapi.kaydet(Defter(exp=5.0, uykuculuk=0.2))
    assert kapi.yukle().uykuculuk == 0.2
