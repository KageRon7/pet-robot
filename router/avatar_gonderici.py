"""
Avatar bağlantısı: router'ın kararlarını ekrandaki kediye (avatar/PetAvatar) gönderir.

Ne işe yarar: Masadaki kedi ne oynarsa ekrandaki kedi de aynı ruh haline geçer; kamera
kullanıcının yüzünü görünce ekrandaki kedi de kullanıcıya bakar. "Aynı kedi, aynı beyin."

Nasıl: Avatar, UDP 5555 portunu dinliyor (avatar/PetAvatar/integration/robot_koprusu.py).
Her mesaj tek bir JSON paketi:
    {"emotion": "happy", "clip": null}          -> ruh hali (clip doluysa önce o klip aranır)
    {"look_x": -0.4, "look_y": 0.1}             -> bakış (-1..+1; x: -1 sol, y: -1 yukarı)

UDP neden? Bağlantı kurmak ya da cevap beklemek yok. Avatar kapalıysa paket sessizce kaybolur,
router donmaz ve çökmez (CLAUDE.md: hata toleranslı, bloklayan çağrı yok).

Ayarlar (.env):
    AVATAR=kapali      -> hiç gönderme (varsayılan: açık)
    AVATAR_PORT=5555   -> avatarın dinlediği port
"""

import json
import os
import socket
import time

from contracts import AVATAR_PORT, Emotion

VARSAYILAN_ADRES = "127.0.0.1"  # avatar aynı bilgisayarda çalışıyor
VARSAYILAN_PORT = AVATAR_PORT  # sözleşme D1 (5555), robot_koprusu.py ile aynı olmalı
BAKIS_HZ = 10.0  # kamera saniyede ~15 A1 yolluyor; avatara saniyede en fazla bu kadar bakış gider
BAKIS_MIN_FARK = 0.03  # bakış bundan az değiştiyse paket gönderme (gereksiz trafik olmasın)
YON_X = -1.0  # kamera görüntüsü aynalı değil: kullanıcı kendi sağına kayınca görüntüde sola kayar.
#               Avatar ters tarafa bakarsa 1.0 yap.
YON_Y = 1.0  # görüntüde y aşağı doğru artar, avatarda da +1 aşağı. Ters bakarsa -1.0 yap.

GECERLI_DUYGULAR = {e.value for e in Emotion}  # 7 duygu: idle, happy, curious, ...


class AvatarGonderici:
    """Ekrandaki kediye UDP ile ruh hali ve bakış gönderir. Asla hata fırlatmaz."""

    # Adres ve portu alır, gönderim için bir UDP soketi açar (bağlantı kurmaz, hiçbir şey beklemez).
    def __init__(self, adres: str = VARSAYILAN_ADRES, port: int = VARSAYILAN_PORT) -> None:
        self.hedef = (adres, port)
        self._son_bakis: tuple[float, float] | None = None
        self._son_bakis_zamani = -1e9
        self._uyarildi = False  # avatar kapalıysa her pakette log basmamak için
        try:
            self._soket: socket.socket | None = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self._soket.setblocking(False)  # gönderim router'ı asla bekletmesin
        except OSError as hata:
            print(f"[AVATAR] UDP soketi açılamadı ({hata}), avatar bağlantısı kapalı")
            self._soket = None

    # Bir sözlüğü JSON yapıp avatara gönderir. Gönderilebildiyse True döner.
    def _gonder(self, mesaj: dict) -> bool:
        if self._soket is None:
            return False
        try:
            self._soket.sendto(json.dumps(mesaj).encode("utf-8"), self.hedef)
            return True
        except OSError as hata:  # avatar kapalı, port kapalı, ağ hatası...: sadece bir kez söyle
            if not self._uyarildi:
                print(f"[AVATAR] gönderilemedi ({hata!r}), avatar açık mı? Router devam ediyor.")
                self._uyarildi = True
            return False

    # Ruh halini gönderir. duygu 7 duygudan biri değilse idle gönderilir.
    # klip: sadece belirli bir klip istendiyse dolu (avatar önce onu arar, bulamazsa duyguya göre seçer).
    def ruh_hali_gonder(self, duygu: str, klip: str | None = None) -> bool:
        duygu = str(duygu or "").strip().lower()
        if duygu not in GECERLI_DUYGULAR:
            duygu = Emotion.IDLE.value
        return self._gonder({"emotion": duygu, "clip": klip or None})

    # A1 yüz takibinden bakış gönderir. x, y: yüzün görüntüdeki yeri (0-1, sol üst 0,0).
    # Yüz yoksa, çok sık geliyorsa ya da bakış neredeyse aynıysa gönderilmez.
    def bakis_gonder(self, x: float | None, y: float | None, present: bool, simdi: float | None = None) -> bool:
        if not present or x is None or y is None:
            return False
        simdi = time.monotonic() if simdi is None else simdi
        if simdi - self._son_bakis_zamani < 1.0 / BAKIS_HZ:
            return False
        look_x = max(-1.0, min(1.0, YON_X * (x - 0.5) * 2))
        look_y = max(-1.0, min(1.0, YON_Y * (y - 0.5) * 2))
        if self._son_bakis is not None and max(
            abs(look_x - self._son_bakis[0]), abs(look_y - self._son_bakis[1])
        ) < BAKIS_MIN_FARK:
            return False
        self._son_bakis_zamani = simdi
        self._son_bakis = (look_x, look_y)
        return self._gonder({"look_x": round(look_x, 3), "look_y": round(look_y, 3)})

    # Program kapanırken soketi kapatır.
    def kapat(self) -> None:
        if self._soket is not None:
            self._soket.close()
            self._soket = None


