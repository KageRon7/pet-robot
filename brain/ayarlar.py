"""Davranış ağacının bütün ayarları tek yerde: süreler, olasılıklar, tepkiler, klip adları.

Bir şeyi değiştirmek istediğinde (örneğin uyku süresini) başka hiçbir dosyaya dokunma,
sadece buraya bak. Simülatörde hızlı denemek için Ayarlar.hizli() kullanılır.
"""

from dataclasses import dataclass, field, replace
from typing import NamedTuple

from brain.oyun import OyunAlismasi


class Tepki(NamedTuple):
    """Bir tepkinin tarifi: hangi duygu, ne şiddette, kaç sn, hangi klip (yoksa None)."""

    duygu: str
    siddet: float
    sure_s: float
    klip: str | None = None


# Klip adları = motion/clips/ içindeki dosya adları (.json olmadan).
# Bilinmeyen ad olursa router yok sayar ve duyguya göre devam eder, yani sistem durmaz.
KLIP_SIKILMA = "Im_so_boored"
KLIP_MERAK = "curious"
KLIP_MERAK_2 = "curious2"
KLIP_MUTLU = "happy"
KLIP_OYUN = "playful"
KLIP_UZGUN = "sad"
KLIP_UYKU = "sleepy"
KLIP_KORKU = "startled"
KLIP_KOSE = "koseye_cekilme"  # Tuğra, 9 Ara: kulaklar aşağı, köşeye çekilme
KLIP_GULUMSEME = "smile"
KLIP_ILGI_ISTEME = "ilgi_isteme"  # özel klip (special): sadece adıyla oynar
KLIP_TSUNDERE = "tsundere"  # özel klip: "aslında küs değilim ama..." barışma hali
KLIP_IRKILME = "irkilerek_uyanma"  # özel klip: uykudan ırkılarak uyanma (dosya: ırkılerek_uyanma.json)
KLIP_HAFIF_UYKU = "hafif_uyku"
# Tuğra'nın 7 yeni klibi (9 Ara, hepsi özel klip: sadece adıyla oynar). KLIP_KOSE de onlardan.
KLIP_EL_SALLAMA_SELAM = "el_sallamaya_karsilik_selam"  # dosya: el_sallamaya_karşilik_selam.json
KLIP_ASKER_SELAMI = "asker_selamina_karsilik_selam"
KLIP_OYUN_KOLU = "oyun_koluna_heyecanla_bakma"
KLIP_CE_EE = "saklambacta_ce_ee"
KLIP_SUSMA = "sss_e_kulak_indirip_susma"
KLIP_KUSUP_ARKASINI_DONME = "orta_parmaga_kusup_arkasini_donme"
KLIP_DERIN_UYKU = "derin_uyku"  # dosya: derın_uyku.json
KLIP_YAVAS_UYANMA = "yavas_uyanma"
# İstek klipleri (brain/istekler.py). Hub bu adlara bakıp düşünce balonunu gösterir.
# Dosyaları henüz yok: router bilinmeyen adı yok sayar, duyguya göre klip oynatır.
KLIP_MAMA_ISTEME = "mama_isteme"
KLIP_SU_ISTEME = "su_isteme"
KLIP_OYUN_ISTEME = "oyun_isteme"
KLIP_OKSANMA_ISTEME = "oksanma_isteme"
KLIP_UYKU_GELDI = "uyku_geldi"
KLIP_KUM_KIRLI = "kum_kirli"


