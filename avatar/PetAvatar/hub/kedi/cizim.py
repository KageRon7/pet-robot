"""Kutu kedinin QPainter ile çizimi.

Kaynak: Kutu'nun Evi · Yumuşak salon prototipi (canvas/JS): drawCat,
drawHead, drawEye, drawEar, drawBody, drawTail, drawLeg ve tüy rengi paletleri.
Canvas çağrıları neredeyse birebir QPainter'a karşılık gelir:
ellipse → addEllipse, quadraticCurveTo → quadTo, bezierCurveTo → cubicTo.

Bu modül odadan bağımsızdır: oda (sahne.py), masaüstü avatarı ve önizleme
aynı ``kedi_ciz`` fonksiyonunu kullanır, ikinci bir kedi çizimi yazılmaz.

Kullanım:
    from hub.kedi.pozlar import Kedi
    from hub.kedi.cizim import kedi_ciz
    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        kedi_ciz(p, self.kedi)
"""

from __future__ import annotations

import math
from functools import lru_cache

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPainterPath, QPen

from .pozlar import BACAKLAR, KUYRUK_BOY, KUYRUK_PARCA, Kedi, add, clamp, ik, lerp, rot

TAU = math.pi * 2

# ---------------------------------------------------------------- tüy paletleri (COATS)

KURKLER: dict[str, dict[str, str]] = {
    "klasik": {"base": "#e5e5e9", "far": "#c9c9d1", "belly": "#f5f3ee", "paw": "#f7f5f1", "outline": "#74757d",
               "head": "#ffffff", "band": "#9a98ad", "line": "#262849", "ear": "#9a98ad", "earIn": "#f5b3c0",
               "iris": "#6f4649", "nose": "#f39aae", "swatch": "#e5e5e9"},
    "karamel": {"base": "#f0c79a", "far": "#d9a978", "belly": "#fbeedd", "paw": "#fdf6ec", "outline": "#8a6648",
                "head": "#fffaf2", "band": "#c99a6d", "line": "#3b2a22", "ear": "#c99a6d", "earIn": "#f5b3c0",
                "iris": "#5b7a3a", "nose": "#f39aae", "swatch": "#f0c79a"},
    "gece": {"base": "#4a4c5c", "far": "#383a48", "belly": "#5d6072", "paw": "#d9d8e2", "outline": "#1b1c26",
             "head": "#f2f1f7", "band": "#5d5b75", "line": "#1d1e38", "ear": "#5d5b75", "earIn": "#e9a4b4",
             "iris": "#3f6e8f", "nose": "#f39aae", "swatch": "#4a4c5c"},
}
KURK_ADLARI = {"klasik": "Klasik gri", "karamel": "Karamel", "gece": "Gece"}


def renk_karistir(a: str, b: str, t: float) -> str:
    """İki #rrggbb rengini karıştırır (mixHex)."""
    pa, pb = int(a[1:], 16), int(b[1:], 16)
    r = round(lerp(pa >> 16, pb >> 16, t))
    g = round(lerp(pa >> 8 & 255, pb >> 8 & 255, t))
    q = round(lerp(pa & 255, pb & 255, t))
    return f"#{r:02x}{g:02x}{q:02x}"


def kurk_paleti(kedi: Kedi) -> dict[str, str]:
    """Kedinin tüy rengi; tüy dağınıksa biraz soluklaşır."""
    base = KURKLER.get(kedi.kurk, KURKLER["klasik"])
    m = kedi.daginiklik
    if m <= 0.01:
        return base
    c = dict(base)
    c["base"] = renk_karistir(base["base"], "#b8b1a5", m * 0.32)
    c["belly"] = renk_karistir(base["belly"], "#cfc6b6", m * 0.4)
    c["far"] = renk_karistir(base["far"], "#a49c90", m * 0.3)
    return c


# ---------------------------------------------------------------- QPainter yardımcıları


@lru_cache(maxsize=256)
def _renk(h: str) -> QColor:
    return QColor(h)


def _kalem(col, w: float, cap=Qt.PenCapStyle.RoundCap, join=Qt.PenJoinStyle.RoundJoin) -> QPen:
    pen = QPen(_renk(col) if isinstance(col, str) else col, w)
    pen.setCapStyle(cap)
    pen.setJoinStyle(join)
    return pen


