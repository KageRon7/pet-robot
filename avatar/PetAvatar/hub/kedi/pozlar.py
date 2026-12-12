"""Kutu kedinin pozları ve bedeninin canlılığı.

Kaynak: Kutu'nun Evi · Yumuşak salon prototipi (canvas/JS). Bu dosya
prototipteki POSES tablosunu, poz karışımını, yürüyüş döngüsünü, zıplamayı,
nefesi, göz kırpmayı, kulak seğirmesini, ağzı ve kuyruk fiziğini taşır.

Çizim yok: çizim ``cizim.py``'de. Karar (gezin, otur, uyu...) yok: kararı
davranış katmanı verir ve her karede bir ``Ifade`` ile kediye bildirir.

Akış (her kare):
    ifade = davranis.karar(...)          # Azat'ın davranis.py'si ya da önizleme
    kedi.ifade_uygula(ifade, dt)         # hedeflere yumuşak geçiş
    kedi.guncelle(dt)                    # beden, poz, kuyruk fiziği
    cizim.kedi_ciz(painter, kedi)        # QPainter ile çizim

Koordinatlar: ``kedi.x, kedi.y`` sahnede patilerin bastığı nokta (piksel).
Pozlardaki sayılar kedinin kendi biriminde; ``olcek`` ile büyütülür.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field

TAU = math.pi * 2

# ---------------------------------------------------------------- yardımcılar


def clamp(v: float, a: float, b: float) -> float:
    return a if v < a else b if v > b else v


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def damp(a: float, b: float, r: float, dt: float) -> float:
    """Kare hızından bağımsız yumuşak yaklaşma (prototipteki damp)."""
    return a + (b - a) * (1 - math.exp(-r * dt))


def rnd(a: float, b: float) -> float:
    return a + random.random() * (b - a)


def smooth(t: float) -> float:
    return t * t * (3 - 2 * t)


def sgn(v: float) -> int:
    return -1 if v < 0 else 1


# ---------------------------------------------------------------- pozlar
# S=omuz, H=kalça, hd=baş (omuza göre), ff/hf=ön/arka pati (köke göre),
# tb=kuyruk kök açısı, tc=kuyruk kıvrımı, ht=baş eğimi

POZLAR: dict[str, dict] = {
    "stand":  {"S": (34, -54),  "H": (-34, -54), "hd": (26, -22), "ff": (4, 0),   "hf": (2, 0),    "tb": 4.15, "tc": 1.0,  "ht": 0},
    "sit":    {"S": (22, -58),  "H": (-22, -21), "hd": (12, -28), "ff": (8, 0),   "hf": (22, 0),   "tb": 2.95, "tc": -2.7, "ht": 0},
    "lie":    {"S": (34, -27),  "H": (-32, -23), "hd": (20, -26), "ff": (30, 0),  "hf": (24, 0),   "tb": 3.0,  "tc": -1.0, "ht": 0},
    "sleep":  {"S": (30, -24),  "H": (-30, -22), "hd": (26, -5),  "ff": (34, 0),  "hf": (24, 0),   "tb": 2.7,  "tc": -3.0, "ht": 0.22},
    "bow":    {"S": (38, -26),  "H": (-32, -60), "hd": (28, -6),  "ff": (36, 0),  "hf": (0, 0),    "tb": 4.55, "tc": 0.6,  "ht": -0.12},
    "crouch": {"S": (32, -34),  "H": (-34, -40), "hd": (30, -10), "ff": (10, 0),  "hf": (8, 0),    "tb": 2.85, "tc": 0.5,  "ht": -0.05},
    "leap":   {"S": (38, -58),  "H": (-36, -52), "hd": (28, -18), "ff": (34, -14), "hf": (-26, -10), "tb": 3.45, "tc": 0.3, "ht": 0},
    "eat":    {"S": (32, -42),  "H": (-30, -34), "hd": (32, 16),  "ff": (10, 0),  "hf": (16, 0),   "tb": 2.9,  "tc": -1.6, "ht": 0.36},
    "drink":  {"S": (32, -40),  "H": (-30, -32), "hd": (34, 14),  "ff": (12, 0),  "hf": (16, 0),   "tb": 2.9,  "tc": -1.8, "ht": 0.45},
    "knead":  {"S": (34, -42),  "H": (-32, -52), "hd": (28, -12), "ff": (8, 0),   "hf": (4, 0),    "tb": 4.3,  "tc": 1.0,  "ht": 0.1},
    "arch":   {"S": (34, -60),  "H": (-34, -61), "hd": (32, 12),  "ff": (4, 0),   "hf": (2, 0),    "tb": 4.62, "tc": 0.35, "ht": 0.12},
    "squat":  {"S": (26, -62),  "H": (-24, -27), "hd": (16, -24), "ff": (10, 0),  "hf": (18, 0),   "tb": 4.5,  "tc": 0.15, "ht": 0},
    "rear":   {"S": (12, -104), "H": (-16, -32), "hd": (-16, -8), "ff": (0, 0),   "hf": (8, 0),    "tb": 2.7,  "tc": -1.1, "ht": -0.12},
    "held":   {"S": (30, -58),  "H": (-30, -50), "hd": (24, -18), "ff": (2, 0),   "hf": (0, 0),    "tb": 1.75, "tc": 0.2,  "ht": 0.06},
}

POZ_ADLARI_TR = {
    "stand": "Ayakta", "sit": "Oturma", "lie": "Uzanma", "sleep": "Uyku",
    "bow": "Gerinme", "crouch": "Pusu", "leap": "Sıçrama", "eat": "Yeme",
    "drink": "İçme", "knead": "Yoğurma", "arch": "Kambur (sürtünme)",
    "squat": "Çömelme", "rear": "Şaha kalkma (tırmalama)", "held": "Kucakta",
}

_NOKTALAR = ("S", "H", "hd", "ff", "hf")


def poz_kopyala(ad: str) -> dict:
    p = POZLAR[ad]
    d = {k: list(p[k]) for k in _NOKTALAR}
    d.update(tb=p["tb"], tc=p["tc"], ht=p["ht"])
    return d


# ---------------------------------------------------------------- kuyruk / bacak sabitleri

KUYRUK_PARCA = 14          # NT
KUYRUK_BOY = 6.6           # TL, parça uzunluğu
KUYRUK_NORM = sum(0.35 + i / (KUYRUK_PARCA - 1) for i in range(KUYRUK_PARCA))

# front: ön bacak mı, near: izleyiciye yakın taraf mı, ph: yürüyüş/tırıs faz kayması
BACAKLAR = (
    {"front": True,  "near": False, "ph": (0.75, 0.0), "k": 1},
    {"front": False, "near": False, "ph": (0.5, 0.5),  "k": 2},
    {"front": False, "near": True,  "ph": (0.0, 0.0),  "k": 3},
    {"front": True,  "near": True,  "ph": (0.25, 0.5), "k": 4},
)


def rot(v, a):
    c, s = math.cos(a), math.sin(a)
    return (v[0] * c - v[1] * s, v[0] * s + v[1] * c)


def add(a, b):
    return (a[0] + b[0], a[1] + b[1])


def ik(root, tgt, a, b, mode):
    """İki kemikli bacak IK'sı. Dizin/dirseğin yerini ve pati ucunu döndürür."""
    dx, dy = tgt[0] - root[0], tgt[1] - root[1]
    d = math.hypot(dx, dy)
    md = a + b - 0.5
    if d > md:
        k = md / d
        dx *= k
        dy *= k
        d = md
    if d < 1:
        d = 1
    th = math.atan2(dy, dx)
    al = math.acos(clamp((a * a + d * d - b * b) / (2 * a * d), -1, 1))
    j1 = (root[0] + a * math.cos(th + al), root[1] + a * math.sin(th + al))
    j2 = (root[0] + a * math.cos(th - al), root[1] + a * math.sin(th - al))
    if mode == "down":
        j = j1 if j1[1] > j2[1] else j2
    else:
        j = j1 if j1[0] < j2[0] else j2
        o = j2 if j is j1 else j1
        if j[1] > -1 and o[1] < j[1]:
            j = o
    return j, (root[0] + dx, root[1] + dy)


