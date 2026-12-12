"""Bağ (EXP): kedi ile kullanıcı arasındaki bağın puanı. Hesap sadece burada, beyinde yapılır.

Formül (belge: "Kedi ile kullanıcı arasındaki bağ: EXP mantığı"):
  EXP = şiddet × yön
  - şiddet: beynin tepkiye verdiği güç (puan × alışma × keyif), seviye etkisinden ÖNCEKİ hali
  - yön:    beynin keyif tablosu (ayarlar.ruh_etkisi); artı iyi, eksi kötü

Kurallar:
  1. İyi olay, tepki kadar EXP getirir. Tepki yoksa EXP yok.
  2. Aynı iyi olay dakikada en fazla bir kez EXP verir (eşyalarda her eşya ayrı olaydır).
  3. (Kaldırıldı) Kötü olay EXP düşürmez: orta parmak sadece küsme klibini oynatır.
  4. Uyku, sıkılma ve yokluk EXP'yi değiştirmez.

Seviyeyi de beyin EXP'den kendisi hesaplar; router'dan beklenmez, B1 değişmez.
"""

from __future__ import annotations

from brain.ayarlar import Ayarlar
from brain.hafiza import Defter


def seviye_bul(exp: float, ay: Ayarlar) -> str:
    """EXP'ye karşılık gelen seviyenin adını döner (ör. 130 -> "Arkadaş")."""
    secilen = ay.seviyeler[0][1]
    for esik, ad in ay.seviyeler:
        if exp >= esik:
            secilen = ad
    return secilen


def yeni_defter(ay: Ayarlar) -> Defter:
    """Sıfırdan başlayan kedinin defteri: başlangıç EXP'si ve ona göre seviye."""
    return Defter(
        exp=ay.baslangic_exp, seviye=seviye_bul(ay.baslangic_exp, ay), uykuculuk=ay.baslangic_uykuculuk
    )


def exp_kazan(defter: Defter, anahtar: str, siddet: float, yon: float, zaman: float, ay: Ayarlar) -> float:
    """Kedinin bir olaya verdiği tepkiden EXP hesaplar ve deftere işler. Eklenen EXP'yi döner.

    anahtar: olay adı, eşyalarda "olay:eşya" (bardak ve kitap ayrı sayılsın diye).
    siddet:  seviye etkisinden önceki şiddet. Kedi tepki vermediyse bu fonksiyon çağrılmaz.
    yon:     ayarlar.ruh_etkisi'ndeki değer. Sıfır ya da eksiyse EXP değişmez (kötü olay düşürmez).
    zaman:   olayın zamanı (Unix sn). Dakikada bir kuralı için.
    """
    if yon <= 0 or siddet <= 0:
        return 0.0
    son = defter.son_exp_zamani.get(anahtar)
    # Saat geri gittiyse (son > zaman) kuralı uygulama, yoksa kedi saatlerce EXP alamaz.
    if son is not None and 0 <= zaman - son < ay.exp_tekrar_s:
        return 0.0
    eklenen = siddet * yon
    defter.exp = round(defter.exp + eklenen, 4)
    defter.son_exp_zamani[anahtar] = zaman
    defter.seviye = seviye_bul(defter.exp, ay)
    # Eski kayıtları temizle: süresi çoktan dolmuş zamanlar artık bir şeyi engellemez, defter şişmesin.
    defter.son_exp_zamani = {
        k: z for k, z in defter.son_exp_zamani.items() if zaman - z < ay.exp_tekrar_s * 10
    }
    return eklenen