def _elips(x, y, rx, ry) -> QPainterPath:
    path = QPainterPath()
    path.addEllipse(QPointF(x, y), max(rx, 0.01), max(ry, 0.01))
    return path


def _yay(path: QPainterPath, cx, cy, rx, ry, a0, a1) -> None:
    """Canvas ellipse/arc yayı (saat yönünde a0 → a1, radyan)."""
    r = QRectF(cx - rx, cy - ry, 2 * rx, 2 * ry)
    path.arcMoveTo(r, -math.degrees(a0))
    path.arcTo(r, -math.degrees(a0), -math.degrees(a1 - a0))


def _cokgen(pts) -> QPainterPath:
    path = QPainterPath(QPointF(*pts[0]))
    for q in pts[1:]:
        path.lineTo(QPointF(*q))
    path.closeSubpath()
    return path


def _cizgi(p: QPainter, a, b, pen: QPen) -> None:
    p.setPen(pen)
    p.drawLine(QPointF(*a), QPointF(*b))


# ---------------------------------------------------------------- parçalar


def _bacak_yolu(p, root, leg, w1, w2, col, paw_col, paw_out):
    j, end = leg
    _cizgi(p, root, j, _kalem(col, w1))
    _cizgi(p, j, end, _kalem(col, w2))
    p.fillPath(_elips(end[0] + 2.5, end[1] - 3, 7.6 + paw_out, 5.4 + paw_out), _renk(paw_col))


def _bacak(p, c, root, leg, col, w1, w2, near):
    _bacak_yolu(p, root, leg, w1 + 4.5, w2 + 4.5, c["outline"], c["outline"], 2.2)
    _bacak_yolu(p, root, leg, w1, w2, col, c["paw"] if near else col, 0)
    if near:  # parmak çizgileri
        x, y = leg[1][0] + 2.5, leg[1][1] - 3
        path = QPainterPath(QPointF(x + 1, y + 1.8))
        path.lineTo(x + 1.6, y + 5)
        path.moveTo(x + 5, y + 1.2)
        path.lineTo(x + 5.6, y + 4.6)
        p.strokePath(path, _kalem(c["outline"], 1.1))


def _kulak(p, c, x, y, r, tw, h, sz, mir):
    p.save()
    p.translate(x, y)
    p.rotate(math.degrees(r + tw))
    p.scale(sz * mir, sz * h)
    dis = _cokgen([(-10, 3), (-1, -19), (9.5, 3)])
    p.fillPath(dis, _renk(c["ear"]))
    p.strokePath(dis, _kalem(c["line"], 1.6))
    p.fillPath(_cokgen([(-6.2, 3), (-1, -9.5), (5.6, 3)]), _renk(c["earIn"]))
    pen = _kalem(c["line"], 0.8, Qt.PenCapStyle.FlatCap)
    pen.setDashPattern([1.5 / 0.8, 1.5 / 0.8])
    _cizgi(p, (-6.6, -5.5), (5.4, -5.5), pen)
    p.restore()


def _goz(p, c, k: Kedi, x, y, r, acik):
    if k.happy > 0.5:  # gülen göz ^
        path = QPainterPath(QPointF(x - r, y + 1.5))
        path.quadTo(x, y - 5.5, x + r, y + 1.5)
        p.strokePath(path, _kalem(c["line"], 2.2))
        return
    if acik < 0.14:  # kapalı göz
        path = QPainterPath(QPointF(x - r, y))
        path.quadTo(x, y + 3.6, x + r, y)
        p.strokePath(path, _kalem(c["line"], 2))
        return
    ry = r * min(acik, 1.12)
    beyaz = _elips(x, y, r, ry)
    p.save()
    p.fillPath(beyaz, _renk("#ffffff"))
    p.setClipPath(beyaz, Qt.ClipOperation.IntersectClip)
    ix, iy, ir = x + k.pup[0] * 0.85, y + k.pup[1] * 0.75, r * 0.72
    iris = _elips(ix, iy, ir, ir)
    p.fillPath(iris, _renk(c["iris"]))
    p.strokePath(iris, _kalem(c["line"], 1))
    pr = lerp(1.6, 3.2, k.pupil)
    p.fillPath(_elips(ix + 0.3, iy + 0.4, pr, pr), _renk("#1c1a35"))
    p.fillPath(_elips(ix - ir * 0.38, iy - ir * 0.4, ir * 0.32, ir * 0.32), _renk("#ffffff"))
    p.fillPath(_elips(ix + ir * 0.4, iy + ir * 0.32, ir * 0.13, ir * 0.13), _renk("#ffffff"))
    p.restore()
    p.strokePath(beyaz, _kalem(c["line"], 1.6))


