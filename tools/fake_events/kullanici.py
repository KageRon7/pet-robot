"""
Sahte kullanıcı: kameranın önünde oturan hayali bir insan.

Gerçek Computer Vision kodu hazır olana kadar, onun göndereceği mesajları
(Sözleşme A1 ve A2) bu sınıf üretir. Kullanıcı masaya gelir, bir süre oturur,
arada gülümser, esner, robota bakar, el sallar, yüzünü kapatıp saklambaç oynar,
kameraya eşya gösterir; bazen yanına biri gelir ya da oda kararır; sonra kalkıp gider.
Çift olaylar hep sırayla gelir (face_covered -> face_uncovered, room_dark -> room_bright,
second_face_appeared -> second_face_gone, object_appeared -> object_gone). Bütün eşikler
sözleşmedekiyle aynıdır: user_arrived için 2 sn, user_left için 10 sn,
looking_at_robot_long için 3 sn.

Bu sınıf kendi saatini tutmaz; kaç saniye geçtiğini üreteç söyler. Böylece
testlerde 10 dakikalık bir oturumu bir saniyede simüle edebiliriz.
"""

import random
from dataclasses import dataclass

from contracts import EventType, FaceTrack, ObjectLabel, PerceptionEvent

# Sözleşme A2'deki süre eşikleri (saniye).
GELIS_ESIGI_S = 2.0
GIDIS_ESIGI_S = 10.0
BAKIS_ESIGI_S = 3.0


@dataclass
class KullaniciAyarlari:
    """Sahte kullanıcının ne kadar sık ne yapacağını belirleyen ayarlar."""

    masada_kalma_s: tuple[float, float] = (40.0, 120.0)  # oturma süresi aralığı
    uzakta_kalma_s: tuple[float, float] = (5.0, 40.0)  # 10 sn altı: user_left gitmez
    gulumseme_dakikada: float = 3.0
    esneme_dakikada: float = 1.0
    uyuklama_dakikada: float = 0.3
    bakma_s: tuple[float, float] = (1.0, 6.0)  # robota bakış süresi aralığı
    bakmama_s: tuple[float, float] = (10.0, 40.0)
    # --- Sözleşme 0.2 olayları (yeni_olaylar=False ise hiçbiri üretilmez) ---
    yeni_olaylar: bool = True
    el_isareti_dakikada: float = 1.5  # el sallama, başparmak, dur, şşş, selam, el yaklaştırma, evet/hayır
    orta_parmak_dakikada: float = 0.1
    saklambac_dakikada: float = 0.5  # her seferinde 1-4 tur kapat-aç
    bas_egme_dakikada: float = 0.3  # head_down_long (telefona dalma)
    esya_gosterme_dakikada: float = 0.4  # object_shown
    esya_gelme_dakikada: float = 0.4  # object_appeared, bir süre sonra object_gone
    ikinci_kisi_dakikada: float = 0.2  # second_face_appeared, sonra second_face_gone
    isik_dakikada: float = 0.1  # room_dark, sonra room_bright
    karanlik_s: tuple[float, float] = (20.0, 90.0)
    ikinci_kisi_s: tuple[float, float] = (5.0, 30.0)
    esya_masada_s: tuple[float, float] = (10.0, 60.0)


