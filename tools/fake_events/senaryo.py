"""Davranış ağacını elle yazılmış senaryolarla dener (kamera, router ve simülatör gerekmez).

Sanal bir saat kullanır: 5 dakikalık uyku bile saniyeler içinde görülür. Router'ın
BaglamTutucu'sunu kullandığı için beyne giden B1, gerçek router'dakiyle aynıdır.

Çalıştırma (repo kökünden):
    python -m tools.fake_events.senaryo                 # senaryo listesi
    python -m tools.fake_events.senaryo uzuntu          # tek senaryo
    python -m tools.fake_events.senaryo hepsi           # hepsi
    python -m tools.fake_events.senaryo yokluk --hizli  # kısaltılmış süreli ayarlarla
"""

import sys

from brain.ayarlar import VARSAYILAN, Ayarlar
from brain.davranis import DavranisBeyni
from contracts import EventType, RecentEvent
from router.beyin_istemcisi import SON_OLAY_PENCERESI_S, BaglamTutucu

BASLANGIC = 1_800_000_000.0  # sanal saatin başlangıcı (gerçek saatle ilgisi yok)

# Senaryo = (açıklama, toplam_süre_sn, [(saniye, olay), ...])
SENARYOLAR: dict[str, tuple[str, int, list[tuple[int, str]]]] = {
    "uzuntu": (
        "Kullanıcı üzgün kalıyor: merak -> oyun teklifi -> köşesine çekilme",
        120,
        [(5, "sad"), (30, "sad"), (60, "sad"), (90, "sad")],
    ),
    "kose": (
        "Köşedeki kedi: uzun bakışla yeniden meraklanır; bakılmazsa 10 dk sonra kendisi çıkar",
        1700,
        [(5, "sad"), (30, "sad"), (60, "sad"),            # köşeye çekilir
         (200, "looking_at_robot_long"),                  # bakış: yeniden meraklanır
         (400, "sad"), (430, "sad"), (460, "sad")],       # tekrar köşeye, bu sefer kimse bakmaz
    ),
    "yokluk": (
        "Küçük, orta ve büyük yokluktan sonra karşılama",
        7000,
        [(5, "user_arrived"), (20, "user_left"), (50, "user_arrived"),   # 30 sn yokluk: küçük
         (400, "user_left"), (700, "user_arrived"),                      # 5 dk: orta
         (800, "user_left"), (3000, "user_arrived")],                    # ~37 dk: büyük
    ),
    "merdiven": (
        "Gülümseme -> 10 sn sıkılma -> 5 dk sonra uyku -> esneyince uyanma",
        420,
        [(5, "smile"), (380, "yawn")],
    ),
    "alisma": (
        "Aynı olay üst üste: tepki azalıyor, bazen hiç gelmiyor",
        200,
        [(sn, "smile") for sn in range(5, 200, 15)],
    ),
    "sinirli": (
        "Sinirli kullanıcı: geri çekilme, sonra bir süre sessizlik",
        120,
        [(5, "angry"), (30, "angry")],
    ),
    # --- Sözleşme 0.2 olayları ---
    "saklambac": (
        "Yüzünü kapatıp açma: merak -> ce-ee; 3. turdan sonra coşku; uzun saklanınca oyun sayılmaz",
        90,
        [(5, "face_covered"), (8, "face_uncovered"), (11, "face_covered"), (13, "face_uncovered"),
         (16, "face_covered"), (19, "face_uncovered"), (22, "face_covered"), (24, "face_uncovered"),
         (60, "face_covered"), (80, "face_uncovered")],
    ),
    "kusme": (
        "Orta parmak: küsüp köşeye çekilir; bakış ve erken el sallama işe yaramaz; sonra el sallayınca barışır",
        120,
        [(5, "middle_finger"), (10, "looking_at_robot_long"), (12, "hand_wave"), (40, "hand_wave")],
    ),
    "kusme_uzun": (
        "Orta parmak ve kimse barışmazsa: süre dolunca küslük kendiliğinden geçer",
        260,
        [(5, "middle_finger")],
    ),
    "karanlik": (
        "Oda kararınca uykulu, karanlıkta 1 dk'da uyur; ışık açılınca ırkılarak uyanır",
        120,
        [(5, "room_dark"), (100, "room_bright")],
    ),
    "misafir": (
        "İkinci kişi gelince meraklı, gidince rahatlar",
        60,
        [(5, "second_face_appeared"), (30, "second_face_gone")],
    ),
    "isaretler": (
        "El işaretleri: el sallama, başparmak, selam, evet/hayır, el yaklaştırma, baş eğme",
        120,
        [(5, "hand_wave"), (15, "thumbs_up"), (25, "salute"), (35, "answer_yes"), (45, "answer_no"),
         (55, "hand_near"), (65, "head_down_long")],
    ),
    "sus": (
        "\"Dur\" ve \"şşş\": kedi durur, bir süre kendi kendine hiçbir şey yapmaz",
        200,
        [(5, "smile"), (8, "stop"), (60, "shush")],
    ),
    "esyalar": (
        "Eşyalar: masaya gelme/gitme, gösterilen eşyaya göre tepki (top, makas, kitap, kâse)",
        100,
        [(5, "object_appeared:cup"), (15, "object_shown:sports ball"), (30, "object_shown:scissors"),
         (45, "object_shown:book"), (60, "object_shown:bowl"), (75, "object_gone:cup")],
    ),
    "ilgi": (
        "Kullanıcı masada ama ilgilenmiyor: 20-30 dk'da bir ilgi isteme",
        4000,
        [(5, "user_arrived")],
    ),
}


