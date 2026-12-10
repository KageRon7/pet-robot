# Kedi Merkezi (hub/)

Robotu ve avatarı **tek tıkla başlatan**, izleyen ve ayarlayan masaüstü uygulaması (PySide6).
Kendisi düşünmez: beynin kararını gösterir, robot ve avatarın durumunu izler.

```
python -m hub                 # normal kullanıcı
python -m hub --gelistirici   # gizli geliştirici odasıyla
python -m pytest hub          # testler
```

Şimdilik **sahte veriyle** çalışır (`hub/durum.py` → `SahteKaynak`, her 2 sn rastgele duygu).
Gerçek kaynak hazır olunca aynı `durum_geldi` sinyalini yayacak; odalar değişmeyecek.

## Odalar ve sahipleri

| Dosya | Oda | Sahibi |
|---|---|---|
| `sayfalar/ev.py` | Kedinin Evi: canlı yüz, duygu + neden, robot/avatar kartları | Onur + Reşat |
| `statlar.py`, `sayfalar/statlar.py` | Statlar: duygu çubukları, hiç düşmeyen bağ puanı | Azat |
| `sayfalar/ozellestirme.py` | Ad, göz rengi, kişilik ayarları | Ferhat + Tuğra |
| `sayfalar/gelistirici.py` | Senkron kontrolü, ack, elle deneme, log | Eda (+ Kaan) |
| `baslatici.py` | Tek tıkla başlatma + gerçek durum kaynağı + ortak priz | Kaan |
| (sonra) kamera kartı | Kamera aç/kapa, olay listesi | Mustafa |

Kurallar: herkes sadece kendi dosyasında çalışır; `durum.py` içindeki `KediDurumu` alanlarını değiştirmek
gerekiyorsa önce Ferhat'a sor (ileride resmi sözleşme olacak). Bir oda hata verirse pencere çalışmaya devam eder.
Gizlilik: uygulamaya kamera ya da ekran görüntüsü **asla** gelmez, sadece olay adları.
