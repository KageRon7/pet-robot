"""Günlük sayfası: defterdeki notları olduğu gibi gösterir, hesap yapmaz, yazmaz.

Bağ puanı, seviye ve uyku karakteri kullanıcıya gösterilmez (12 Aralık kararı).

Çalıştırma (pet-robot klasöründe):
    python -m hafiza.sayfalar
"""

from __future__ import annotations

from datetime import datetime

from contracts import Defter
from hafiza.defter import SqliteDefter

YENILEME_MS = 2000


# Unix zamanını bilgisayarın yerel saatine çevirir; anlamsız bir sayıysa soru işareti yazar.
def _saat(zaman: float) -> str:
    try:
        return f"{datetime.fromtimestamp(zaman):%d.%m.%Y %H:%M}"
    except (ValueError, OverflowError, OSError):
        return "?"


# Günlük sayfasının metni: en yeni not en üstte.
def gunluk_metni(defter: Defter | None) -> str:
    if defter is None or not defter.gunluk:
        return "Henüz not yok."
    satirlar = []
    for n in reversed(defter.gunluk):
        sebep = f"  ({n.sebep})" if n.sebep else ""
        satirlar.append(f"{_saat(n.zaman)}  {n.metin}{sebep}")
    return "\n".join(satirlar)


# Küçük pencereyi açar ve birkaç saniyede bir defterden tazeler.
def pencere_ac() -> None:
    import tkinter as tk

    arsiv = SqliteDefter(salt_okunur=True)
    kok = tk.Tk()
    kok.title("Kedinin Günlüğü")
    alan = tk.Text(kok, width=70, height=22, wrap="word", state="disabled")
    alan.pack(fill="both", expand=True)

    # Metin değiştiyse ekrana yazar (değişmediyse kaydırma yeri bozulmasın).
    def tazele() -> None:
        metin = gunluk_metni(arsiv.yukle())
        if alan.get("1.0", "end-1c") != metin:
            alan.configure(state="normal")
            alan.delete("1.0", "end")
            alan.insert("1.0", metin)
            alan.configure(state="disabled")
        kok.after(YENILEME_MS, tazele)

    tazele()
    kok.mainloop()


if __name__ == "__main__":
    pencere_ac()
