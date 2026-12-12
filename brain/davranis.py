"""Davranış ağacı: kedinin durumunu çağrılar arasında hatırlayan kurallı beyin.

Eski kural tablosu her çağrıda sıfırdan başlıyordu. Bu beyin durumu kendi içinde tutar:
  - merdiven basamağı: dinlenme -> ilgilenme -> sıkılma -> uyku (ve üzüntüde köşeye çekilme)
  - küsme (orta parmak): köşeye çekilir, sadece barışma işaretleriyle ya da süre dolunca çıkar
  - saklambaç: yüz kapanınca "nereye gitti?", açılınca "ce-ee!"; turlar arttıkça coşar
  - oda ışığı: karanlıkta uyku çabuk gelir, uyurken ışık açılırsa ırkılarak uyanır
  - ruh hali (keyifli / üzgün), zamanla sönen
  - alışma (aynı olay tekrarlanınca tepki azalır)
  - üzüntü merdiveni, yokluk süresi, kendiliğinden davranış sayaçları

Üç giriş noktası var:
  decide(b1)    -> Decision        Olay gelince. İmza eskisiyle aynı, asla hata fırlatmaz.
  karar_ver(b1) -> Decision | None Aynısı, ama "hiç tepki verme"yi None ile söyler.
  tik(b1)       -> Decision | None Yaklaşık 1 sn'de bir; yeni bir şey yoksa çoğunlukla None.

None "hiçbir şey yapma" demektir: çalan animasyon kesilmez.
Zaman kaynağı her zaman b1.now'dır (testte saati biz ilerletiriz).
Bağ (EXP) ve seviye brain/bag.py'de hesaplanır, defter brain/hafiza.py kapısından yüklenip kaydedilir.
Ayarların hepsi brain/ayarlar.py içindedir.
"""

from __future__ import annotations

import copy
import logging
import random
import threading
from dataclasses import dataclass, field

from brain import bag, istekler, oyun, uyku_karakteri
from brain.hafiza import BellekKapi, Defter, HafizaKapisi, varsayilan_kapi
from brain.oyun import OyunDurumu
from contracts import BrainContext, Decision

from brain.ayarlar import VARSAYILAN, Ayarlar, Tepki

log = logging.getLogger(__name__)

DINLENME = "dinlenme"
ILGILENME = "ilgilenme"
SIKILMA = "sikilma"
UYKU = "uyku"
KOSE = "kose"  # üzüntü merdiveninin sonu ya da küsme: kedi köşesine çekilir

# Köşeye neden çekildi? (çıkış kuralları farklı)
UZUNTU = "uzuntu"
KUSME = "kusme"

SAAT_GERI_TOLERANSI_S = 5.0  # saat bu kadardan fazla geri giderse durum sıfırlanır


@dataclass
class BeyinDurumu:
    """Çağrılar arasında yaşayan her şey. Sadece bu dosya değiştirir."""

    basamak: str = DINLENME
    son_zaman: float | None = None  # en son çağrının zamanı
    son_yeni_olay: float = 0.0  # en son yeni (taze) olayın zamanı
    ruh_hali: float = 0.0  # -1 üzgün ... +1 keyifli
    alisma: dict[str, float] = field(default_factory=dict)  # olay adı -> alışma puanı (0-1)
    gorulen: list[tuple[str, float]] = field(default_factory=list)  # (olay adı, mutlak zaman)
    kullanici_var: bool | None = None  # None = bilinmiyor
    varlik_zamani: float = 0.0  # kullanici_var'ı belirleyen olayın zamanı (eski olay ezmesin)
    ayrilma_zamani: float | None = None
    uzuntu_asama: int = 0  # 0 merak, 1 oyunbaz, 2 birlikte üzülme
    uzuntu_asama_zamani: float | None = None
    uzuntu_son: float | None = None
    sessizlik_bitis: float = 0.0  # bu zamana kadar kendiliğinden eylem yok
    kose_bitis: float = 0.0  # köşeden çıkış zamanı
    kose_sebebi: str = UZUNTU  # UZUNTU ya da KUSME
    kose_baslangic: float = 0.0
    saklambac_kapali: float | None = None  # yüzün kapandığı an (oyun sürüyorsa)
    saklambac: OyunDurumu = field(default_factory=OyunDurumu)  # kaçıncı tur, son "ce-ee" ne zaman
    oda_karanlik: bool = False
    oda_zamani: float = 0.0  # oda_karanlik'i belirleyen olayın zamanı (eski olay ezmesin)
    sonraki_ilgi: float | None = None
    sonraki_kendi: float | None = None
    son_olay_karari: Decision | None = None
    son_olay_karar_zamani: float = 0.0
    # Şekerleme: kullanıcı masadayken kedi arada kendiliğinden uyur (toplam vaktin ~1/3'ü).
    sekerleme: bool = False  # şu anki uyku bir şekerleme mi? (sıradan uykuda False)
    uyku_en_erken: float = 0.0  # şekerlemede bu zamandan önce hiçbir şey kediyi uyandırmaz
    uyku_bitis: float = 0.0  # şekerlemenin planlanan bitişi
    uyanik_sure: float = 0.0  # son şekerlemeden beri kullanıcı masadayken uyanık geçen süre (sn)
    sekerleme_esigi: float | None = None  # uyanık süre bunu geçince şekerleme başlar (rastgele)
    son_istek: dict[str, float] = field(default_factory=dict)  # ihtiyaç adı -> en son istendiği an
    ilgi_sayisi: int = 0  # son şekerlemeden beri kedinin tepki verdiği iyi olay sayısı (uyku karakteri için)