# ---------------------------------------------------------------- ifade (davranıştan gelen hedefler)


@dataclass
class Ifade:
    """Davranış katmanının bu kare için kediden istediği şey.

    Prototipte updateBehavior içindeki yerel değişkenlerin karşılığı.
    ``bak``: None (serbest), "viewer" (izleyiciye bak) ya da (x, y) sahne noktası.
    """
    poz: str = "stand"
    poz_hizi: float = 5.0
    bak: object = None
    kuyruk_genlik: float = 0.35   # amp
    kuyruk_frekans: float = 1.4   # fr
    kuyruk_uc: float = 0.0        # tip: uç seğirmesi
    kulak_geri: float = 0.0       # eb: + geri/odak, - gevşek
    goz: float = 1.0              # 0 kapalı, 1 açık, >1 iri
    gozbebegi: float = 0.45       # 0 dar, 1 kocaman
    mutlu: float = 0.0            # >0.5 gülen göz (^ ^)
    mirlama: float = 0.0          # purr titreşimi
    yalanma: float = 0.0          # groom: ön patiyi yüze götürür
    cigneme: float = 0.0          # chew: ağız açıklığı
    egilme: float = 0.0           # dip: baş aşağı/yukarı
    yalama: float = 0.0           # lap: dil ile su içme
    bas_itme: float = 0.0         # hp: başı ileri itme
    kuyruk_kivrim: float | None = None  # tc override
    hareket: bool = False         # hedefe yürüsün mü
    hedef: tuple | None = None    # yürüme hedefi
    hiz: float = 70.0             # pace (birim/sn)