# Router'ın BaglamTutucu'su eşya adını (label) henüz B1'e koymuyor. Senaryoda eşyaya göre tepkiyi
# görebilmek için son olayları label'larıyla birlikte burada yeniden yazıyoruz; geri kalan B1 aynı kalır.
def _etiketleri_ekle(baglam, etiketli: list, simdi: float):
    olaylar = [
        RecentEvent(event=olay, ago_s=round(simdi - z, 1), label=label)
        for z, olay, label in etiketli
        if simdi - z <= SON_OLAY_PENCERESI_S
    ]
    return baglam.model_copy(update={"recent_events": olaylar})


# Tek bir senaryoyu sanal saatle çalıştırıp her kararı zamanıyla yazdırır.
def calistir(ad: str, ayarlar: Ayarlar, tohum: int = 1) -> int:
    aciklama, sure, olaylar = SENARYOLAR[ad]
    beyin = DavranisBeyni(ayarlar, tohum=tohum)
    tutucu = BaglamTutucu()
    program = {sn: [] for sn in range(sure + 1)}
    for sn, olay in olaylar:
        olay_adi, _, label = olay.partition(":")  # eşya olayları "object_shown:sports ball" diye yazılır
        program[sn].append((EventType(olay_adi), label or None))

    print(f"\n=== {ad}: {aciklama} ===")
    karar_sayisi = 0
    etiketli: list = []  # (zaman, olay, label): eşya adlarını beyne biz taşıyoruz
    for sn in range(sure + 1):
        simdi = BASLANGIC + sn
        for olay, label in program[sn]:
            tutucu.olay_ekle(olay, simdi)
            etiketli.append((simdi, olay, label))
            print(f"  {sn:5d} sn  OLAY    {olay.value}" + (f" ({label})" if label else ""))
        baglam = _etiketleri_ekle(tutucu.olustur(simdi), etiketli, simdi)
        karar = beyin.isle(baglam, tik=not program[sn])
        if karar is not None:
            karar_sayisi += 1
            klip = f" klip={karar.clip}" if karar.clip else ""
            print(f"  {sn:5d} sn  KARAR   {karar.emotion.value:8} {karar.intensity:<5}{klip}  ({karar.reason})")
        elif program[sn]:
            print(f"  {sn:5d} sn  KARAR   (tepki yok)")
    d = beyin.durum
    print(f"  -- son durum: basamak={d.basamak} ruh_hali={d.ruh_hali:.2f} alisma={ {k: round(v, 2) for k, v in d.alisma.items()} }")
    return karar_sayisi


def main(argumanlar: list[str]) -> None:
    ayarlar = Ayarlar.hizli() if "--hizli" in argumanlar else VARSAYILAN
    adlar = [a for a in argumanlar if not a.startswith("--")]
    if not adlar:
        print("Senaryolar:")
        for ad, (aciklama, _, _) in SENARYOLAR.items():
            print(f"  {ad:10} {aciklama}")
        print("\nÖrnek: python -m tools.fake_events.senaryo uzuntu")
        return
    if adlar == ["hepsi"]:
        adlar = list(SENARYOLAR)
    for ad in adlar:
        if ad not in SENARYOLAR:
            print(f"Bilinmeyen senaryo: {ad}")
            continue
        calistir(ad, ayarlar)


if __name__ == "__main__":
    main(sys.argv[1:])