# --------------------------------------------------------------------------- yardımcılar


def _sinirla(deger: float, alt: float, ust: float) -> float:
    # Değeri alt ile üst arasında tutar.
    return max(alt, min(ust, deger))


def _aralik(rng: random.Random, aralik: tuple[float, float]) -> float:
    # Verilen (en az, en çok) arasında rastgele bir süre seçer.
    return rng.uniform(aralik[0], aralik[1])


def _karar_yap(tepki: Tepki, siddet: float, sebep: str) -> Decision:
    # Tepki tarifinden B2 kararı (Decision) kurar. Sözleşmeye uymayan değerde Pydantic hata verir.
    return Decision(
        emotion=tepki.duygu,
        intensity=round(_sinirla(siddet, 0.05, 1.0), 2),
        duration_s=tepki.sure_s,
        reason=sebep,
        clip=tepki.klip,
    )


def _bastan_kur(d: BeyinDurumu, t: float, rng: random.Random, ay: Ayarlar) -> None:
    # Durumu temiz bir başlangıca getirir (ilk çağrı ya da saat geri giderse).
    d.__dict__.update(copy.deepcopy(BeyinDurumu().__dict__))
    d.son_zaman = t
    d.son_yeni_olay = t
    d.sonraki_kendi = t + _aralik(rng, ay.kendi_eylem_aralik_s)
    d.sekerleme_esigi = None  # adim() kedinin uykuculuğuna göre yeniden çeker


def _sondur(d: BeyinDurumu, dt: float, ay: Ayarlar) -> None:
    # Geçen süreye göre ruh halini ve alışma puanlarını söndürür (yarı ömür kuralı).
    if dt <= 0:
        return
    d.ruh_hali *= 0.5 ** (dt / ay.ruh_hali_yari_omur_s)
    carpan = 0.5 ** (dt / ay.alisma_yari_omur_s)
    d.alisma = {ad: p * carpan for ad, p in d.alisma.items() if p * carpan >= 0.01}


# --------------------------------------------------------------------------- olay tepkileri


def _uzuntu_tepkisi(d: BeyinDurumu, mt: float, ay: Ayarlar) -> tuple[Tepki, str] | None:
    # Üzgün kullanıcıya merdiven: önce merak, sonra oyun teklifi, işe yaramazsa köşesine çekilme.
    if d.uzuntu_son is None or mt - d.uzuntu_son > ay.uzuntu_sifirla_s:
        d.uzuntu_asama = 0
        d.uzuntu_asama_zamani = mt
        d.uzuntu_son = mt
        return ay.uzuntu[0], "Kullanıcı üzgün: önce merak"
    d.uzuntu_son = mt
    if d.uzuntu_asama_zamani is not None and mt - d.uzuntu_asama_zamani < ay.uzuntu_asama_min_aralik_s:
        return None  # aynı üzüntü anı, aşama ilerlemez, tekrar tepki de verilmez
    d.uzuntu_asama = min(2, d.uzuntu_asama + 1)
    d.uzuntu_asama_zamani = mt
    sebepler = ("", "Üzüntü sürüyor: oyun teklifi", "Oyun işe yaramadı: köşesine çekildi")
    return ay.uzuntu[d.uzuntu_asama], sebepler[d.uzuntu_asama]


