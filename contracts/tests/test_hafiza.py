"""Sözleşme H (kedinin defteri) testleri."""

import pytest
from pydantic import ValidationError

from contracts import DEFTER_SURUMU, Aliskanlik, Defter, GunlukNotu


# Örnek, beynin yazacağı türden dolu bir defter.
def dolu_defter() -> Defter:
    return Defter(
        exp=12.5,
        seviye="Arkadaş",
        son_exp_zamani={"smile": 1765540000.5, "object_shown:cup": 1765540100.0},
        uykuculuk=0.53,
        aliskanliklar=[Aliskanlik(durum="sad", tepki="playful", ise_yarama=2, deneme=3, son_zaman=1765540000.0)],
        gunluk=[GunlukNotu(zaman=1765540000.0, metin="Bugün bana el salladı", sebep="hand_wave")],
        ayarlar={"ihtiyac_hizi": 1.0, "imleci_kovala": True, "tema": "gece"},
    )


# Defter JSON'a çevrilip geri okununca aynı kalmalı (ondalıklı EXP kaybolmamalı).
def test_gidis_donus_ayni_kalir():
    d = dolu_defter()
    geri = Defter.from_json(d.to_json())
    assert geri == d
    assert geri.exp == 12.5


# Boş defter geçerli olmalı: kedi sıfırdan başlar.
def test_bos_defter_gecerli():
    d = Defter()
    assert d.surum == DEFTER_SURUMU and d.exp == 0.0 and d.uykuculuk == 0.5


# Beyin alanları değiştirebilir ama değişiklik de kontrol edilir.
def test_beyin_degistirebilir_ama_kontrol_edilir():
    d = Defter()
    d.exp = 3.25
    assert d.exp == 3.25
    with pytest.raises(ValidationError):
        d.uykuculuk = 1.5


# Sürümü farklı defter okunmaz.
def test_farkli_surum_reddedilir():
    with pytest.raises(ValidationError):
        Defter(surum=DEFTER_SURUMU + 1)


# Zamanlar Unix sayısıdır; metin ya da eksi zaman kabul edilmez.
@pytest.mark.parametrize("zaman", [-1.0, float("nan"), "2026-12-12T10:00:00"])
def test_gecersiz_zaman_reddedilir(zaman):
    with pytest.raises(ValidationError):
        Defter(son_exp_zamani={"smile": zaman})


# Alışkanlıkta işe yarama, denemeden büyük olamaz.
def test_aliskanlik_sayilari():
    with pytest.raises(ValidationError):
        Aliskanlik(durum="sad", tepki="playful", ise_yarama=4, deneme=3, son_zaman=0)


# Gizlilik: görüntü ya da kodlanmış dosya gibi görünen metin deftere giremez.
@pytest.mark.parametrize(
    "metin",
    ["data:image/png;base64,iVBORw0KGgo", "A" * 80, "ikili\x00veri"],
)
def test_goruntu_benzeri_metin_reddedilir(metin):
    with pytest.raises(ValidationError):
        GunlukNotu(zaman=0, metin=metin)
    with pytest.raises(ValidationError):
        Defter(ayarlar={"not": metin})


# Defterde olmayan bir alan gelirse hata verir (yazım hatası yakalansın).
def test_fazla_alan_reddedilir():
    with pytest.raises(ValidationError):
        Defter(bag_seviyesi=3)