def _varsayilan_tepkiler() -> dict[str, Tepki]:
    # Olay adı -> ilk tepki. (smile/yawn/user_left gibi adlar contracts.EventType değerleridir.)
    return {
        "smile": Tepki("happy", 0.8, 5, KLIP_MUTLU),
        "looking_at_robot_long": Tepki("playful", 0.6, 5, KLIP_OYUN),
        "yawn": Tepki("sleepy", 0.6, 8, KLIP_UYKU),  # esneme klibi yok: uykulu klibi
        "drowsy": Tepki("sleepy", 0.5, 10, KLIP_UYKU),
        "angry": Tepki("idle", 0.3, 10, KLIP_KOSE),  # sessizce geri çekilir, kulaklar aşağı (ürkmez)
        "surprised": Tepki("curious", 0.6, 5, KLIP_MERAK),
        "user_left": Tepki("curious", 0.5, 6, KLIP_MERAK),  # üzülmez, merakla arkasından bakar
        # --- Sözleşme 0.2 (8 Aralık) yeni olaylar ---
        # El ve yüz (face_covered / face_uncovered saklambaç oyununda, aşağıda ayrı ayarlar var)
        "hand_near": Tepki("curious", 0.6, 4, KLIP_MERAK_2),  # el yaklaştı: koklamaya uzanır
        # Baş
        "head_down_long": Tepki("playful", 0.4, 5, KLIP_ILGI_ISTEME),  # telefona daldı: ilgi ister
        "answer_yes": Tepki("happy", 0.5, 3, KLIP_GULUMSEME),  # kafa "evet": onaylanmış gibi sevinir
        "answer_no": Tepki("sad", 0.3, 3, KLIP_UZGUN),  # kafa "hayır": hafifçe boynunu büker
        # Oda ışığı
        "room_dark": Tepki("sleepy", 0.6, 10, KLIP_HAFIF_UYKU),  # oda karardı: uykusu gelir
        "room_bright": Tepki("curious", 0.5, 4, KLIP_MERAK),  # oda aydınlandı (uyuyorsa ayrı tepki)
        # İkinci kişi
        "second_face_appeared": Tepki("curious", 0.7, 5, KLIP_MERAK_2),  # yabancı biri: çok meraklı
        "second_face_gone": Tepki("idle", 0.3, 4, KLIP_MERAK),  # misafir gitti: arkasından bakar, rahatlar
        # El işaretleri (middle_finger küsme, stop/shush sessizlik: aşağıda ayrı ayarlar var)
        "hand_wave": Tepki("happy", 0.8, 5, KLIP_EL_SALLAMA_SELAM),  # el salladı: mutlu, selamla karşılık
        "thumbs_up": Tepki("happy", 0.7, 4, KLIP_GULUMSEME),  # başparmak: gururlanır
        "middle_finger": Tepki("sad", 0.6, 30, KLIP_KUSUP_ARKASINI_DONME),  # küsüp arkasını döner, köşeye çekilir
        "stop": Tepki("idle", 0.3, 4, None),  # "dur": olduğu yerde durur, bir süre kendi kendine bir şey yapmaz
        "shush": Tepki("sleepy", 0.3, 6, KLIP_SUSMA),  # "şşş": kulaklarını indirip susar
        "salute": Tepki("playful", 0.7, 4, KLIP_ASKER_SELAMI),  # asker selamı: selamla karşılık
        # Eşyalar (object_shown'da eşyaya göre özel tepki: eşya_tepkileri)
        "object_appeared": Tepki("curious", 0.5, 4, KLIP_MERAK),  # masaya bir şey geldi
        "object_gone": Tepki("idle", 0.2, 3, None),  # eşya gitti: umursamaz
        "object_shown": Tepki("curious", 0.8, 5, KLIP_MERAK_2),  # "bak ne var": iyice eğilip bakar
    }


def _varsayilan_esya_tepkileri() -> dict[str, Tepki]:
    # object_shown'da gösterilen eşyaya (label, contracts.ObjectLabel) göre tepki.
    # Listede olmayan eşya ya da label gelmezse tepkiler["object_shown"] kullanılır.
    return {
        "sports ball": Tepki("playful", 0.9, 6, KLIP_OYUN),  # top: oyun!
        "teddy bear": Tepki("playful", 0.8, 5, KLIP_OYUN),  # oyuncak ayı: arkadaş
        "bear": Tepki("playful", 0.8, 5, KLIP_OYUN),  # tanıyıcı oyuncak ayıya bazen "bear" der
        "game controller": Tepki("playful", 0.7, 5, KLIP_OYUN_KOLU),  # oyun kolu: heyecanla bakar
        "scissors": Tepki("startled", 0.5, 4, KLIP_KORKU),  # makas: ürker
        "umbrella": Tepki("startled", 0.4, 4, KLIP_KORKU),  # şemsiye (açılınca korkutucu)
        "book": Tepki("sleepy", 0.4, 5, KLIP_UYKU),  # kitap: esnetir
        "cup": Tepki("curious", 0.6, 4, KLIP_MERAK),
        "bowl": Tepki("happy", 0.7, 5, KLIP_MUTLU),  # kâse: mama mı?
    }