def _tutam(p, px, py, nx, ny, ln, rt, seed, c):
    a = math.atan2(ny, nx) + rt
    tx, ty, nX, nY = -math.sin(a), math.cos(a), math.cos(a), math.sin(a)
    pts = []
    for kk in range(3):
        off = (kk - 1) * 3.6
        l = ln * (0.75 + 0.5 * ((seed * (kk + 3) * 7.13) % 1))
        pts.append((px + tx * (off - 1.8), py + ty * (off - 1.8)))
        pts.append((px + tx * off + nX * l, py + ty * off + nY * l))
    pts.append((px + tx * 5.4, py + ty * 5.4))
    p.fillPath(_cokgen([(px - nX * 3, py - nY * 3)] + pts), _renk(c["base"]))
    path = QPainterPath(QPointF(*pts[0]))
    for q in pts:
        path.lineTo(QPointF(*q))
    p.strokePath(path, _kalem(c["outline"], 1.5))


def _bas(p, c, k: Kedi, hx, hy, ang):
    T = k.T
    p.save()
    p.translate(hx, hy)
    p.rotate(math.degrees(ang))
    p.scale(1.42, 1.42)
    tn, eb = k.turn, k.ears_back
    fx = tn * 5

    def tw(i):
        e = k.ear[i]
        return math.sin((1 - e) * math.pi * 4) * e * 0.35

    HW, HH = 31, 23
    _kulak(p, c, -19 + fx * 0.3, -HH + 3, -0.16 - eb * 0.6, tw(0), 1 - eb * 0.3, 1, 1)
    _kulak(p, c, 19 + fx * 0.3, -HH + 3, 0.16 + eb * 0.6, tw(1), 1 - eb * 0.3, 1, -1)

    # çift çerçeveli kutu kafa
    def rr(x, y, w, h, r):
        path = QPainterPath()
        path.addRoundedRect(QRectF(x, y, w, h), r, r)
        return path

    p.fillPath(rr(-HW - 1.2, -HH - 1.2, 2 * HW + 2.4, 2 * HH + 2.4, 9.5), _renk(c["line"]))
    p.fillPath(rr(-HW, -HH, 2 * HW, 2 * HH, 8.5), _renk(c["band"]))
    ic = rr(-HW + 3.8, -HH + 3.8, 2 * HW - 7.6, 2 * HH - 7.6, 5.5)
    p.fillPath(ic, _renk(c["head"]))
    p.strokePath(ic, _kalem(c["line"], 1.1))
    # alın üçgeni
    band = _renk(c["band"])
    p.fillPath(_cokgen([(fx * 0.5 - 8.5, -HH + 3.8), (fx * 0.5 + 8.5, -HH + 3.8), (fx * 0.5, -HH + 12.5)]), band)
    # yan bıyık çentikleri
    for sd in (-1, 1):
        ex = sd * (HW - 3.8)
        for kk in (-3.5, 1.8):
            wig = math.sin(T * 1.7 + kk) * 0.4
            p.fillPath(_cokgen([(ex, kk - 1.8), (ex - sd * (7.5 + wig), kk + 0.2), (ex, kk + 1.6)]), band)
    # dağınık tüy: tepede kıvrık tutam, yanlarda çentik
    m = k.daginiklik
    if m > 0.05:
        pen = _kalem(c["line"], 1.6)
        path = QPainterPath(QPointF(fx * 0.5 + 1, -HH - 1))
        path.cubicTo(fx * 0.5 + 2, -HH - 11 * m, fx * 0.5 + 12 * m + 4, -HH - 11 * m, fx * 0.5 + 6, -HH - 2)
        p.strokePath(path, pen)
        for sd in (-1, 1):
            for yy, l in ((9, 5), (14, 4)):
                tri = _cokgen([(sd * HW, yy - 2.2), (sd * (HW + l * m + 1), yy + (0.4 if sd > 0 else -0.4)), (sd * HW, yy + 2.2)])
                p.fillPath(tri, band)
                p.strokePath(tri, pen)
    # gözler + kaşlar
    acik = clamp(k.eye_open * (1 - k.blink_v), 0, 1.15)
    e1, e2, ey = -11 + fx, 11 + fx, 1.5
    r1 = 6.4 * (1 - 0.15 * max(0, tn))
    r2 = 6.4 * (1 - 0.15 * max(0, -tn))
    _goz(p, c, k, e1, ey, r1, acik)
    _goz(p, c, k, e2, ey, r2, acik)
    lift = (1.6 if k.eye_open > 1.02 else 0) + (0.5 if k.durum == "sleep" else 0)
    kas = _kalem(c["line"], 2.3)
    for ex, sd in ((e1, -1), (e2, 1)):
        inner = eb * 2.4  # odaklanınca iç uçlar iner
        path = QPainterPath(QPointF(ex + sd * 5.8, -6.8 - lift))
        path.quadTo(ex, -10.6 - lift, ex - sd * 5.8, -6.8 - lift + inner)
        p.strokePath(path, kas)
    # burun + ağız (人)
    nx, ny = fx * 1.1, 8.5
    burun = _cokgen([(nx - 2.4, ny - 1.4), (nx + 2.4, ny - 1.4), (nx, ny + 1.4)])
    p.fillPath(burun, _renk(c["nose"]))
    p.strokePath(burun, _kalem(c["line"], 0.8))
    if k.mouth > 0.05:
        mm = k.mouth
        p.fillPath(_elips(nx, ny + 4.5 + mm * 2, 2.2 + mm * 2, mm * 4.2), _renk("#2a1d2e"))
        p.fillPath(_elips(nx, ny + 5.5 + mm * 3.4, 1.6 + mm * 1.2, mm * 1.8), _renk("#f39aae"))
    else:
        path = QPainterPath(QPointF(nx, ny + 1.4))
        path.lineTo(nx, ny + 3.2)
        path.lineTo(nx - 2.8, ny + 5.4)
        path.moveTo(nx, ny + 3.2)
        path.lineTo(nx + 2.8, ny + 5.4)
        p.strokePath(path, _kalem(c["line"], 1.25))
    if k.tongue > 0.05:
        lp = 1.6 if k.lap else 1
        p.fillPath(_elips(nx + 0.5, ny + 5.8 + (k.tongue * 1.6 if k.lap else 0), 1.9, 2.2 * k.tongue * lp), _renk("#f39aae"))
    p.restore()