def _saklambac_tepkisi(d: BeyinDurumu, ad: str, mt: float, ay: Ayarlar) -> tuple[Tepki, str] | None:
    # Saklambaç: yüz kapanınca merak, kısa süre sonra açılınca "ce-ee".
    # Turları ve kedinin ısınıp yorulmasını ortak oyun alışması (brain/oyun.py) hesaplar.
    alisma = ay.saklambac_alisma
    if ad == "face_covered":
        d.saklambac_kapali = mt
        if oyun.sikildi(d.saklambac, mt, alisma):
            return None  # sıkıldı: kapanmaya da bakmıyor
        return ay.saklambac_kapandi, "Yüzünü kapattı: nereye gitti?"
    kapali, d.saklambac_kapali = d.saklambac_kapali, None
    if kapali is None or mt - kapali > ay.saklambac_en_uzun_s:
        oyun.oyunu_bitir(d.saklambac)
        return ay.saklambac_uzun, "Yüzünü açtı (oyun değil): merakla baktı"
    tur = oyun.tur_say(d.saklambac, mt, alisma)
    temel = ay.saklambac_cosku if tur >= ay.saklambac_cosku_turu else ay.saklambac_ce
    siddet = oyun.oyun_siddeti(temel.siddet, tur, alisma)
    if siddet is None:
        return None  # sıkıldı: bu tura tepki yok
    ek = " (yoruldu)" if oyun.yoruldu(tur, alisma) else "!"
    return temel._replace(siddet=siddet), f"Saklambaç {tur}. tur: ce-ee{ek}"


def _tepki_sec(
    d: BeyinDurumu,
    ad: str,
    mt: float,
    yokluk_s: float | None,
    ay: Ayarlar,
    koseden: bool = False,
    onceki_basamak: str = DINLENME,
    label: str | None = None,
) -> tuple[Tepki, str] | None:
    # Olay adına göre ilk tepkiyi seçer; tepki verilmeyecekse None.
    if koseden and d.kose_sebebi == KUSME and ad in ay.barisma_olaylari:
        return ay.barisma_tepkisi, f"Küstü ama {ad} ile barıştı"
    if koseden and ad == "looking_at_robot_long":
        return ay.uzuntu[0], "Köşesindeydi, kullanıcı ona baktı: yeniden meraklandı"
    if ad in ("face_covered", "face_uncovered"):
        return _saklambac_tepkisi(d, ad, mt, ay)
    if ad == "middle_finger":
        return ay.tepkiler["middle_finger"], "Orta parmak: küsüp köşesine çekildi"
    if ad == "room_bright" and onceki_basamak == UYKU:
        return ay.karanlikta_uyanma, "Uyurken oda aydınlandı: ırkılarak uyandı"
    if ad == "object_shown" and label in ay.esya_tepkileri:
        return ay.esya_tepkileri[label], f"Kullanıcı {label} gösterdi"
    if ad == "user_left":
        return ay.tepkiler["user_left"], "Kullanıcı kalktı: merakla arkasından bakıyor"
    if ad == "sad":
        return _uzuntu_tepkisi(d, mt, ay)
    if ad == "user_arrived":
        if yokluk_s is None or yokluk_s < ay.kisa_yokluk_s:
            seviye = "kucuk"
        elif yokluk_s < ay.uzun_yokluk_s:
            seviye = "orta"
        else:
            seviye = "buyuk"
        return ay.karsilama[seviye], f"Karşılama ({seviye}): kullanıcı geri geldi"
    tepki = ay.tepkiler.get(ad)
    if tepki is None:
        return None
    return tepki, f"Olay: {ad}" + (f" ({label})" if label else "")


def _koseden_cikabilir(d: BeyinDurumu, ad: str, mt: float, ay: Ayarlar) -> bool:
    # Köşedeki kediyi bu olay çıkarır mı? Gelme ve gitme her zaman çıkarır.
    if ad in ("user_left", "user_arrived"):
        return True
    if d.kose_sebebi == KUSME:
        # Küs kedi hemen barışmaz; sonra da sadece barışma işaretleriyle çıkar.
        return ad in ay.barisma_olaylari and mt - d.kose_baslangic >= ay.kusme_en_az_s
    return ad in ("looking_at_robot_long", "smile")


