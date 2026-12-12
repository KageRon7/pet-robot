"""Tek tıkla başlatıcı. Sahibi: Kaan.

Kararı (Ferhat, 10 Ara): uygulama açılınca kamera, beyin+router, avatar ve robot bağlantısı kendiliğinden açılır.
Komut satırına bir şey yazmak gerekmez.

Yapılacaklar (Kaan):
1) Her parçayı (göz, router, avatar) QProcess ile ayrı süreç olarak başlat; bloklama yok.
2) Her parçanın durumunu (başlıyor / hazır / hata) sinyalle bildir; açılış ekranı bunu gösterecek.
3) Uygulama kapanınca hepsini düzgünce kapat.
4) Gerçek durum kaynağı: router'ın kararlarını ve robot/avatar bilgisini KediDurumu olarak yayan bir kaynak
   (hub/durum.py içindeki SahteKaynak ile aynı durum_geldi sinyali). Ortak priz (robot + avatar'a aynı anda gönderme)
   bunun ön koşulu.
"""