_KECE = ((-0.16, -0.38), (0.2, 0.12), (-0.36, 0.22), (0.04, -0.62), (0.3, -0.4))


def _govde(p, c, k: Kedi, S, Hp, breath):
    T, m, pf = k.T, k.daginiklik, k.kabarma
    mx, my = (S[0] + Hp[0]) / 2, (S[1] + Hp[1]) / 2
    ang = math.atan2(S[1] - Hp[1], S[0] - Hp[0])
    L = math.hypot(S[0] - Hp[0], S[1] - Hp[1])
    p.save()
    p.translate(mx, my)
    p.rotate(math.degrees(ang))
    ry = 25 * (1 + 0.035 * breath * k.breath_k)
    sh = [(0, 0, L / 2 + 6, ry), (-L / 2 + 2, 3, 28, 28 * (1 + 0.02 * breath)),
          (L / 2 - 2, -1, 26, 26 * (1 + 0.03 * breath * k.breath_k))]
    sc = []
    if pf > 0.03:
        rx = L / 2 + 6
        a = -2.8
        while a <= -0.3 + 1e-9:
            sc.append((math.cos(a) * rx * 0.98, math.sin(a) * ry * 0.98, (3 + 1.6 * math.sin(a * 7)) * pf))
            a += 0.2
        a = 2.2
        while a <= 3.9 + 1e-9:
            sc.append((-L / 2 + 2 + math.cos(a) * 27, 3 + math.sin(a) * 27, (3 + math.sin(a * 5)) * pf))
            a += 0.25
    kontur = _kalem(c["outline"], 5)
    for e in sh:
        p.strokePath(_elips(*e), kontur)
    kontur2 = _kalem(c["outline"], 3.2)
    for q in sc:
        p.strokePath(_elips(q[0], q[1], q[2], q[2]), kontur2)
    base = _renk(c["base"])
    for e in sh:
        p.fillPath(_elips(*e), base)
    for q in sc:
        p.fillPath(_elips(q[0], q[1], q[2], q[2]), base)
    belly = _renk(c["belly"])
    p.fillPath(_elips(2, ry * 0.42, L / 2, ry * 0.46), belly)
    p.fillPath(_elips(L / 2, 6, 15, 13), belly)
    # keçeleşmiş tüy topakları
    for i in range(int(m * 5.4)):
        x, y = _KECE[i][0] * L, _KECE[i][1] * ry
        p.fillPath(_elips(x, y, 4.6, 3.8), _renk(c["far"]))
        path = QPainterPath()
        _yay(path, x - 1, y, 2.4, 2.4, 0, 4.4)
        path.moveTo(x + 2.5, y - 2)
        path.quadTo(x + 5, y, x + 3, y + 3)
        p.strokePath(path, _kalem(c["outline"], 1.1))
    # dağınık tutamlar (taranınca geriye yatar)
    amt = m + pf * 0.5
    if amt > 0.04:
        rx, comb_r = L / 2 + 6, -0.55 * pf
        lst = [(0, 0, rx, ry, -1.9), (0, 0, rx, ry, -1.45), (0, 0, rx, ry, -1.0), (0, 0, rx, ry, 1.25),
               (0, 0, rx, ry, 1.8), (-L / 2 + 2, 3, 28, 28, 3.4), (-L / 2 + 2, 3, 28, 28, 2.75),
               (L / 2 - 2, -1, 26, 26, -0.4), (L / 2 - 2, -1, 26, 26, 0.35)]
        for i, t in enumerate(lst):
            a = t[4] + math.sin(T * 1.3 + i) * 0.04
            px, py = t[0] + math.cos(a) * t[2], t[1] + math.sin(a) * t[3]
            nx, ny = math.cos(a) / t[2], math.sin(a) / t[3]
            jit = (((i * 12.9898) % 1) - 0.5) * 1.1 * m
            _tutam(p, px, py, nx, ny, (2 + 7 * m + 3 * pf) * min(1, amt * 1.6), jit + comb_r, i * 0.618 + 0.3, c)
    # parlaklık
    gl = 0.16 * (1 - m) + 0.5 * k.parlaklik * (1 - m)
    if gl > 0.02:
        p.save()
        p.setOpacity(gl)
        path = QPainterPath()
        _yay(path, -2, -2, (L / 2 + 6) * 0.74, ry * 0.66, -2.55, -1.25)
        p.strokePath(path, _kalem("#ffffff", 3.2))
        path = QPainterPath()
        _yay(path, -L / 2 + 2, 3, 19, 19, -2.4, -1.6)
        p.strokePath(path, _kalem("#ffffff", 2.2))
        p.restore()
    p.restore()
    return ang