def _varsayilan_uzuntu() -> tuple[Tepki, Tepki, Tepki]:
    # Kullanıcı üzgünken merdiven: 1) merak 2) oyun teklifi 3) köşesine çekilme
    return (
        Tepki("curious", 0.5, 6, KLIP_MERAK),
        Tepki("playful", 0.6, 6, KLIP_OYUN),
        Tepki("idle", 0.2, 30, KLIP_KOSE),
    )


def _varsayilan_karsilama() -> dict[str, Tepki]:
    # Geri gelince karşılama, yokluk süresine göre küçük / orta / büyük.
    return {
        "kucuk": Tepki("curious", 0.4, 4, KLIP_MERAK),
        "orta": Tepki("happy", 0.65, 5, KLIP_MUTLU),
        "buyuk": Tepki("playful", 0.95, 7, KLIP_OYUN),
    }


def _varsayilan_istek_tepkileri() -> dict[str, Tepki]:
    # Hub ihtiyacı -> kedinin isteği. Balon içeriği Hub'da (ör. mama_isteme: "🐟 Miyaaav!").
    return {
        "tokluk": Tepki("curious", 0.6, 5, KLIP_MAMA_ISTEME),
        "su": Tepki("curious", 0.4, 4, KLIP_SU_ISTEME),
        "eglence": Tepki("playful", 0.6, 5, KLIP_OYUN_ISTEME),
        "bakim": Tepki("happy", 0.4, 5, KLIP_OKSANMA_ISTEME),
        "enerji": Tepki("sleepy", 0.4, 5, KLIP_UYKU_GELDI),
        "tuvalet": Tepki("curious", 0.3, 4, KLIP_KUM_KIRLI),
    }


def _varsayilan_ruh_etkisi() -> dict[str, float]:
    # Her olayın ruh haline etkisi (-1 üzgün ... +1 keyifli).
    return {
        "smile": 0.5,
        "looking_at_robot_long": 0.2,
        "user_arrived": 0.2,
        "user_left": 0.0,  # kalkınca üzülmez
        "sad": 0.0,  # kullanıcı üzgünken kedi onunla birlikte üzülmez
        "angry": -0.2,
        "yawn": -0.05,
        # Sözleşme 0.2
        "hand_wave": 0.4,
        "thumbs_up": 0.4,
        "salute": 0.2,
        "answer_yes": 0.1,
        "answer_no": -0.05,
        "face_uncovered": 0.3,  # saklambaç eğlencelidir
        "object_shown": 0.2,
        "second_face_appeared": 0.05,
        "middle_finger": -0.6,  # çok kırılır
        "stop": -0.05,
        "shush": -0.05,
    }


