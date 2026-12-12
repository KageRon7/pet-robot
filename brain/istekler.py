"""Kedinin istekleri: Hub'daki ihtiyaç çubukları düşünce kedi bir şey ister.

Beyin sadece karar verir: "şu an mama istiyorum" ve bunun klip adını gönderir (B2 `clip`).
Hub o klip adına bakıp düşünce balonunu gösterir; balonun içeriği ve çizimi Hub ekibinindir.
Klip dosyası henüz yoksa router adı yok sayar ve duyguya göre devam eder, yani sistem durmaz.

Kurallar:
  - İhtiyaçlar 0 (çok kötü) ... 1 (tamam). Eşiğin altına düşen ihtiyaç istenir.
  - Birden çok ihtiyaç düştüyse en düşük olan istenir (eşitlikte ayarlar.istek_sirasi).
  - Aynı istek ayarlar.istek_tekrar_s dolmadan tekrarlanmaz (kedi ısrar etmez).
  - Uyuyan ya da küs (köşedeki) kedi istekte bulunmaz.
  - Kedi cezalandırmaz: istek karşılanmazsa küsme, EXP kaybı ya da hastalık yok.
"""

from __future__ import annotations

from brain.ayarlar import Ayarlar
from contracts import Decision

# Hub'daki ihtiyaç çubuklarının adları (0 kötü ... 1 iyi). Kum için: 1 temiz, 0 çok kirli.
IHTIYACLAR = ("tokluk", "su", "eglence", "bakim", "enerji", "tuvalet")


def _gecerli(deger: object) -> bool:
    # Değer 0 ile 1 arasında gerçek bir sayı mı? (bozuk veri istek doğurmasın)
    return isinstance(deger, (int, float)) and not isinstance(deger, bool) and 0.0 <= deger <= 1.0


def istek_sec(
    ihtiyaclar: dict[str, float],
    zaman: float,
    son_istek: dict[str, float],
    ay: Ayarlar,
    uyuyor: bool = False,
    kus: bool = False,
) -> Decision | None:
    """İhtiyaçlara bakıp kedinin bir şey isteyip istemeyeceğine karar verir; istemiyorsa None.

    ihtiyaclar: {"tokluk": 0.2, "su": 0.8, ...}. Bilinmeyen ad ya da bozuk değer yok sayılır.
    zaman:      şu anki zaman (Unix sn).
    son_istek:  ihtiyaç adı -> en son istendiği zaman. Bu fonksiyon istek verince günceller.
    """
    if uyuyor or kus:
        return None
    adaylar = []
    for sira, ad in enumerate(ay.istek_sirasi):
        deger = ihtiyaclar.get(ad)
        if not _gecerli(deger) or deger >= ay.istek_esigi:
            continue
        son = son_istek.get(ad)
        if son is not None and 0 <= zaman - son < ay.istek_tekrar_s:
            continue  # bunu az önce istedi: ısrar etmez
        adaylar.append((deger, sira, ad))
    if not adaylar:
        return None
    deger, _, ad = min(adaylar)
    son_istek[ad] = zaman
    tepki = ay.istek_tepkileri[ad]
    return Decision(
        emotion=tepki.duygu,
        intensity=tepki.siddet,
        duration_s=tepki.sure_s,
        reason=f"İstek: {ad} ({deger:.2f})",
        clip=tepki.klip,
    )