def _kuyruk(p, c, k: Kedi, root):
    pts = [root]
    a, q = k.P["tb"], root
    yerde = k.durum != "held" and k.jump < 1
    for i in range(KUYRUK_PARCA):
        a += k.tail_r[i]
        q = (q[0] + math.cos(a) * KUYRUK_BOY, q[1] + math.sin(a) * KUYRUK_BOY)
        if yerde and q[1] > -3.5:
            q = (q[0], -3.5)
        pts.append(q)
    m = k.daginiklik
    if m > 0.15:
        for i in (4, 8, 11):
            p0, p1 = pts[i], pts[i + 1]
            aa = math.atan2(p1[1] - p0[1], p1[0] - p0[0])
            for sd in (-1, 1):
                _tutam(p, p0[0] - math.sin(aa) * sd * 5, p0[1] + math.cos(aa) * sd * 5,
                       -math.sin(aa) * sd, math.cos(aa) * sd, 5 * m, sd * 0.5, i * 0.37, c)
    for gecis in (0, 1):
        col = c["base"] if gecis else c["outline"]
        for i in range(KUYRUK_PARCA):
            u = i / (KUYRUK_PARCA - 1)
            w = lerp(10, 8, u) + m * 2 + k.kabarma * 3 + (0 if gecis else 4.5)
            _cizgi(p, pts[i], pts[i + 1], _kalem(col, w))


# ---------------------------------------------------------------- ana çizim