@dataclass(frozen=True)
class Ayarlar:
    # --- Merdiven süreleri (saniye) ---
    sikilma_s: float = 10.0  # yeni bir şey olmazsa sıkılma
    uyku_s: float = 300.0  # 5 dk yeni bir şey olmazsa uyku
    # True: sıkılma sadece bir ilgiden (gülümseme, uzun bakış) sonra gelir.
    # False: hiçbir şey olmazsa dinlenirken de 10 sn sonra sıkılır (dinlenme 10 sn sürer).
    sikilma_sadece_ilgiden_sonra: bool = True

    # --- Olay takibi ---
    taze_olay_s: float = 10.0  # bundan eski olay (program yeni açıldı) tepki doğurmaz
    olay_tekrar_toleransi_s: float = 2.0  # aynı olayı iki kez saymamak için zaman toleransı
    gorulen_saklama_s: float = 330.0  # B1 son 5 dk'yı taşır

    # --- Ruh hali ---
    ruh_hali_yari_omur_s: float = 180.0  # ruh hali bu sürede yarıya iner
    ruh_etkisi: dict[str, float] = field(default_factory=_varsayilan_ruh_etkisi)
    ruh_siddet_etkisi: float = 0.2  # tam keyifli kedi tepkileri %20 büyük yapar

    # --- Alışma ve tepkisizlik ---
    alisma_artis: float = 0.25  # her olayda alışma puanı artışı
    alisma_yari_omur_s: float = 300.0  # alışma puanı bu sürede yarıya iner
    alisma_taban: float = 0.3  # alışınca tepki en az bu kadarı kalır
    sessiz_taban_olasilik: float = 0.08  # bazen hiç tepki verme
    sessiz_alisma_katsayisi: float = 0.4  # alıştıkça sessiz kalma artar
    sessiz_en_fazla: float = 0.6
    # Bunlara alışılmaz ve "bazen tepki verme" uygulanmaz: oyun ve küsme her seferinde çalışmalı.
    alisma_disi: frozenset[str] = frozenset(
        {"user_arrived", "user_left", "sad", "face_covered", "face_uncovered", "middle_finger"}
    )

    # Kediyi "ilgilenme" basamağına geçiren olaylar (bunlardan 10 sn sonra sıkılabilir).
    ilgi_olaylari: frozenset[str] = frozenset(
        {"smile", "looking_at_robot_long", "hand_wave", "thumbs_up", "salute", "face_uncovered", "object_shown"}
    )

    # --- Üzüntü merdiveni ---
    uzuntu_asama_min_aralik_s: float = 20.0  # bu süre dolmadan aşama ilerlemez
    uzuntu_sifirla_s: float = 180.0  # üzgün olay gelmezse merdiven sıfırlanır

    # --- Köşeye çekilme (oyun teklifi de işe yaramazsa) ---
    kose_s: float = 600.0  # köşede kalma süresi (10 dk)

    # --- Küsme (orta parmak): kedi köşesine çekilir ---
    kusme_s: float = 180.0  # en fazla bu kadar küs kalır, sonra kendiliğinden çıkar
    kusme_en_az_s: float = 15.0  # bu süre dolmadan hiçbir şeyle barışmaz
    # Küsken sadece bunlar barıştırır (uzun bakış barıştırmaz: küs kedi bakışı umursamaz).
    barisma_olaylari: frozenset[str] = frozenset({"smile", "hand_wave", "thumbs_up", "salute", "object_shown"})
    barisma_tepkisi: Tepki = Tepki("playful", 0.6, 5, KLIP_TSUNDERE)  # "hıh, peki tamam"
    kusme_bitis_tepkisi: Tepki = Tepki("curious", 0.3, 4, KLIP_MERAK_2)  # küslük kendiliğinden geçti

    # --- Saklambaç (face_covered -> face_uncovered: "ce-ee") ---
    saklambac_en_uzun_s: float = 15.0  # yüz bundan uzun kapalı kalırsa oyun sayılmaz
    saklambac_cosku_turu: int = 3  # bu turdan sonra kedi coşar
    # Oyun alışması (brain/oyun.py): turlar 30 sn arayla sayılır, 5. tura kadar coşku artar,
    # sonra her turda azalır, 10. turdan sonra kedi sıkılır. 30 sn ara verilince oyun yeniden başlar.
    saklambac_alisma: OyunAlismasi = OyunAlismasi(
        tur_araligi_s=30.0, tur_artis=0.1, azalma_turu=5, tur_azalis=0.18, en_fazla_tur=10
    )
    saklambac_kapandi: Tepki = Tepki("curious", 0.6, 4, KLIP_MERAK_2)  # "nereye gitti?"
    saklambac_ce: Tepki = Tepki("playful", 0.7, 4, KLIP_CE_EE)  # "ce-ee!"
    saklambac_cosku: Tepki = Tepki("happy", 0.9, 6, KLIP_CE_EE)  # birkaç tur sonra: aynı klip, daha coşkulu
    saklambac_uzun: Tepki = Tepki("curious", 0.4, 4, KLIP_MERAK)  # çok uzun saklandı / oyun dışı açılma

    # --- Oda ışığı ---
    karanlik_uyku_s: float = 60.0  # oda karanlıkken uyku bu kadar sürede gelir (normalde uyku_s)
    karanlikta_uyanma: Tepki = Tepki("startled", 0.5, 5, KLIP_IRKILME)  # uyurken ışık açılırsa

    # --- Sinirli kullanıcı ---
    geri_cekilme_sessizlik_s: float = 60.0  # bu süre kendi kendine eylem yok
    # --- "Dur" ve "şşş" işaretleri: bu süre kendi kendine eylem ve ilgi isteme yok ---
    dur_sessizlik_s: float = 30.0
    sus_sessizlik_s: float = 120.0

    # --- Yokluk süresine göre karşılama ---
    kisa_yokluk_s: float = 120.0
    uzun_yokluk_s: float = 900.0

    # --- Kendiliğinden davranışlar ---
    ilgi_isteme_aralik_s: tuple[float, float] = (1200.0, 1800.0)  # 20-30 dk
    kendi_eylem_aralik_s: tuple[float, float] = (60.0, 180.0)
    tekrar_karar_s: float = 3.0  # aynı olay için ikinci çağrıda aynı karar döner

    # --- Şekerleme: kullanıcı masadayken kedi arada kendiliğinden uyur ---
    sekerleme_acik: bool = True
    # Kullanıcı masadayken bu kadar uyanık kalınca (rastgele) şekerleme başlar.
    sekerleme_aralik_s: tuple[float, float] = (1800.0, 3600.0)  # 30-60 dk
    # Uyku süresi = uyanık süre × oran. 0.5 → toplam vaktin üçte biri uykuda geçer.
    sekerleme_orani: float = 0.5
    sekerleme_en_az_s: float = 600.0  # en az 10 dk uyur; bu sürede hiçbir şey uyandırmaz
    sekerleme_en_cok_s: float = 2400.0  # en çok 40 dk
    sekerleme_en_fazla_adim_s: float = 60.0  # uyanık süre sayılırken tek çağrıda en fazla bu kadar eklenir
    sekerleme_tepkisi: Tepki = Tepki("sleepy", 0.4, 600, KLIP_DERIN_UYKU)  # süre her seferinde hesaplanır
    sekerleme_uyanma_tepkisi: Tepki = Tepki("sleepy", 0.4, 5, KLIP_YAVAS_UYANMA)

    # --- Uyku karakteri (brain/uyku_karakteri.py): kullanıcının ilgisiyle şekillenir ---
    # Yukarıdaki sekerleme_* değerleri "dengeli" kedi (uykuculuk 0.5) içindir. Uçlar bunlarla çarpılır:
    # (uyanık kalma aralığı, uyku oranı, en az süre, en çok süre)
    hareketli_carpanlar: tuple[float, float, float, float] = (1.5, 0.5, 0.5, 0.5)  # toplamın ~%20'si uyku
    uykucu_carpanlar: tuple[float, float, float, float] = (0.67, 1.64, 1.5, 1.5)  # toplamın ~%45'i uyku
    baslangic_uykuculuk: float = 0.5  # her kedi dengeli başlar
    ilgi_hedef_saatlik: float = 6.0  # saatte bu kadar ilgi "normal": uykuculuk değişmez
    uykuculuk_adim: float = 0.03  # her şekerlemede en fazla bu kadar kayar (birkaç günde belirginleşir)

    # --- İstekler (brain/istekler.py): Hub'daki ihtiyaç çubukları düşünce ---
    istek_esigi: float = 0.3  # ihtiyaç bunun altına düşünce kedi ister (0 kötü ... 1 iyi)
    istek_tekrar_s: float = 300.0  # aynı istek 5 dk dolmadan tekrarlanmaz
    # Birden çok ihtiyaç aynı derecede düşükse bu sırayla öncelik verilir.
    istek_sirasi: tuple[str, ...] = ("tokluk", "su", "tuvalet", "eglence", "bakim", "enerji")
    istek_tepkileri: dict[str, Tepki] = field(default_factory=_varsayilan_istek_tepkileri)

    # --- Bağ (EXP) ve seviye (brain/bag.py) ---
    exp_tekrar_s: float = 60.0  # aynı iyi olay bu sürede en fazla bir kez EXP verir
    baslangic_exp: float = 30.0  # sıfırdan başlayan kedi "Tanıdık" seviyesinde başlar
    # (alt sınır EXP, seviye adı), küçükten büyüğe. Belgedeki tablo.
    seviyeler: tuple[tuple[float, str], ...] = (
        (0.0, "Çekingen"),
        (30.0, "Tanıdık"),
        (120.0, "Arkadaş"),
        (300.0, "Yakın dost"),
        (600.0, "Can dostu"),
    )

    # --- Tepkiler ---
    tepkiler: dict[str, Tepki] = field(default_factory=_varsayilan_tepkiler)
    esya_tepkileri: dict[str, Tepki] = field(default_factory=_varsayilan_esya_tepkileri)
    uzuntu: tuple[Tepki, Tepki, Tepki] = field(default_factory=_varsayilan_uzuntu)
    karsilama: dict[str, Tepki] = field(default_factory=_varsayilan_karsilama)
    kose_cikis_tepkisi: Tepki = Tepki("curious", 0.3, 4, KLIP_MERAK)  # köşeden çıkarken
    sikilma_tepkisi: Tepki = Tepki("idle", 0.4, 6, KLIP_SIKILMA)
    uyku_tepkisi: Tepki = Tepki("sleepy", 0.5, 60, KLIP_UYKU)
    # Dinlenirken küçük eylemler: ruh haline göre havuz seçilir.
    eylem_keyifli: tuple[Tepki, ...] = (Tepki("happy", 0.3, 3, KLIP_MUTLU),)
    eylem_normal: tuple[Tepki, ...] = (
        Tepki("curious", 0.3, 3, KLIP_MERAK),
        Tepki("curious", 0.3, 3, KLIP_MERAK_2),
    )
    eylem_uzgun: tuple[Tepki, ...] = (Tepki("sad", 0.25, 3, KLIP_UZGUN),)
    ilgi_isteme_tepkileri: tuple[Tepki, ...] = (
        Tepki("curious", 0.5, 5, KLIP_MERAK_2),
        Tepki("playful", 0.5, 5, KLIP_OYUN),
    )

    # Simülatörde denemek için süreleri kısaltılmış ayarlar.
    @classmethod
    def hizli(cls) -> "Ayarlar":
        return replace(
            cls(),
            sikilma_s=5.0,
            uyku_s=40.0,
            ilgi_isteme_aralik_s=(60.0, 90.0),
            kendi_eylem_aralik_s=(10.0, 20.0),
            ruh_hali_yari_omur_s=30.0,
            kisa_yokluk_s=10.0,
            uzun_yokluk_s=40.0,
            uzuntu_asama_min_aralik_s=5.0,
            uzuntu_sifirla_s=40.0,
            kose_s=60.0,
            geri_cekilme_sessizlik_s=15.0,
            kusme_s=40.0,
            kusme_en_az_s=5.0,
            karanlik_uyku_s=15.0,
            dur_sessizlik_s=10.0,
            sus_sessizlik_s=30.0,
            sekerleme_aralik_s=(120.0, 240.0),
            sekerleme_en_az_s=30.0,
            sekerleme_en_cok_s=120.0,
        )


VARSAYILAN = Ayarlar()