def _olay_isle(
    d: BeyinDurumu,
    ad: str,
    mt: float,
    taze: bool,
    rng: random.Random,
    ay: Ayarlar,
    label: str | None = None,
    defter: Defter | None = None,
) -> Decision | None:
    # Tek bir yeni olayı işler: varlık, ruh hali, alışma güncellenir; tepki varsa Decision döner.
    # defter verilirse kedinin tepkisinden EXP hesaplanıp deftere işlenir (bag.exp_kazan).
    yokluk_s = None
    if ad == "user_arrived" and d.ayrilma_zamani is not None:
        yokluk_s = mt - d.ayrilma_zamani

    # Varlık bilgisi eski olaylardan da öğrenilir (program yeni açıldıysa), ama bilinen
    # durumdan daha eski bir olay, daha yeni bilgiyi ezmez.
    if ad in ("user_left", "user_arrived") and mt >= d.varlik_zamani:
        d.varlik_zamani = mt
        if ad == "user_left":
            d.kullanici_var = False
            d.ayrilma_zamani = mt
            d.sonraki_ilgi = None
        else:
            d.kullanici_var = True
            d.ayrilma_zamani = None
            d.sonraki_ilgi = mt + _aralik(rng, ay.ilgi_isteme_aralik_s)

    # Oda ışığı da eski olaylardan öğrenilir; daha eski olay daha yeni bilgiyi ezmez.
    if ad in ("room_dark", "room_bright") and mt >= d.oda_zamani:
        d.oda_zamani = mt
        d.oda_karanlik = ad == "room_dark"

    if not taze:
        return None  # eski olay: tepki yok

    if d.sekerleme and mt < d.uyku_en_erken:
        return None  # şekerlemenin en kısa süresi dolmadı: kedi uyuyor, tepki de EXP de yok

    koseden = d.basamak == KOSE
    if koseden and not _koseden_cikabilir(d, ad, mt, ay):
        return None  # köşedeyken diğer olaylar yok sayılır
    onceki_basamak = d.basamak

    d.son_yeni_olay = max(d.son_yeni_olay, mt)
    zorunlu = d.basamak == UYKU or koseden  # uyuyan ya da köşedeki kedi mutlaka tepki verir
    if koseden:
        d.basamak = DINLENME
        d.uzuntu_son = None  # üzüntü merdiveni baştan başlar
        d.uzuntu_asama = 0
        if d.kullanici_var:
            d.sonraki_ilgi = mt + _aralik(rng, ay.ilgi_isteme_aralik_s)
    if d.basamak in (UYKU, SIKILMA):
        if d.sekerleme:
            _sekerlemeyi_bitir(d)
        d.basamak = DINLENME
        d.sonraki_kendi = mt + _aralik(rng, ay.kendi_eylem_aralik_s)
        if d.kullanici_var:
            d.sonraki_ilgi = mt + _aralik(rng, ay.ilgi_isteme_aralik_s)

    d.sonraki_kendi = mt + _aralik(rng, ay.kendi_eylem_aralik_s)  # tepkiden hemen sonra kendi eylemi olmasın
    d.ruh_hali = _sinirla(d.ruh_hali + ay.ruh_etkisi.get(ad, 0.0), -1.0, 1.0)

    if ad in ay.ilgi_olaylari:
        d.basamak = ILGILENME
        if d.kullanici_var:
            d.sonraki_ilgi = mt + _aralik(rng, ay.ilgi_isteme_aralik_s)
    sessizlik = {"angry": ay.geri_cekilme_sessizlik_s, "stop": ay.dur_sessizlik_s, "shush": ay.sus_sessizlik_s}
    if ad in sessizlik:
        d.sessizlik_bitis = max(d.sessizlik_bitis, mt + sessizlik[ad])

    secim = _tepki_sec(d, ad, mt, yokluk_s, ay, koseden, onceki_basamak, label)
    if secim is None:
        return None
    tepki, sebep = secim
    if ad == "sad" and d.uzuntu_asama == 2:
        d.basamak = KOSE
        d.kose_sebebi = UZUNTU
        d.kose_baslangic = mt
        d.kose_bitis = mt + ay.kose_s
    elif ad == "middle_finger":
        d.basamak = KOSE
        d.kose_sebebi = KUSME
        d.kose_baslangic = mt
        d.kose_bitis = mt + ay.kusme_s
        d.saklambac_kapali = None  # küsünce oyun biter
        oyun.oyunu_bitir(d.saklambac)

    carpan = 1.0
    if ad not in ay.alisma_disi:
        alisma_adi = f"{ad}:{label}" if label else ad  # yeni bir eşya yeniden ilgi çeker
        h = d.alisma.get(alisma_adi, 0.0)
        d.alisma[alisma_adi] = min(1.0, h + ay.alisma_artis)
        carpan = max(ay.alisma_taban, 1.0 - h)
        p_sessiz = min(ay.sessiz_en_fazla, ay.sessiz_taban_olasilik + ay.sessiz_alisma_katsayisi * h)
        if not zorunlu and rng.random() < p_sessiz:
            log.info("Davranış beyni: '%s' olayına bu sefer tepki verilmedi (alışma %.2f)", ad, h)
            return None

    siddet = tepki.siddet * carpan * (1.0 + ay.ruh_siddet_etkisi * d.ruh_hali)
    if onceki_basamak != UYKU and ay.ruh_etkisi.get(ad, 0.0) > 0:
        d.ilgi_sayisi += 1  # kullanıcı ilgilendi: kedi uyanıkken iyi bir olaya tepki verdi
    if defter is not None and onceki_basamak != UYKU:
        # Uyuyan kedi EXP kazanmaz: onu uyandıran olay da EXP getirmez.
        # EXP = şiddet × yön. Şiddet seviye etkisinden önceki hali (ileride seviye davranışı
        # değiştirse bile EXP kendini beslemesin). Kötü olay (yön ≤ 0) EXP'yi değiştirmez.
        anahtar = f"{ad}:{label}" if label else ad
        bag.exp_kazan(defter, anahtar, _sinirla(siddet, 0.0, 1.0), ay.ruh_etkisi.get(ad, 0.0), mt, ay)
    karar = _karar_yap(tepki, siddet, sebep)
    d.son_olay_karari = karar
    d.son_olay_karar_zamani = mt
    return karar