def kedi_ciz(p: QPainter, k: Kedi, golge: bool = True) -> None:
    """Kediyi sahne koordinatlarında (k.x, k.y patilerin bastığı yer) çizer."""
    s, P, T = k.olcek, k.P, k.T
    c = kurk_paleti(k)
    S, Hp = list(P["S"]), list(P["H"])
    # canlılık katmanları
    breath = math.sin(k.breath_p)
    bob = k.walk_amt * lerp(1.4, 2.8, k.trot)
    S[1] += math.sin(k.gait * TAU * 2) * bob + breath * 0.5 * k.breath_k
    Hp[1] += math.sin(k.gait * TAU * 2 + 1.2) * bob
    S[0] += math.sin(T * 0.7) * 0.6 * (1 - k.walk_amt)
    if k.wig > 0:
        Hp[0] += math.sin(T * 17) * 3.2
        Hp[1] += math.sin(T * 17 + 1) * 1.2
    body_ang = math.atan2(S[1] - Hp[1], S[0] - Hp[0])
    f_root = add(S, rot((0, 10), body_ang))
    h_root = add(Hp, rot((0, 8), body_ang))
    f_root_f, h_root_f = add(f_root, (5, -3)), add(h_root, (5, -3))
    hx = S[0] + P["hd"][0] + k.head_push
    hy = S[1] + P["hd"][1] - 13 + k.dip + math.sin(k.gait * TAU * 2 + 0.8) * 1.3 * k.walk_amt
    if k.durum == "sleep":
        hy += breath * 0.8
    head_a = P["ht"] + k.head_ang

    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setPen(Qt.PenStyle.NoPen)

    # gölge
    if golge:
        cx = k.x + ((S[0] + Hp[0]) / 2) * s * k.face
        shk = clamp(1 - k.jump / 120, 0.4, 1)
        alfa = 0.08 if k.durum == "held" else 0.2 * shk
        p.fillPath(_elips(cx, k.y + 2, (abs(S[0] - Hp[0]) / 2 + 34) * s * shk, 8 * s * shk),
                   QColor(70, 45, 40, int(alfa * 255)))

    jit = math.sin(T * 95) * 0.45 * k.purr if k.purr > 0.05 else 0
    p.translate(k.x + jit, k.y - k.jump * s)
    if k.sallanma > 0:
        p.translate(0, -50 * s)
        p.rotate(math.degrees(math.sin(T * 44) * 0.08 * k.sallanma))
        p.translate(0, 50 * s)
    sx = 1 + (1 - k.squash) * 0.55
    p.scale(s * k.face * sx, s * k.squash)

    # bacaklar
    bacaklar = []
    for L in BACAKLAR:
        if L["front"]:
            root = f_root if L["near"] else f_root_f
        else:
            root = h_root if L["near"] else h_root_f
        tgt = k.pati_hedefi(L, root)
        mode = "back"
        if L["front"] and L["near"] and k.groom > 0.01:
            if k.alt == "rub":
                lp = (hx + 2 + math.sin(T * 4) * 5, hy - 8 + math.cos(T * 4) * 4)
            else:
                lp = (hx + 6 + math.sin(T * 8) * 1.5, hy + 15)
            tgt = (lerp(tgt[0], lp[0], k.groom), lerp(tgt[1], lp[1], k.groom))
            if k.groom > 0.3:
                mode = "down"
        a, b = (24, 26) if L["front"] else (23, 27)
        bacaklar.append((L, root, ik(root, tgt, a, b, mode)))
    for L, root, leg in bacaklar:  # uzak bacaklar
        if not L["near"]:
            _bacak(p, c, root, leg, c["far"], 15 if L["front"] else 18, 12, False)

    _kuyruk(p, c, k, add(Hp, rot((-22, -6), body_ang)))
    _govde(p, c, k, S, Hp, breath)

    for L, root, leg in bacaklar:  # yakın arka bacak
        if L["near"] and not L["front"]:
            _bacak(p, c, root, leg, c["base"], 20, 13, True)
    pati_yukarda = k.groom > 0.3 or k.scratching
    if not pati_yukarda:
        for L, root, leg in bacaklar:
            if L["near"] and L["front"]:
                _bacak(p, c, root, leg, c["base"], 16, 13, True)

    # boyun
    n0 = add(S, rot((10, -8), body_ang))
    for col, w in ((c["outline"], 29), (c["base"], 25)):
        _cizgi(p, n0, (hx - 4, hy + 8), _kalem(col, w))

    _bas(p, c, k, hx, hy, head_a)
    if pati_yukarda:
        for L, root, leg in bacaklar:
            if L["near"] and L["front"]:
                _bacak(p, c, root, leg, c["base"], 16, 13, True)
    p.restore()