class KapaliAvatar:
    """AVATAR=kapali iken kullanılır: aynı fonksiyonlar, hiçbir şey göndermez."""

    def ruh_hali_gonder(self, duygu: str, klip: str | None = None) -> bool:
        return False

    def bakis_gonder(self, x, y, present: bool, simdi: float | None = None) -> bool:
        return False

    def kapat(self) -> None:
        pass


_avatar: AvatarGonderici | KapaliAvatar | None = None


# .env'e bakıp avatar göndericisini bir kez kurar, sonra hep aynısını döner.
def avatar_al() -> AvatarGonderici | KapaliAvatar:
    global _avatar
    if _avatar is None:
        try:
            from dotenv import load_dotenv

            load_dotenv()
        except ImportError:
            pass
        if os.environ.get("AVATAR", "").strip().lower() in ("kapali", "kapalı", "0", "hayir", "hayır"):
            print("[AVATAR] kapalı (.env AVATAR=kapali)")
            _avatar = KapaliAvatar()
        else:
            
            _avatar = _acik_avatar()
    return _avatar

# .env'deki AVATAR_PORT'a (yoksa 5555) gönderen yeni bir gönderici kurar.
def _acik_avatar() -> AvatarGonderici:
    try:
        port = int(os.environ.get("AVATAR_PORT", VARSAYILAN_PORT))
    except ValueError:
        port = VARSAYILAN_PORT
    return AvatarGonderici(port=port)


# Çalışırken avatar bağlantısını açar ya da kapatır (uygulamadan gelen set_avatar komutu, sözleşme D2).
def avatar_ac_kapat(acik: bool) -> None:
    global _avatar
    simdiki = avatar_al()
    if acik and isinstance(simdiki, KapaliAvatar):
        _avatar = _acik_avatar()
        print("[AVATAR] açıldı (uygulama isteği)")
    elif not acik and not isinstance(simdiki, KapaliAvatar):
        getattr(simdiki, "kapat", lambda: None)()
        _avatar = KapaliAvatar()
        print("[AVATAR] kapatıldı (uygulama isteği)")


# Avatara paket gönderiliyor mu?
def avatar_acik_mi() -> bool:
    return not isinstance(avatar_al(), KapaliAvatar)





# Testlerde ya da elle denemede göndericiyi değiştirmek için.
def avatar_ayarla(gonderici) -> None:
    global _avatar
    _avatar = gonderici