# hafiza/ — Kedinin arşivi

Beyin hesaplar, arşiv saklar. Defter `veri/kedi_defteri.db` dosyasındadır (git'e girmez).

`SqliteDefter`, sözleşme H'deki `DefterDeposu`'dur (`contracts/hafiza.py`).

```python
from contracts import Defter, GunlukNotu
from hafiza import SqliteDefter

arsiv = SqliteDefter()
defter = arsiv.yukle() or Defter()   # None: kedi sıfırdan başlar
arsiv.kaydet(defter)                 # günlük hariç her şey; True/False
arsiv.not_ekle(GunlukNotu(zaman=time.time(), metin="...", sebep="smile"))
```

- Fonksiyonlar senkron; asyncio içinde `await asyncio.to_thread(arsiv.kaydet, defter)`.
- Zamanlar Unix saniyesi (ondalıklı).
- `kaydet` ayarları da yeniden yazar (sözleşme H, kural 5).
- `yukle()` son 100 notu eskiden yeniye getirir.
- Bozuk ya da farklı yapıdaki dosya silinmez, `kedi_defteri.bozuk-<tarih>.db` olur.
- Dosya kilitliyse `yukle()` None döner ve o oturumda üstüne yazılmaz.
- Günlük sayfası: `python -m hafiza.sayfalar` (sadece okur).

**Gizlilik sınırı:** ikili veri sütunu yok, uzun ya da kodlanmış görünen metin reddedilir.
Bilerek küçük parçalara bölünmüş veriyi bu kontrol yakalayamaz.
