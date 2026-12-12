"""Bağ ve Günlük sayfaları: defterde yazanı olduğu gibi gösterir, hesap yapmaz, yazmaz.

Çalıştırma (pet-robot klasöründe):
    python -m hafiza.sayfalar
"""

from __future__ import annotations

from hafiza.defter import Defter, SqliteDefter

YENILEME_MS = 2000
BOS = "Defter henüz boş."


# Bağ sayfasının metni: beynin verdiği puan, seviye ve alışkanlık sayıları.
def bag_metni(defter: Defter | None) -> str:
    if defter is None:
        return BOS
    satirlar = [f"Seviye: {defter.seviye}", f"EXP: {defter.exp}"]
    if defter.aliskanliklar:
        satirlar += ["", "Alışkanlıklar (işe yarayan / deneme):"]
        satirlar += [f"  {a.durum} → {a.tepki}: {a.ise_yarama} / {a.deneme}" for a in defter.aliskanliklar]
    return "\n".join(satirlar)


# Günlük sayfasının metni: en yeni not en üstte, saat bilgisayarın yerel saatiyle.
def gunluk_metni(defter: Defter | None) -> str:
    if defter is None or not defter.gunluk:
        return "Henüz not yok."
    satirlar = []
    for n in reversed(defter.gunluk):
        sebep = f"  ({n.sebep})" if n.sebep else ""
        satirlar.append(f"{n.zaman.astimezone():%d.%m.%Y %H:%M}  {n.metin}{sebep}")
    return "\n".join(satirlar)


# İki sekmeli küçük pencereyi açar ve birkaç saniyede bir defterden tazeler.
def pencere_ac() -> None:
    import tkinter as tk
    from tkinter import ttk

    arsiv = SqliteDefter(salt_okunur=True)
    kok = tk.Tk()
    kok.title("Kedi Arşivi")
    sekmeler = ttk.Notebook(kok)
    sekmeler.pack(fill="both", expand=True)
    alanlar = []
    for baslik, uretici in (("Bağ", bag_metni), ("Günlük", gunluk_metni)):
        alan = tk.Text(sekmeler, width=70, height=22, wrap="word", state="disabled")
        sekmeler.add(alan, text=baslik)
        alanlar.append((alan, uretici))

    # Metin değiştiyse ekrana yazar (değişmediyse kaydırma yeri bozulmasın).
    def tazele() -> None:
        defter = arsiv.yukle()
        for alan, uretici in alanlar:
            metin = uretici(defter)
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