class SahteKullanici:
    """Her `adim` çağrısında bir A1 mesajı ve o anda biten A2 olaylarını üretir."""

    # Kullanıcıyı başlangıçta "uzakta" kurar; ilk geliş birkaç saniye içinde olur.
    def __init__(self, rnd: random.Random, ayarlar: KullaniciAyarlari | None = None):
        self._rnd = rnd
        self._ayar = ayarlar or KullaniciAyarlari()

        self._masada = False
        self._durum_baslangici: float | None = None  # masaya geliş / gidiş anı
        self._durum_bitisi: float | None = None  # bir sonraki geliş / gidiş anı
        self._gelis_bildirildi = False  # user_arrived gönderildi mi

        self._x, self._y = 0.5, 0.5
        self._bakiyor = False
        self._bakis_baslangici = 0.0
        self._bakis_bitisi = 0.0
        self._bakis_bildirildi = False

        self._mesgul_bitis = 0.0  # süren bir gülümseme/esneme bitmeden yenisi başlamaz
        self._karanlik_bitis: float | None = None  # oda karanlıksa ne zaman aydınlanacak
        self._ikinci_kisi_bitis: float | None = None
        self._masadaki_esyalar: dict[ObjectLabel, float] = {}  # eşya -> gideceği an
        self._bekleyen: list[tuple[float, PerceptionEvent]] = []  # (gönderilme anı, olay)

    # Bir zaman adımı ilerler: A1 mesajını ve gönderilme zamanı gelen A2 olaylarını döndürür.
    def adim(self, simdi: float, dt: float) -> tuple[FaceTrack, list[PerceptionEvent]]:
        if self._durum_bitisi is None:
            # İlk adım: kullanıcı 1-3 sn sonra masaya gelecek.
            self._durum_baslangici = simdi
            self._durum_bitisi = simdi + self._rnd.uniform(1.0, 3.0)

        self._gelme_gitme(simdi)
        if self._masada:
            self._yuzu_oynat(dt)
            self._bakisi_guncelle(simdi)
            self._ifade_dene(simdi, dt)
        if self._ayar.yeni_olaylar:
            self._ortam_dene(simdi, dt)

        hazir = [olay for zaman, olay in self._bekleyen if zaman <= simdi]
        self._bekleyen = [(z, o) for z, o in self._bekleyen if z > simdi]
        return self._yuz_takibi(simdi), hazir

    # Kullanıcının masaya gelişini ve gidişini yönetir; eşikler aşılınca olay üretir.
    def _gelme_gitme(self, simdi: float) -> None:
        if simdi >= self._durum_bitisi:
            self._masada = not self._masada
            self._durum_baslangici = simdi
            aralik = self._ayar.masada_kalma_s if self._masada else self._ayar.uzakta_kalma_s
            self._durum_bitisi = simdi + self._rnd.uniform(*aralik)
            if self._masada:
                self._bakiyor = False
                self._bakis_bitisi = simdi + self._rnd.uniform(*self._ayar.bakmama_s)

        sure = simdi - self._durum_baslangici
        if self._masada and not self._gelis_bildirildi and sure >= GELIS_ESIGI_S:
            self._gelis_bildirildi = True
            self._olay_ekle(simdi, EventType.USER_ARRIVED, self._durum_baslangici, 0.0)
        elif not self._masada and self._gelis_bildirildi and sure >= GIDIS_ESIGI_S:
            self._gelis_bildirildi = False
            self._olay_ekle(simdi, EventType.USER_LEFT, self._durum_baslangici, 0.0)

    # Yüzün kameradaki konumunu küçük rastgele adımlarla kaydırır (0-1 arasında tutar).
    def _yuzu_oynat(self, dt: float) -> None:
        self._x = min(0.95, max(0.05, self._x + self._rnd.gauss(0, 0.10) * dt**0.5))
        self._y = min(0.95, max(0.05, self._y + self._rnd.gauss(0, 0.05) * dt**0.5))

    # Kullanıcının robota bakıp bakmadığını değiştirir; 3 sn'yi geçen bakışta olay üretir.
    def _bakisi_guncelle(self, simdi: float) -> None:
        if simdi >= self._bakis_bitisi:
            self._bakiyor = not self._bakiyor
            aralik = self._ayar.bakma_s if self._bakiyor else self._ayar.bakmama_s
            self._bakis_baslangici = simdi
            self._bakis_bitisi = simdi + self._rnd.uniform(*aralik)
            self._bakis_bildirildi = False

        sure = simdi - self._bakis_baslangici
        if self._bakiyor and not self._bakis_bildirildi and sure >= BAKIS_ESIGI_S:
            self._bakis_bildirildi = True
            if self._gelis_bildirildi:
                self._olay_ekle(simdi, EventType.LOOKING_AT_ROBOT_LONG, self._bakis_baslangici, sure)

    # Gülümseme, esneme veya uyuklamayı dakikadaki ortalama sıklığa göre rastgele başlatır.
    def _ifade_dene(self, simdi: float, dt: float) -> None:
        if not self._gelis_bildirildi or simdi < self._mesgul_bitis:
            return
        secenekler: list[tuple[EventType, float, tuple[float, float]]] = [
            (EventType.SMILE, self._ayar.gulumseme_dakikada, (0.5, 3.0)),
            (EventType.YAWN, self._ayar.esneme_dakikada, (1.5, 4.0)),
            (EventType.DROWSY, self._ayar.uyuklama_dakikada, (5.0, 20.0)),
        ]
        for olay_tipi, dakikada, sure_araligi in secenekler:
            if self._rnd.random() < dakikada / 60.0 * dt:
                sure = self._rnd.uniform(*sure_araligi)
                self._mesgul_bitis = simdi + sure
                # PerceptionEvent bittiğinde gönderilir; t başladığı anı, duration_s süresini taşır.
                self._olay_ekle(simdi + sure, olay_tipi, simdi, sure)
                return
        if self._ayar.yeni_olaylar:
            self._el_ve_bas_dene(simdi, dt)

    # Sözleşme 0.2 el ve baş olaylarını (işaretler, saklambaç, eşya gösterme, baş eğme) dener.
    def _el_ve_bas_dene(self, simdi: float, dt: float) -> None:
        ay = self._ayar
        kalan = self._durum_bitisi - simdi  # kullanıcı kalkmadan önce bitmesi gerekenler için
        if self._rnd.random() < ay.el_isareti_dakikada / 60.0 * dt:
            olay_tipi = self._rnd.choice([
                EventType.HAND_WAVE, EventType.THUMBS_UP, EventType.STOP, EventType.SHUSH,
                EventType.SALUTE, EventType.HAND_NEAR, EventType.ANSWER_YES, EventType.ANSWER_NO,
            ])
            sure = self._rnd.uniform(0.5, 2.0)
            self._mesgul_bitis = simdi + sure
            self._olay_ekle(simdi + sure, olay_tipi, simdi, sure)
        elif self._rnd.random() < ay.orta_parmak_dakikada / 60.0 * dt:
            sure = self._rnd.uniform(0.5, 1.5)
            self._mesgul_bitis = simdi + sure
            self._olay_ekle(simdi + sure, EventType.MIDDLE_FINGER, simdi, sure)
        elif self._rnd.random() < ay.saklambac_dakikada / 60.0 * dt:
            self._saklambac_oyna(simdi, kalan)
        elif self._rnd.random() < ay.bas_egme_dakikada / 60.0 * dt:
            sure = self._rnd.uniform(10.0, 30.0)
            if sure < kalan:
                self._mesgul_bitis = simdi + sure
                self._olay_ekle(simdi + sure, EventType.HEAD_DOWN_LONG, simdi, sure)
        elif self._rnd.random() < ay.esya_gosterme_dakikada / 60.0 * dt:
            sure = self._rnd.uniform(1.0, 4.0)
            self._mesgul_bitis = simdi + sure
            self._olay_ekle(simdi + sure, EventType.OBJECT_SHOWN, simdi, sure, self._rnd.choice(list(ObjectLabel)))

    # Saklambaç: 1-4 tur "yüzü kapat (1-6 sn) -> aç". Arada bazen çok uzun saklanır (oyun dışı).
    def _saklambac_oyna(self, simdi: float, kalan: float) -> None:
        zaman = simdi
        for _ in range(self._rnd.randint(1, 4)):
            kapali = self._rnd.uniform(1.0, 6.0) if self._rnd.random() < 0.9 else self._rnd.uniform(12.0, 20.0)
            if zaman + kapali + 1 > simdi + kalan:
                break  # kullanıcı kalkmadan önce bitmeyecekse başlatma
            self._olay_ekle(zaman, EventType.FACE_COVERED, zaman, 0.0)
            # face_uncovered'da duration_s = yüzün kaç sn kapalı kaldığı (sözleşme)
            self._olay_ekle(zaman + kapali, EventType.FACE_UNCOVERED, zaman, kapali)
            zaman += kapali + self._rnd.uniform(1.0, 4.0)
        self._mesgul_bitis = zaman

    # Kullanıcıdan bağımsız ortam olayları: oda ışığı, ikinci kişi, masaya gelip giden eşyalar.
    def _ortam_dene(self, simdi: float, dt: float) -> None:
        ay = self._ayar
        if self._karanlik_bitis is not None and simdi >= self._karanlik_bitis:
            self._karanlik_bitis = None
            self._olay_ekle(simdi, EventType.ROOM_BRIGHT, simdi, 0.0)
        elif self._karanlik_bitis is None and self._rnd.random() < ay.isik_dakikada / 60.0 * dt:
            self._karanlik_bitis = simdi + self._rnd.uniform(*ay.karanlik_s)
            self._olay_ekle(simdi, EventType.ROOM_DARK, simdi, 0.0)

        if self._ikinci_kisi_bitis is not None and (simdi >= self._ikinci_kisi_bitis or not self._masada):
            self._olay_ekle(simdi, EventType.SECOND_FACE_GONE, simdi, 0.0)
            self._ikinci_kisi_bitis = None
        elif (
            self._ikinci_kisi_bitis is None
            and self._gelis_bildirildi
            and self._rnd.random() < ay.ikinci_kisi_dakikada / 60.0 * dt
        ):
            self._ikinci_kisi_bitis = simdi + self._rnd.uniform(*ay.ikinci_kisi_s)
            self._olay_ekle(simdi, EventType.SECOND_FACE_APPEARED, simdi, 0.0)

        for label, bitis in list(self._masadaki_esyalar.items()):
            if simdi >= bitis:
                del self._masadaki_esyalar[label]
                self._olay_ekle(simdi, EventType.OBJECT_GONE, simdi, 0.0, label)
        if self._masada and self._rnd.random() < ay.esya_gelme_dakikada / 60.0 * dt:
            bos = [e for e in ObjectLabel if e not in self._masadaki_esyalar]
            if bos:
                label = self._rnd.choice(bos)
                self._masadaki_esyalar[label] = simdi + self._rnd.uniform(*ay.esya_masada_s)
                self._olay_ekle(simdi, EventType.OBJECT_APPEARED, simdi, 0.0, label)

    # Bir A2 olayını, gönderilme anı gelene kadar bekleyenler listesine koyar.
    # label sadece eşya olaylarında verilir (sözleşme: object_* olaylarında zorunlu, diğerlerinde yasak).
    def _olay_ekle(
        self, gonderim: float, olay_tipi: EventType, baslangic: float, sure: float, label: ObjectLabel | None = None
    ) -> None:
        olay = PerceptionEvent(
            t=round(baslangic, 2),
            event=olay_tipi,
            confidence=round(self._rnd.uniform(0.6, 0.99), 2),
            duration_s=round(sure, 1),
            label=label,
        )
        self._bekleyen.append((gonderim, olay))

    # O anki duruma göre bir A1 yüz takip mesajı oluşturur.
    def _yuz_takibi(self, simdi: float) -> FaceTrack:
        if not self._masada:
            return FaceTrack(t=round(simdi, 2), present=False, looking_at_robot=False)
        return FaceTrack(
            t=round(simdi, 2),
            present=True,
            x=round(self._x, 3),
            y=round(self._y, 3),
            looking_at_robot=self._bakiyor,
        )