# --------------------------------------------------------------------------- şekerleme


def _uykuculuk(defter: Defter | None, ay: Ayarlar) -> float:
    # Defter varsa kedinin uykuculuğunu, yoksa başlangıç değerini (dengeli) döner.
    return defter.uykuculuk if defter is not None else ay.baslangic_uykuculuk


def _sekerleme_baslat(d: BeyinDurumu, t: float, ay: Ayarlar, defter: Defter | None = None) -> Decision | None:
    # Kullanıcı masadayken yeterince uyanık kaldıysa kediyi şekerlemeye yatırır.
    # Önce uykuculuk bu dönemdeki ilgiye göre biraz kayar (çok ilgi: az uyku, az ilgi: çok uyku).
    # Uyku süresi = uyanık süre × oran (dengeli kedide 0.5: toplam vaktin ~1/3'ü), en az/en çok sınırlı.
    if not ay.sekerleme_acik or not d.kullanici_var or d.basamak not in (DINLENME, ILGILENME, SIKILMA):
        return None
    if d.sekerleme_esigi is None or d.uyanik_sure < d.sekerleme_esigi:
        return None
    uykuculuk, hafiza_sebebi = uyku_karakteri.uykuculugu_guncelle(
        _uykuculuk(defter, ay), d.ilgi_sayisi, d.uyanik_sure, ay
    )
    if defter is not None:
        defter.uykuculuk = uykuculuk
    p = uyku_karakteri.profil(uykuculuk, ay)
    sure = _sinirla(d.uyanik_sure * p.oran, p.en_az_s, p.en_cok_s)
    d.basamak = UYKU
    d.sekerleme = True
    d.uyku_en_erken = t + p.en_az_s
    d.uyku_bitis = t + sure
    d.uyanik_sure = 0.0
    d.ilgi_sayisi = 0
    tepki = ay.sekerleme_tepkisi._replace(sure_s=round(sure))
    sebep = f"Şekerleme: yaklaşık {round(sure / 60)} dk uyuyacak"
    if hafiza_sebebi:
        sebep += f" (hafızadan: {hafiza_sebebi})"
    return _karar_yap(tepki, tepki.siddet, sebep)


def _sekerlemeyi_bitir(d: BeyinDurumu) -> None:
    # Şekerleme bilgilerini temizler (kedi uyanınca). Sonraki eşiği adim() yeniden çeker.
    d.sekerleme = False
    d.sekerleme_esigi = None


# --------------------------------------------------------------------------- zamana bağlı davranışlar