# ---------------------------------------------------------------- kedi


@dataclass
class Kedi:
    x: float = 400.0
    y: float = 520.0
    olcek: float = 1.3            # SCALE
    kurk: str = "klasik"          # cizim.KURKLER anahtarı

    # hareket
    vx: float = 0.0
    vy: float = 0.0
    dir: int = 1                  # 1 sağa, -1 sola bakıyor
    face: float = 1.0             # dir'e yumuşak dönüş (çizimde ayna)
    durum: str = "idle"           # davranışın durum adı (bazı canlılık ayrıntıları buna bakar)
    alt: str = ""                 # alt durum (örn. groom için 'lick' / 'rub')
    durum_t: float = 0.0

    # poz
    poz_adi: str = "stand"
    poz_hizi: float = 5.0
    P: dict = field(default_factory=lambda: poz_kopyala("stand"))
    kuyruk_kivrim: float | None = None
    hareket: bool = False
    hedef: tuple | None = None
    hiz: float = 70.0

    # yürüyüş
    gait: float = 0.0
    walk_amt: float = 0.0
    trot: float = 0.0
    stride: float = 0.0

    # zıplama ve ezilme
    jump: float = 0.0
    jump_v: float = 0.0
    squash: float = 1.0
    squash_v: float = 0.0

    # yüz
    blink_t: float = 1.2
    blinking: float = -1.0
    blink_dur: float = 0.14
    blink_v: float = 0.0
    ear: list = field(default_factory=lambda: [0.0, 0.0])
    ear_t: float = 2.0
    ears_back: float = 0.0
    head_ang: float = 0.0
    turn: float = 0.4
    pupil: float = 0.45
    pup: list = field(default_factory=lambda: [1.0, 0.0])
    eye_open: float = 1.0
    happy: float = 0.0
    mouth: float = 0.0
    mouth_t: float = 0.0
    tongue: float = 0.0
    groom: float = 0.0
    purr: float = 0.0
    breath_p: float = 0.0
    breath_k: float = 1.0
    look: object = None
    behind_t: float = 0.0
    lip_lick: float = 0.0
    chew_open: float = 0.0
    lap: float = 0.0
    dip: float = 0.0
    dip_t: float = 0.0
    head_push: float = 0.0
    head_push_t: float = 0.0

    # kuyruk
    tail_r: list = field(default_factory=lambda: [0.0] * KUYRUK_PARCA)
    tail_v: list = field(default_factory=lambda: [0.0] * KUYRUK_PARCA)
    tph: float = 0.0
    tail_amp: float = 0.4
    tail_fr: float = 1.5
    tail_tip: float = 0.0
    tail_flick: float = 0.0
    ax_s: float = 0.0
    ay_s: float = 0.0
    pvx: float = 0.0
    pvy: float = 0.0
    prev_x: float = 0.0
    prev_y: float = 0.0

    # pati hareketleri (0 kapalı; tap/toss 0..1 tek seferlik)
    kneading: float = 0.0
    paw_tw: float = 0.0
    swipe: float = 0.0
    tap_n: float = 0.0
    tap_f: float = 0.0
    toss_p: float = 0.0
    scratching: float = 0.0
    digging: float = 0.0
    wig: float = 0.0              # pusuda popo sallama

    # tüy (oda/ihtiyaç tarafı belirler; 0 temiz)
    daginiklik: float = 0.0       # mess 0..1: keçe ve kabarık tutamlar
    kabarma: float = 0.0          # puff: taranırken kabarma
    parlaklik: float = 0.0        # shine: taranınca parlama
    sallanma: float = 0.0         # shake

    T: float = 0.0                # kedinin kendi saati
    sinir: tuple | None = None    # (x0, y0, x1, y1) zemin sınırı, None ise sınır yok
    yere_indi: object = None      # callable(kedi) | None: zıplama bitince çağrılır

    # ------------------------------------------------------------ yardımcılar

    def bas_konumu(self) -> tuple[float, float]:
        """Başın sahnedeki yeri (headWorld)."""
        P, s = self.P, self.olcek
        return (self.x + (P["S"][0] + P["hd"][0]) * s * self.dir,
                self.y - self.jump * s + (P["S"][1] + P["hd"][1]) * s)

    def kedide_mi(self, px: float, py: float) -> bool:
        """Fare kedinin üstünde mi (hitCat)."""
        s = self.olcek
        d = 1 if self.face >= 0 else -1
        lx = (px - self.x) / (s * d)
        ly = (py - (self.y - self.jump * s)) / s
        return -75 < lx < 95 and -108 < ly < 6

    def goz_kirp(self, yavas: bool = False) -> None:
        self.blinking = 0.0
        self.blink_dur = 0.6 if yavas else 0.14

    def kulak_dik(self) -> None:
        self.ear = [1.0, 1.0]

    def zipla(self, hiz: float = 240.0, vx: float = 0.0, vy: float = 0.0) -> None:
        self.jump_v = hiz
        self.jump = 0.5
        self.vx, self.vy = vx, vy

    def sicra(self, x: float, y: float) -> None:
        """Bir noktaya atıl (pounceTo)."""
        s, air = self.olcek, 0.56
        dx, dy = x - self.x, y - self.y
        self.jump_v, self.jump = 310.0, 0.6
        d = math.hypot(dx, dy) or 1
        sp = min(d / air, 520 * s)
        self.vx, self.vy = dx / d * sp, dy / d * sp
        self.dir = sgn(dx)

    # ------------------------------------------------------------ davranış → hedefler

    def ifade_uygula(self, f: Ifade, dt: float) -> None:
        """Davranışın istediği ifadeye yumuşakça geç (updateBehavior sonu)."""
        self.chew_open = f.cigneme
        self.dip_t = f.egilme
        self.lap = f.yalama
        self.head_push_t = f.bas_itme
        if f.poz not in POZLAR:
            raise KeyError(f"bilinmeyen poz: {f.poz}")
        self.poz_adi = f.poz
        self.poz_hizi = f.poz_hizi
        self.hareket = f.hareket
        if f.hedef is not None:
            self.hedef = f.hedef
        self.hiz = f.hiz
        self.kuyruk_kivrim = f.kuyruk_kivrim
        self.eye_open = damp(self.eye_open, f.goz, 7, dt)
        self.pupil = damp(self.pupil, f.gozbebegi, 5, dt)
        self.happy = damp(self.happy, f.mutlu, 7, dt)
        self.purr = damp(self.purr, f.mirlama, 4, dt)
        self.groom = damp(self.groom, f.yalanma, 5, dt)
        self.ears_back = damp(self.ears_back, f.kulak_geri, 8, dt)
        self.tail_amp = damp(self.tail_amp, f.kuyruk_genlik, 3, dt)
        self.tail_fr = damp(self.tail_fr, f.kuyruk_frekans, 3, dt)
        self.tail_tip = damp(self.tail_tip, f.kuyruk_uc, 4, dt)
        self.look = f.bak

    # ------------------------------------------------------------ beden (updateBody)

    def guncelle(self, dt: float) -> None:
        self.T += dt
        self.durum_t += dt
        s = self.olcek
        air = self.jump > 0 or self.jump_v > 0
        st = self.durum

        # hareket
        if st == "held":
            self.vx = (self.x - self.prev_x) / max(dt, 1e-3)
            self.vy = (self.y - self.prev_y) / max(dt, 1e-3)
        elif not air or (st == "drop" and self.jump <= 0):
            dvx = dvy = 0.0
            if self.hareket and self.hedef:
                dx, dy = self.hedef[0] - self.x, self.hedef[1] - self.y
                d = math.hypot(dx, dy)
                if d > 2:
                    sp = self.hiz * s * clamp(d / (70 * s), 0.25, 1)
                    dvx, dvy = dx / d * sp, dy / d * sp * 0.85
            acc = 3.2 if self.hareket else 5
            self.vx = damp(self.vx, dvx, acc, dt)
            self.vy = damp(self.vy, dvy, acc, dt)
            self.x += self.vx * dt
            self.y += self.vy * dt
            if abs(self.vx) > 12 * s:
                self.dir = sgn(self.vx)
        else:
            self.x += self.vx * dt
            self.y += self.vy * dt
        if st != "held" and self.sinir:
            x0, y0, x1, y1 = self.sinir
            self.x = clamp(self.x, x0, x1)
            self.y = clamp(self.y, y0, y1)

        # zıplama
        if st != "held" and (self.jump > 0 or self.jump_v > 0):
            self.jump_v -= 1100 * dt
            self.jump += self.jump_v * dt
            if self.jump <= 0:
                self.jump = 0.0
                self.jump_v = 0.0
                self.squash, self.squash_v = 0.76, 0.0
                if self.yere_indi:
                    self.yere_indi(self)

        # ivme (kuyruk için)
        ax = (self.vx - self.pvx) / max(dt, 1e-3)
        ay = (self.vy - self.pvy) / max(dt, 1e-3)
        self.ax_s = damp(self.ax_s, clamp(ax, -6000, 6000), 12, dt)
        self.ay_s = damp(self.ay_s, clamp(ay, -6000, 6000), 12, dt)
        self.pvx, self.pvy = self.vx, self.vy
        self.prev_x, self.prev_y = self.x, self.y

        # arkaya bakıyorsa dön
        if st in ("idle", "sit"):
            if self.look and self.look != "viewer":
                hx, _ = self.bas_konumu()
                lx = (self.look[0] - hx) * self.dir
                self.behind_t = self.behind_t + dt if lx < -50 * s else 0.0
                if self.behind_t > 1.3:
                    self.dir *= -1
                    self.behind_t = 0.0
            else:
                self.behind_t = 0.0
        self.face = damp(self.face, self.dir, 10, dt)

        # yürüyüş döngüsü
        sp = math.hypot(self.vx, self.vy) / s
        walking = sp > 6 and not air and self.poz_adi == "stand" and st != "held"
        self.walk_amt = damp(self.walk_amt, 1 if walking else 0, 6, dt)
        self.trot = damp(self.trot, 1 if sp > 130 else 0, 4, dt)
        duty = lerp(0.62, 0.46, self.trot)
        self.stride = damp(self.stride, clamp(sp * 0.42, 0, 46), 8, dt)
        self.gait += (sp * duty / max(self.stride, 8) if sp > 1 else 0) * dt

        # poz karışımı
        tg, P, r = POZLAR[self.poz_adi], self.P, self.poz_hizi
        for k in _NOKTALAR:
            P[k][0] = damp(P[k][0], tg[k][0], r, dt)
            P[k][1] = damp(P[k][1], tg[k][1], r, dt)
        P["tb"] = damp(P["tb"], tg["tb"], r * 0.7, dt)
        tc = self.kuyruk_kivrim if self.kuyruk_kivrim is not None else tg["tc"]
        P["tc"] = damp(P["tc"], tc, r * 0.7, dt)
        P["ht"] = damp(P["ht"], tg["ht"], r, dt)

        # ezilme yayı
        self.squash_v += ((1 - self.squash) * 320 - self.squash_v * 15) * dt
        self.squash += self.squash_v * dt

        # nefes
        sleeping = st in ("sleep", "bedsleep")
        self.breath_p += dt * TAU * (0.32 if sleeping else 1.1 if st == "held" else 0.5)
        self.breath_k = damp(self.breath_k, 1.8 if sleeping else 1, 2, dt)

        # göz kırpma
        self.blink_t -= dt
        if self.blink_t <= 0:
            self.goz_kirp(False)
            self.blink_t = 0.28 if random.random() < 0.18 else rnd(1.8, 5.5)
        if self.blinking >= 0:
            self.blinking += dt
            u = self.blinking / self.blink_dur
            self.blink_v = math.sin(u * math.pi) if u < 1 else 0.0
            if u >= 1:
                self.blinking = -1.0
        else:
            self.blink_v = 0.0

        # kulak seğirmesi
        self.ear_t -= dt
        if self.ear_t <= 0:
            self.ear[0 if random.random() < 0.5 else 1] = 1.0
            self.ear_t = rnd(1.4, 5)
        self.ear[0] = max(0.0, self.ear[0] - dt * 2.6)
        self.ear[1] = max(0.0, self.ear[1] - dt * 2.6)

        # ağız ve dil
        self.mouth_t = max(0.0, self.mouth_t - dt)
        if self.mouth_t > 0:
            m_hedef = 1.0 if st == "stretch" else 0.5
        else:
            m_hedef = self.chew_open
        self.mouth = damp(self.mouth, m_hedef, 24 if self.chew_open else 12, dt)
        self.lip_lick = max(0.0, self.lip_lick - dt)
        self.paw_tw = max(0.0, self.paw_tw - dt * 1.5)
        self.tail_flick = max(0.0, self.tail_flick - dt)
        T = self.T
        dil = ((self.groom > 0.5 and self.alt == "lick" and math.sin(T * 8) > 0.2)
               or self.lap or (self.lip_lick > 0 and math.sin(T * 9) > 0))
        self.tongue = damp(self.tongue, 1 if dil else 0, 32 if self.lap else 18, dt)
        self.dip = damp(self.dip, self.dip_t, 26 if self.lap else 9, dt)
        self.head_push = damp(self.head_push, self.head_push_t, 10, dt)
        self.sallanma = max(0.0, self.sallanma - dt * 1.15)
        for k in ("tap_n", "tap_f", "toss_p"):
            v = getattr(self, k)
            if v > 0:
                v += dt / 0.26
                setattr(self, k, 0.0 if v >= 1 else v)
        self.parlaklik = max(0.0, self.parlaklik - dt * 0.07)

        # baş ve göz bebeği
        ang_t, turn_t, px, py = 0.0, 0.4, 1.0, 0.2
        hx, hy = self.bas_konumu()
        if self.look == "viewer":
            ang_t, turn_t, px, py = 0.0, 0.0, 0.0, 0.4
        elif self.look:
            lx = (self.look[0] - hx) * self.dir / s
            ly = (self.look[1] - hy) / s
            if lx > -10:
                ang_t = clamp(math.atan2(ly, max(lx, 30)) * 0.55, -0.5, 0.5)
                turn_t = clamp(0.2 + lx / 260, 0, 0.8)
            else:
                ang_t = clamp(ly / 320, -0.3, 0.3)
                turn_t = -0.45
            px = clamp(lx / 110, -1, 1) * 2.4
            py = clamp(ly / 110, -1, 1) * 2
        elif self.walk_amt > 0.5:
            ang_t, turn_t, px, py = 0.06, 0.6, 1.6, 0.4
        if st in ("eat", "drink") and self.dip_t > -2:
            ang_t, turn_t, px, py = 0.0, 0.5, 1.4, 1.9
        if self.groom > 0.5:
            ang_t = 0.3 + math.sin(T * 8) * 0.07 if self.alt == "lick" else -0.15 + math.sin(T * 4) * 0.12
            turn_t = 0.2
        if st == "sleep":
            ang_t, turn_t = 0.0, 0.2
        self.head_ang = damp(self.head_ang, ang_t, 7, dt)
        self.turn = damp(self.turn, turn_t, 6, dt)
        self.pup[0] = damp(self.pup[0], px, 14, dt)
        self.pup[1] = damp(self.pup[1], py, 14, dt)

        self._kuyruk(dt)

    # ------------------------------------------------------------ kuyruk fiziği (updateTail)

    def _kuyruk(self, dt: float) -> None:
        P, s = self.P, self.olcek
        self.tph += self.tail_fr * dt
        dir_s = 1 if self.face >= 0 else -1
        fx = -self.ax_s * dir_s / s
        fy = -self.ay_s / s + (900 if self.durum == "held" else 0)
        a = P["tb"]
        r, v = self.tail_r, self.tail_v
        n = KUYRUK_PARCA
        for i in range(n):
            u = i / (n - 1)
            w = (0.35 + u) / KUYRUK_NORM
            tgt = 0.0 if i == 0 else P["tc"] * w
            tgt += math.sin(self.tph * TAU - i * 0.45) * self.tail_amp * 0.16 * (0.4 + u)
            tgt += math.sin(self.tph * TAU * 3.4 - i * 0.9) * self.tail_tip * 0.22 * u * u * u
            ai = a + r[i]
            torque = (math.cos(ai) * fy - math.sin(ai) * fx) * 0.012 * (0.3 + u)
            v[i] += ((tgt - r[i]) * 90 - v[i] * 11 + torque) * dt
            r[i] = clamp(r[i] + v[i] * dt, -1.2, 1.2)
            a = ai

    # ------------------------------------------------------------ bacak hedefleri (footFor)

    def pati_hedefi(self, L: dict, root: tuple) -> tuple[float, float]:
        P, T = self.P, self.T
        base = P["ff"] if L["front"] else P["hf"]
        fx, fy = root[0] + base[0], base[1]
        if self.walk_amt > 0.01:
            duty = lerp(0.62, 0.46, self.trot)
            off = lerp(L["ph"][0], L["ph"][1], self.trot)
            q = (self.gait + off) % 1
            S = self.stride
            lift = 0.0
            if q < duty:
                dx = lerp(S / 2, -S / 2, q / duty)
            else:
                t = (q - duty) / (1 - duty)
                dx = lerp(-S / 2, S / 2, smooth(t))
                lift = math.sin(math.pi * t) * lerp(7, 11, self.trot)
            fx += dx * self.walk_amt
            fy -= lift * self.walk_amt
        front, near = L["front"], L["near"]
        if front and self.kneading:
            fy -= max(0.0, math.sin(T * 7 + (0 if near else math.pi))) * 6
        if front and near and self.paw_tw > 0:
            fx += math.sin(self.paw_tw * math.pi * 4) * 4 * self.paw_tw
        if front and near and self.swipe > 0:
            u = math.sin(math.pi * self.swipe)
            fx += u * 38
            fy -= u * 26
        if front and near and self.tap_n > 0:
            u = math.sin(math.pi * self.tap_n)
            fx += u * 26
            fy -= u * 12
        if front and not near and self.tap_f > 0:
            u = math.sin(math.pi * self.tap_f)
            fx += u * 26
            fy -= u * 12
        if front and near and self.toss_p > 0:
            u = math.sin(math.pi * self.toss_p)
            fx += u * 30
            fy -= u * 56
        if front and self.scratching:
            ph = (self.durum_t - 0.55) * 3.4 + (0 if near else 0.5)
            f = ph % 1
            dy = lerp(-16, 16, f / 0.65) if f < 0.65 else lerp(16, -16, (f - 0.65) / 0.35)
            fx = root[0] + 48 + (6 if f >= 0.65 else 0)
            fy = root[1] - 22 + dy
        if front and self.digging:
            ph = T * 10 + (0 if near else math.pi)
            fx += math.sin(ph) * 11 - 4
            fy -= max(0.0, math.cos(ph)) * 8
        if self.durum == "held":
            vxl = self.vx * (1 if self.face >= 0 else -1) / self.olcek
            fx = root[0] + clamp(-vxl * 0.02, -16, 16) + math.sin(T * 2.6 + L["k"]) * 2.5
            fy = root[1] + 48
        return fx, fy
