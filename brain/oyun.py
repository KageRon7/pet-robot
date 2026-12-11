"""Oyun alışması: kedinin kullanıcıyla oynadığı tur tabanlı oyunlar için ortak mantık.

Her oyun aynı şekilde işler:
  - Turlar art arda gelirse sayılır; uzun ara verilirse oyun 1. turdan yeniden başlar.
  - Kedinin coşkusu ilk turlarda artar (ısınma),
  - belli bir turdan sonra her turda azalır (yorulma),
  - en fazla turdan sonra kedi sıkılır ve oyuna tepki vermez.

Bu, beynin genel alışma sisteminden ayrıdır. Genel alışma "aynı olay sık gelirse tepki azalsın, bazen hiç
tepki verme" der ve rastgeledir. Oyun alışması ise sayılı ve kesindir: oyuncu kaçıncı turda ne olacağını
bilir. O yüzden oyun olayları genel alışmanın dışında tutulur (ayarlar.alisma_disi).

Yeni bir oyun eklemek için:
  1. ayarlar.py'de oyuna bir OyunAlismasi ver:  yakalamaca_alisma: OyunAlismasi = OyunAlismasi(en_fazla_tur=6)
  2. BeyinDurumu'na bir OyunDurumu ekle:        yakalamaca: OyunDurumu = field(default_factory=OyunDurumu)
  3. Oyunun turu bittiğinde:
        tur = tur_say(d.yakalamaca, mt, ay.yakalamaca_alisma)
        siddet = oyun_siddeti(temel_tepki.siddet, tur, ay.yakalamaca_alisma)
        if siddet is None: kedi sıkıldı, tepki verme
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import NamedTuple


class OyunAlismasi(NamedTuple):
    # Bir oyunun kediyi ne kadar sürede ısıtıp yorduğunu anlatan ayarlar. Her oyun kendi değerlerini seçer.
    tur_araligi_s: float = 30.0  # turlar arası en fazla bu kadar; aşılırsa oyun 1. turdan yeniden başlar
    tur_artis: float = 0.1  # ısınma: her turda şiddet bu kadar artar
    azalma_turu: int = 5  # bu turdan sonra kedi yorulur
    tur_azalis: float = 0.18  # yorulunca her turda şiddet bu kadar düşer
    en_az_siddet: float = 0.1  # yorgunken şiddet bunun altına inmez
    en_fazla_tur: int = 10  # bu turdan sonra kedi sıkılır, tepki vermez


@dataclass
class OyunDurumu:
    # Kedinin bir oyun hakkında hatırladıkları: kaçıncı turdayız, son tur ne zamandı.
    tur: int = 0
    son: float | None = None


# Oyun hâlâ sürüyor mu? (son turdan bu yana tur aralığı geçmediyse)
def oyun_suruyor(o: OyunDurumu, simdi: float, ay: OyunAlismasi) -> bool:
    return o.son is not None and simdi - o.son <= ay.tur_araligi_s


# Kedi bu oyundan sıkıldı mı? Oyun sürüyor ve en fazla tur doldu. Turun başında tepki verip vermemeye karar
# vermek için kullanılır (örneğin saklambaçta yüz kapanınca).
def sikildi(o: OyunDurumu, simdi: float, ay: OyunAlismasi) -> bool:
    return oyun_suruyor(o, simdi, ay) and o.tur >= ay.en_fazla_tur


# Biten bir turu sayar ve kaçıncı tur olduğunu döner. Oyun sürüyorsa tur bir artar, değilse 1'den başlar.
def tur_say(o: OyunDurumu, simdi: float, ay: OyunAlismasi) -> int:
    o.tur = o.tur + 1 if oyun_suruyor(o, simdi, ay) else 1
    o.son = simdi
    return o.tur


# Bu turdaki şiddeti hesaplar: ısınma, sonra yorulma. Kedi sıkıldıysa None döner (tepki verme).
def oyun_siddeti(temel_siddet: float, tur: int, ay: OyunAlismasi) -> float | None:
    if tur > ay.en_fazla_tur:
        return None
    isinan_tur = min(tur, ay.azalma_turu)
    siddet = min(1.0, temel_siddet + ay.tur_artis * (isinan_tur - 1))
    if tur > ay.azalma_turu:
        siddet = max(ay.en_az_siddet, siddet - ay.tur_azalis * (tur - ay.azalma_turu))
    return siddet


# Kedi yoruldu mu? (sebep yazısında göstermek için)
def yoruldu(tur: int, ay: OyunAlismasi) -> bool:
    return ay.azalma_turu < tur <= ay.en_fazla_tur


# Oyunu sıfırlar (örneğin kedi küsünce ya da oyun dışı bir şey olunca).
def oyunu_bitir(o: OyunDurumu) -> None:
    o.tur = 0
    o.son = None