def _zamana_bagli(
    d: BeyinDurumu, t: float, rng: random.Random, ay: Ayarlar, defter: Defter | None = None
) -> Decision | None:
    # Yeni olay yokken: uyku, sıkılma, ilgi isteme ve kendiliğinden küçük eylemler.
    if d.basamak == KOSE:
        return None  # köşedeyken sıkılma, uyku, ilgi isteme ve kendi eylemi yok
    gecen = t - d.son_yeni_olay

    sekerleme_karari = _sekerleme_baslat(d, t, ay, defter)
    if sekerleme_karari is not None:
        return sekerleme_karari

    uyku_esigi = ay.karanlik_uyku_s if d.oda_karanlik else ay.uyku_s
    if d.basamak in (DINLENME, ILGILENME, SIKILMA) and gecen >= uyku_esigi:
        d.basamak = UYKU
        sebep = "Oda karanlık: uyku" if d.oda_karanlik else "Uzun süredir bir şey olmadı: uyku"
        return _karar_yap(ay.uyku_tepkisi, ay.uyku_tepkisi.siddet, sebep)

    sikilabilir = d.basamak == ILGILENME or (
        d.basamak == DINLENME and not ay.sikilma_sadece_ilgiden_sonra
    )
    if sikilabilir and gecen >= ay.sikilma_s:
        d.basamak = SIKILMA
        return _karar_yap(ay.sikilma_tepkisi, ay.sikilma_tepkisi.siddet, "Yeni bir şey olmadı: sıkılma")

    if t < d.sessizlik_bitis:
        return None

    # Kullanıcı var ama ilgilenmiyor: 20-30 dakikada bir küçük ilgi isteme.
    # Uyuyan kedi de bunun için uyanır; sonra yine 5 dk sonra uykuya döner.
    if (
        d.kullanici_var
        and d.basamak in (DINLENME, SIKILMA, UYKU)
        and not d.sekerleme  # şekerlemedeki kedi ilgi istemek için uyanmaz
        and d.sonraki_ilgi is not None
        and t >= d.sonraki_ilgi
    ):
        d.basamak = DINLENME
        d.son_yeni_olay = t
        d.sonraki_ilgi = t + _aralik(rng, ay.ilgi_isteme_aralik_s)
        d.sonraki_kendi = t + _aralik(rng, ay.kendi_eylem_aralik_s)
        tepki = rng.choice(ay.ilgi_isteme_tepkileri)
        return _karar_yap(tepki, tepki.siddet, "İlgi isteme: kullanıcı var ama ilgilenmiyor")

    # Dinlenirken arada kendi başına küçük eylem; ruh hali havuzu belirler.
    if d.basamak == DINLENME and d.sonraki_kendi is not None and t >= d.sonraki_kendi:
        d.sonraki_kendi = t + _aralik(rng, ay.kendi_eylem_aralik_s)
        if d.ruh_hali >= 0.3:
            havuz = ay.eylem_keyifli
        elif d.ruh_hali <= -0.3:
            havuz = ay.eylem_uzgun
        else:
            havuz = ay.eylem_normal
        tepki = rng.choice(havuz)
        return _karar_yap(tepki, tepki.siddet, "Kendiliğinden küçük eylem")
    return None


# --------------------------------------------------------------------------- çekirdek


