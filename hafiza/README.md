# hafiza/ — Kedinin arşivi

Beyin hesaplar, arşiv saklar. Defter `veri/kedi_defteri.db` dosyasındadır (git'e girmez).

```python
from hafiza import SqliteDefter, Defter, GunlukNotu

arsiv = SqliteDefter()
defter = arsiv.yukle() or Defter()   # None: kedi sıfırdan başlar
arsiv.kaydet(defter)                 # günlük hariç her şey; True/False
arsiv.not_ekle(GunlukNotu(zaman, "metin", "sebep"))
```

- Fonksiyonlar senkron; asyncio içinde `await asyncio.to_thread(arsiv.kaydet, defter)`.
- Zamanlar UTC ve saat dilimli döner. Karşılaştırırken dilimli zaman kullanın.
- `yukle()` son 100 notu eskiden yeniye getirir.
- Bozuk ya da farklı sürümlü dosya silinmez, `kedi_defteri.bozuk-<tarih>.db` olur.
- Dosya kilitliyse `yukle()` None döner ve o oturumda üstüne yazılmaz.
- Sayfalar: `python -m hafiza.sayfalar` (sadece okur).

**Gizlilik sınırı:** ikili veri sütunu yok, uzun ya da kodlanmış görünen metin reddedilir.
Bilerek küçük parçalara bölünmüş veriyi bu kontrol yakalayamaz.