# ---------------------------------------------------------------- efektler: kalp, z, balon


class KediEfektleri:
    """Kalpler, uyku z'leri ve konuşma balonu (spawnHeart, spawnZ, say)."""

    def __init__(self) -> None:
        self.parcalar: list[dict] = []
        self.balon: dict | None = None

    def kalp(self, k: Kedi) -> None:
        import random
        hx, hy = k.bas_konumu()
        self.parcalar.append({"k": "h", "x": hx + random.uniform(-14, 14), "y": hy - 26 * k.olcek,
                              "vx": random.uniform(-12, 12), "vy": random.uniform(-55, -35),
                              "life": 0.0, "max": 1.4, "sz": random.uniform(12, 18)})

    def zzz(self, k: Kedi) -> None:
        hx, hy = k.bas_konumu()
        self.parcalar.append({"k": "z", "x": hx + 12 * k.dir * k.olcek, "y": hy - 18 * k.olcek,
                              "vx": 18 * k.dir, "vy": -22, "life": 0.0, "max": 2.4, "sz": 16})

    def soyle(self, k: Kedi, metin: str, sure: float = 1.3) -> None:
        self.balon = {"text": metin, "t": 0.0, "dur": sure}
        k.mouth_t = max(k.mouth_t, 0.45)

    def guncelle(self, dt: float) -> None:
        for q in list(self.parcalar):
            q["life"] += dt
            q["x"] += q["vx"] * dt + (math.sin(q["life"] * 3) * 0.4 if q["k"] == "z" else 0)
            q["y"] += q["vy"] * dt
            if q["life"] > q["max"]:
                self.parcalar.remove(q)
        if self.balon:
            self.balon["t"] += dt
            if self.balon["t"] > self.balon["dur"]:
                self.balon = None

    def ciz(self, p: QPainter, k: Kedi) -> None:
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        for q in self.parcalar:
            u = q["life"] / q["max"]
            f = QFont()
            if q["k"] == "h":
                p.setOpacity(max(0.0, 1 - u))
                f.setPixelSize(max(1, int(q["sz"] * (0.7 + u * 0.5))))
                p.setPen(_renk("#e8607a"))
                metin = "♥"
            else:
                p.setOpacity(max(0.0, math.sin(u * math.pi)))
                f.setPixelSize(max(1, int(q["sz"] + u * 14)))
                f.setBold(True)
                p.setPen(_renk("#8b86b0"))
                metin = "z"
            p.setFont(f)
            w = QFontMetricsF(f).horizontalAdvance(metin)
            p.drawText(QPointF(q["x"] - w / 2, q["y"]), metin)
        p.setOpacity(1)
        b = self.balon
        if b:
            hx, hy = k.bas_konumu()
            a = min(1, b["t"] * 6, (b["dur"] - b["t"]) * 5)
            x, y = hx + 18 * k.olcek * k.dir, hy - 46 * k.olcek - b["t"] * 4
            f = QFont()
            f.setPixelSize(18)
            f.setBold(True)
            fm = QFontMetricsF(f)
            w = fm.horizontalAdvance(b["text"]) + 28
            p.setOpacity(max(0.0, a))
            p.setPen(Qt.PenStyle.NoPen)
            golge = QPainterPath()
            golge.addRoundedRect(QRectF(x - w / 2, y - 18 + 4, w, 36), 18, 18)
            p.fillPath(golge, QColor(60, 40, 30, 30))
            yol = QPainterPath()
            yol.addRoundedRect(QRectF(x - w / 2, y - 18, w, 36), 18, 18)
            yol = yol.united(_cokgen([(x - 8 * k.dir, y + 16), (x - 16 * k.dir, y + 27), (x - 1 * k.dir, y + 16)]))
            p.fillPath(yol, _renk("#fffdf9"))
            p.setFont(f)
            p.setPen(_renk("#4a4045"))
            p.drawText(QRectF(x - w / 2, y - 18, w, 36), Qt.AlignmentFlag.AlignCenter, b["text"])
        p.restore()