def adim(
    d: BeyinDurumu,
    b1: BrainContext,
    rng: random.Random,
    ay: Ayarlar,
    tik: bool = False,
    defter: Defter | None = None,
) -> Decision | None:
    """Durumu (d) günceller ve karar döner; tepki yoksa None. Durumu doğrudan değiştirir.

    defter verilirse olaylardan kazanılan EXP ona işlenir (defter de doğrudan değişir).
    """
    t = b1.now.timestamp()
    if d.son_zaman is None or t < d.son_zaman - SAAT_GERI_TOLERANSI_S:
        _bastan_kur(d, t, rng, ay)
    dt = max(0.0, t - d.son_zaman)
    d.son_zaman = t
    _sondur(d, dt, ay)

    # Program ortadayken açıldıysa kullanıcının masada olduğunu oturum bilgisinden öğren.
    if d.kullanici_var is None and b1.session.user_present_minutes > 0:
        d.kullanici_var = True
        d.sonraki_ilgi = t + _aralik(rng, ay.ilgi_isteme_aralik_s)

    # Şekerleme sayacı: kullanıcı masadayken uyanık geçen süreyi biriktir.
    # Uzun bir boşluk (program donduysa) tek seferde fazla saymasın diye dt sınırlanır.
    if d.kullanici_var and d.basamak != UYKU:
        d.uyanik_sure += min(dt, ay.sekerleme_en_fazla_adim_s)
    if d.sekerleme_esigi is None:
        # Ne kadar uyanık kalınca uyuyacağı kedinin uykuculuğuna bağlı (rastgele, aralık içinde).
        d.sekerleme_esigi = _aralik(rng, uyku_karakteri.profil(_uykuculuk(defter, ay), ay).aralik_s)

    # Şekerlemenin planlanan süresi dolduysa kedi yavaşça uyanır.
    sekerlemeden_uyandi = d.sekerleme and t >= d.uyku_bitis
    if sekerlemeden_uyandi:
        _sekerlemeyi_bitir(d)
        d.sekerleme_esigi = _aralik(rng, uyku_karakteri.profil(_uykuculuk(defter, ay), ay).aralik_s)
        d.basamak = DINLENME
        d.son_yeni_olay = t
        d.sonraki_kendi = t + _aralik(rng, ay.kendi_eylem_aralik_s)
        if d.kullanici_var:
            d.sonraki_ilgi = t + _aralik(rng, ay.ilgi_isteme_aralik_s)

    # Köşede 10 dk dolduysa kedi çıkar (tik gelmese de ilk çağrıda fark edilir).
    koseden_cikti = d.basamak == KOSE and t >= d.kose_bitis
    kusten_cikti = koseden_cikti and d.kose_sebebi == KUSME
    if koseden_cikti:
        d.basamak = DINLENME
        d.son_yeni_olay = t
        d.uzuntu_son = None
        d.uzuntu_asama = 0
        d.sonraki_kendi = t + _aralik(rng, ay.kendi_eylem_aralik_s)
        if d.kullanici_var:
            d.sonraki_ilgi = t + _aralik(rng, ay.ilgi_isteme_aralik_s)  # köşeden çıkar çıkmaz ilgi istemesin

    # Yeni olayları bul: B1 son 5 dk'yı taşır, aynı olayı tekrar saymamak için mutlak zamana bak.
    # Eşya olaylarında eşya adı (label) da anahtara girer: aynı anda gelen bardak ve kitap iki ayrı olaydır.
    yeniler: list[tuple[float, str, float, str | None]] = []
    for olay in b1.recent_events:
        if olay.ago_s > ay.gorulen_saklama_s:
            continue  # sözleşmeye göre B1 son 5 dk'yı taşır; daha eskisi sızıntıdır, yok say
        ad = olay.event.value
        label = olay.label.value if olay.label is not None else None
        anahtar = f"{ad}:{label}" if label else ad
        mt = t - olay.ago_s
        if any(a == anahtar and abs(mt - z) <= ay.olay_tekrar_toleransi_s for a, z in d.gorulen):
            continue
        d.gorulen.append((anahtar, mt))
        yeniler.append((mt, ad, olay.ago_s, label))
    d.gorulen = [(a, z) for a, z in d.gorulen if t - z <= ay.gorulen_saklama_s]
    yeniler.sort(key=lambda y: y[0])

    karar = None
    taze_var = False
    for mt, ad, ago_s, label in yeniler:
        taze = ago_s <= ay.taze_olay_s
        taze_var = taze_var or taze
        k = _olay_isle(d, ad, mt, taze, rng, ay, label, defter)
        if k is not None:
            karar = k  # aynı anda birden çok olay gelirse en yenisi kazanır
    if taze_var:
        return karar  # yeni olay varsa zamana bağlı davranışlar bu çağrıda beklesin
    if sekerlemeden_uyandi:
        tepki = ay.sekerleme_uyanma_tepkisi
        return _karar_yap(tepki, tepki.siddet, "Şekerleme bitti: yavaşça uyandı")
    if kusten_cikti:
        return _karar_yap(ay.kusme_bitis_tepkisi, ay.kusme_bitis_tepkisi.siddet, "Küslüğü geçti: köşeden çıktı")
    if koseden_cikti:
        return _karar_yap(ay.kose_cikis_tepkisi, ay.kose_cikis_tepkisi.siddet, "Köşeden çıktı: yeniden meraklı")

    karar = _zamana_bagli(d, t, rng, ay, defter)
    if (
        karar is None
        and not tik
        and d.son_olay_karari is not None
        and t - d.son_olay_karar_zamani <= ay.tekrar_karar_s
    ):
        # Olay için tik zaten işlediyse, decide aynı kararı tekrar döner (idle ile kesmesin).
        return d.son_olay_karari
    return karar


