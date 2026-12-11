import asyncio
import time

from router.animasyon import animasyon_oynat, kapat
from router.beyin_istemcisi import BaglamTutucu, beyne_sor, tik_sor
from tools.fake_events import SahteOlayUreteci

# REFLEKS TABLOSU: olay -> (animasyon, süre sn). Beyne sormadan hemen oynar.
# Sadece anında olması gereken tepkiler burada. Diğer olaylara (üzgün, esneme, sinirli...)
# beyin (brain/davranis.py) karar verir; refleks eklenirse kedi taklit eder ve beynin
# kararıyla üst üste iki animasyon gider (Ferhat'ın kararı, 13 Kasım).
REFLEKS_TABLOSU = {
    "user_arrived": ("idle", 0.0),
    "smile": ("smile", 1.5),
}
# SUSTURAN OLAYLAR: "şşş" ve "dur" el işaretleri. Kedi beyne sormadan anında idle'a döner
# ve SUSMA_S boyunca kendiliğinden bir şey yapmaz (tik kararları oynatılmaz; olaylara yine tepki verir).
SUSTURAN_OLAYLAR = {"shush", "stop"}
SUSMA_S = 30.0
_sus_bitis = 0.0  # susmanın bittiği an (time.monotonic() cinsinden); 0 = susmuyor
# OYUN MODU: uygulamadan gelen game_mode komutu (sözleşme D2) açar. Kullanıcı oyun oynarken kedi
# köşesinde uyur: olaylar beyne yine kaydedilir ama refleks, beyin kararı ve tik kararı oynatılmaz.
OYUN_MODU_KLIBI = "sleepy"
_oyun_modu = False

TIK_ARALIGI_S = 1.0  # davranış beyni ~1 sn'de bir tik bekliyor
AYNI_KARAR_S = 3.0  # aynı karar bu süre içinde ikinci kez gelirse tekrar oynatılmaz

# Arka plandaki beyin görevleri; referansı tutmazsak Python görevi silebilir.
ARKA_GOREVLER: set[asyncio.Task] = set()
_son_oynanan: tuple[object, float] | None = None  # (karar, time.monotonic())


def ad_al(deger) -> str:
    # Enum ise içindeki yazıyı, değilse kendisini döndürür.
    return str(getattr(deger, "value", deger))

# Oyun modu açık mı? (kedi köşesinde uyuyor, kendiliğinden bir şey yapmıyor)
def oyun_modu() -> bool:
    return _oyun_modu


# Oyun modunu açar ya da kapatır. Açılınca kedi uyur, kapanınca idle'a döner.
async def oyun_modu_ayarla(acik: bool) -> None:
    global _oyun_modu
    acik = bool(acik)
    if acik == _oyun_modu:
        return
    _oyun_modu = acik
    print(f"[ROUTER] oyun modu {'açık' if acik else 'kapalı'}")
    await animasyon_oynat(OYUN_MODU_KLIBI if acik else "idle", kaynak="uygulama")



def arka_planda(coro) -> None:
    gorev = asyncio.create_task(coro)
    ARKA_GOREVLER.add(gorev)
    gorev.add_done_callback(ARKA_GOREVLER.discard)


async def karari_oyna(cevap, kaynak: str) -> None:
    # Beynin kararını (Decision) oynatır. Tik ve olay aynı kararı verirse ikincisi atlanır.
    global _son_oynanan
    try:
        duygu = ad_al(cevap.emotion)
        sure = float(cevap.duration_s)
        sebep = cevap.reason
        klip = getattr(cevap, "clip", None)  # beyin belirli bir klip istediyse adı (yoksa None)
    except (AttributeError, TypeError, ValueError) as hata:
        # Saçma cevap: çökme, idle oynat ve devam et.
        print(f"[ROUTER] saçma cevap {cevap!r} ({hata!r}), idle'a dönülüyor")
        await animasyon_oynat("idle", kaynak="hata")
        return
    if _oyun_modu:
        return  # oyun modunda kedi uyur, beyin kararı oynatılmaz
    simdi = time.monotonic()
    if _son_oynanan is not None and _son_oynanan[0] == cevap and simdi - _son_oynanan[1] < AYNI_KARAR_S:
        return  # aynı karar az önce oynadı (tik işlediyse olay yolu tekrar getirir)
    _son_oynanan = (cevap, simdi)
    print(f"[ROUTER] {kaynak:<9} <- {duygu}{f' klip={klip}' if klip else ''} ({sebep})")
    await animasyon_oynat(duygu, kaynak=kaynak, sure_s=sure, klip=klip)


async def sor_ve_oyna(baglam_nesnesi) -> None:
    # Beyne sorar; cevap gelirse oynatır, gelmezse (None) çalan animasyon sürer.
    cevap = await beyne_sor(baglam_nesnesi)
    if cevap is not None:
        await karari_oyna(cevap, "karar")