class DavranisBeyni:
    """Durumu tutan tek nesne. Kilitli: router beyni ayrı thread'lerden çağırabilir."""

    # Ayarları, rastgelelik kaynağını ve hafıza kapısını alır. tohum verilirse davranış
    # tekrarlanabilir olur. kapı verilmezse bellekte çalışır (program kapanınca unutur).
    def __init__(
        self, ayarlar: Ayarlar = VARSAYILAN, tohum: int | None = None, kapi: HafizaKapisi | None = None
    ) -> None:
        self.ayarlar = ayarlar
        self._rng = random.Random(tohum)
        self._kilit = threading.Lock()
        self.durum = BeyinDurumu()
        self.kapi = kapi if kapi is not None else BellekKapi()
        self.defter = self._defteri_ac()

    # Açılışta defteri kapıdan yükler. Defter yoksa, bozuksa ya da kapı hata verirse kedi
    # sıfırdan başlar; beyin asla çökmez. Seviye her zaman EXP'den yeniden hesaplanır.
    def _defteri_ac(self) -> Defter:
        try:
            defter = self.kapi.yukle()
        except Exception as hata:
            log.warning("Hafıza yüklenemedi (%r), kedi sıfırdan başlıyor", hata)
            defter = None
        if defter is None:
            return bag.yeni_defter(self.ayarlar)
        defter.seviye = bag.seviye_bul(defter.exp, self.ayarlar)
        return defter

    # Defteri kapıya yazar. Yazılamazsa sadece loglar; kedi bellekteki defterle devam eder.
    def _defteri_kaydet(self) -> None:
        try:
            if not self.kapi.kaydet(self.defter):
                log.warning("Hafıza kaydedilemedi, bellekteki defterle devam ediliyor")
        except Exception as hata:
            log.warning("Hafıza kaydedilemedi (%r), bellekteki defterle devam ediliyor", hata)

    # Bağlamı işler. Durum ve defter önce kopyada güncellenir; hata olursa durum temiz
    # başlar ve idle döner, ama defter (EXP) korunur: beynin hatası bağı silmez.
    # Defter değiştiyse (EXP kazanıldıysa) kapıya kaydedilir.
    def isle(self, b1: BrainContext, tik: bool = False) -> Decision | None:
        with self._kilit:
            try:
                kopya = copy.deepcopy(self.durum)
                defter_kopya = copy.deepcopy(self.defter)
                karar = adim(kopya, b1, self._rng, self.ayarlar, tik, defter_kopya)
                self.durum = kopya
                if defter_kopya != self.defter:
                    self.defter = defter_kopya
                    self._defteri_kaydet()
                return karar
            except Exception as hata:
                log.warning("Davranış beyni hata verdi (%r), durum sıfırlanıp idle'a düşülüyor", hata)
                self.durum = BeyinDurumu()
                return Decision.idle("Hata, bekleme durumu")

    # Hub'daki ihtiyaçlara bakıp kedinin bir şey isteyip istemeyeceğine karar verir (None: istemiyor).
    # Uyuyan ya da küs kedi istemez. Hata olursa None döner; beyin çökmez.
    def istek(self, ihtiyaclar: dict[str, float], zaman: float) -> Decision | None:
        with self._kilit:
            try:
                d = self.durum
                return istekler.istek_sec(
                    ihtiyaclar, zaman, d.son_istek, self.ayarlar, uyuyor=d.basamak == UYKU, kus=d.basamak == KOSE
                )
            except Exception as hata:
                log.warning("İstek kararı hata verdi (%r), istek yok", hata)
                return None

    # Durumu sıfırlar (testlerde ve elle denemede işe yarar). Defter (bağ) silinmez.
    def sifirla(self) -> None:
        with self._kilit:
            self.durum = BeyinDurumu()


# --------------------------------------------------------------------------- dışarıya açılan fonksiyonlar

_beyin = DavranisBeyni(kapi=varsayilan_kapi())


def decide(b1: BrainContext) -> Decision:
    """Olay gelince çağrılır. Asla exception fırlatmaz; tepki yoksa ya da hata olursa idle döner."""
    try:
        karar = _beyin.isle(b1, tik=False)
        return karar if karar is not None else Decision.idle("Bu sefer tepki yok")
    except Exception:
        return Decision.idle("Hata, bekleme durumu")


def karar_ver(b1: BrainContext) -> Decision | None:
    """decide ile aynı, ama 'hiç tepki verme' None döner (router çalan animasyonu kesmez)."""
    try:
        return _beyin.isle(b1, tik=False)
    except Exception:
        return Decision.idle("Hata, bekleme durumu")


def tik(b1: BrainContext) -> Decision | None:
    """Yaklaşık 1 sn'de bir çağrılır. Sıkılma, uyku, ilgi isteme ve kendi eylemlerini üretir."""
    try:
        return _beyin.isle(b1, tik=True)
    except Exception:
        return Decision.idle("Hata, bekleme durumu")


def sifirla(ayarlar: Ayarlar | None = None, tohum: int | None = None, kapi: HafizaKapisi | None = None) -> None:
    """Küresel beyni baştan kurar (ayar değiştirmek ya da testler için). kapı yoksa bellek defteri."""
    global _beyin
    _beyin = DavranisBeyni(ayarlar or VARSAYILAN, tohum, kapi)


def istek(ihtiyaclar: dict[str, float], zaman: float) -> Decision | None:
    """Hub ihtiyaçları değişince çağrılır. Kedi bir şey istiyorsa klip adıyla Decision, yoksa None."""
    try:
        return _beyin.istek(ihtiyaclar, zaman)
    except Exception:
        return None


def bag_durumu() -> dict:
    """Bağ sayfası için beynin bildiği EXP ve seviye. Ekran sadece bunu gösterir, kendisi hesaplamaz."""
    defter = _beyin.defter
    return {
        "exp": defter.exp,
        "seviye": defter.seviye,
        "uyku_karakteri": uyku_karakteri.karakter_adi(defter.uykuculuk),
    }