async def tik_dongusu(baglam: BaglamTutucu, aralik_s: float = TIK_ARALIGI_S) -> None:
    # ~1 sn'de bir davranış beynine sorar: sıkılma, uyku, ilgi isteme, kendiliğinden eylemler buradan gelir.
    # Kedi susturulduysa (şşş / dur) tik kararları oynatılmaz.
    while True:
        await asyncio.sleep(aralik_s)
        try:
            karar = await tik_sor(baglam.olustur(time.time()))
            if karar is not None and time.monotonic() >= _sus_bitis:
                await karari_oyna(karar, "tik")
        except Exception as hata:
            # Tik bozulsa da router durmasın.
            print(f"[ROUTER] tik HATA: {hata!r}")




async def mesaji_isle(mesaj, baglam: BaglamTutucu) -> None:
    # Gözden gelen bir olayı işler: önce susturma, sonra refleks, sonra beyne soru.
    global _sus_bitis  # fonksiyon içinden modüldeki değişkeni değiştireceğimiz için gerekli
    if mesaj.kanal == "A2":
        olay = mesaj.veri.event
        ad = ad_al(olay)
        label = getattr(mesaj.veri, "label", None)  # eşya adı; eşya olayı değilse None
        simdi = time.time()
        baglam.olay_ekle(olay, simdi, label)  # beyin bir sonraki B1'de bu olayı (ve eşyayı) görür
        
        # OYUN MODU: olay hatırlandı ama kedi tepki vermez (kullanıcının oyununu bölmesin)
        if _oyun_modu:
            return

        # 0) SUSTURMA: "şşş" ya da "dur" -> anında idle, beyne SORMA, bir süre kendiliğinden eylem yok
        if ad in SUSTURAN_OLAYLAR:
            _sus_bitis = time.monotonic() + SUSMA_S
            print(f"[ROUTER] sus       <- {ad} ({SUSMA_S:.0f} sn kendiliğinden eylem yok)")
            await animasyon_oynat("idle", kaynak="refleks")
            return

        # 1) REFLEKS: beklemeden oynar
        if ad in REFLEKS_TABLOSU:
            animasyon, sure = REFLEKS_TABLOSU[ad]
            print(f"[ROUTER] refleks   <- {ad}")
            await animasyon_oynat(animasyon, kaynak="refleks", sure_s=sure)

        # 2) BEYİN: refleksten sonra aynı olay için soru gider, router beklemez
        print(f"[ROUTER] beyne soruluyor <- {ad}{f' ({label})' if label else ''}")
        arka_planda(sor_ve_oyna(baglam.olustur(simdi)))




async def router(kuyruk: asyncio.Queue, baglam: BaglamTutucu | None = None) -> None:
    # baglam dışarıdan verilirse tik görevi de aynı bağlamı kullanır.
    baglam = baglam or BaglamTutucu()
    while True:
        mesaj = await kuyruk.get()
        try:
            await mesaji_isle(mesaj, baglam)
        except Exception as hata:
            # Tek bir bozuk mesaj router'ı çökertmesin; kedi idle'a dönsün.
            print(f"[ROUTER] HATA: {hata!r}, idle'a dönülüyor")
            await animasyon_oynat("idle", kaynak="hata")
        finally:
            kuyruk.task_done()


async def main(sure_s: float = 15, hiz: float = 20) -> None:
    kuyruk: asyncio.Queue = asyncio.Queue(maxsize=100)
    baglam = BaglamTutucu()
    # Sahte üretecin B2 kararları kapalı: karar beyinden (brain/davranis.py) geliyor.
    uretec = SahteOlayUreteci(tohum=42, hiz=hiz, kanallar=("A2",))
    gorevler = [
        asyncio.create_task(uretec.kuyruga_aktar(kuyruk, sure_s=300)),
        asyncio.create_task(router(kuyruk, baglam)),
        asyncio.create_task(tik_dongusu(baglam)),
    ]
    try:
        await asyncio.sleep(sure_s)
    finally:
        for g in gorevler:
            g.cancel()
        await asyncio.gather(*gorevler, return_exceptions=True)
        await kapat()  # ESP32HAL varsa nötr komutu gider


if __name__ == "__main__":
    import sys

    if "--pencere" in sys.argv:
        # Simülatör penceresiyle, gerçek zamanlı. Tkinter ana thread'de, asyncio arka planda.
        import threading

        from router import animasyon
        from router.hal import simulator_penceresi_kur

        kok, hal = simulator_penceresi_kur()
        animasyon.hal_ayarla(hal)
        threading.Thread(target=lambda: asyncio.run(main(sure_s=120, hiz=1)), daemon=True).start()
        kok.mainloop()
    elif "--esp32" in sys.argv:
        # Wokwi'deki ESP32'ye bağlanır, gerçek zamanlı.
        from router import animasyon
        from router.hal import ESP32HAL

        animasyon.hal_ayarla(ESP32HAL())
        asyncio.run(main(sure_s=60, hiz=1))
    else:
        asyncio.run(main())