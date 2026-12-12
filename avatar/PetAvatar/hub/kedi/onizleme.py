"""Kutu kedi önizleme penceresi.

Odasız, tek başına çalışan küçük bir pencere: kedinin çizimini, pozlarını,
kuyruk fiziğini, göz kırpmasını ve ifadelerini denemek için.

Çalıştırma (repo kökünden, PowerShell):
    .\\.venv\\Scripts\\python.exe avatar\\PetAvatar\\hub\\kedi\\onizleme.py

Fare: kedinin üstüne tıkla → sevilir; tutup sürükle → kucağa alınır, bırak → iner;
boş zemine tıkla → oraya yürür. Sağdaki düğmeler durumları tek tek oynatır.

NOT: Buradaki ``DemoDavranis`` sadece önizleme içindir. Ekip planında asıl
davranış motoru (durum makinesi + 6 ihtiyaç) ``hub/kedi/davranis.py`` ve Azat'ındır;
o da kediye aynı ``Ifade`` nesnesiyle konuşur.
"""

from __future__ import annotations

import math
import os
import random
import sys

if __package__ in (None, ""):  # doğrudan dosya olarak çalıştırıldıysa
    sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
    __package__ = "hub.kedi"

from PySide6.QtCore import QElapsedTimer, QPointF, Qt, QTimer
from PySide6.QtGui import QColor, QLinearGradient, QPainter
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QGridLayout, QGroupBox, QHBoxLayout,
                               QLabel, QMainWindow, QPushButton, QSlider, QVBoxLayout, QWidget)

from .cizim import KURK_ADLARI, KediEfektleri, kedi_ciz
from .pozlar import POZ_ADLARI_TR, POZLAR, Ifade, Kedi, clamp, damp, rnd, sgn

SAHNE_W, SAHNE_H = 1100, 650
ZEMIN = (90, 380, 1010, 625)  # x0, y0, x1, y1

DURUM_TR = {
    "idle": "etrafı kolaçan ediyor", "wander": "geziniyor", "goto": "oraya yürüyor", "sit": "oturuyor",
    "groom": "yalanıyor", "stretch": "geriniyor", "lie": "uzanmış dinleniyor", "sleep": "uyuyor",
    "petted": "mırlıyor", "held": "kucakta", "drop": "iniyor", "chase": "imleci avlıyor",
    "eat": "mama yiyor", "drink": "su içiyor", "scratch": "tırmalıyor", "nest": "yatağını yoğuruyor",
    "poz": "poz gösteriyor",
}


class DemoDavranis:
    """Prototipteki durum makinesinin odasız, ihtiyaçsız küçük bir kopyası."""

    def __init__(self, kedi: Kedi, efekt: KediEfektleri) -> None:
        self.k, self.ef = kedi, efekt
        self.dur = 2.0
        self.idle_look = None
        self.look_t = 0.0
        self.heart_t = 0.0
        self.z_t = 0.0
        self.otomatik = True
        self.kovala = False
        self.sabit_poz = "stand"
        self.mouse = (-9999.0, -9999.0)
        self.mouse_t = -99.0
        self.mouse_sp = 0.0
        self.pet_poz = "stand"
        kedi.yere_indi = self._yere_indi

    # -------------------------------------------------------- durumlar

    def kur(self, s: str, dur: float | None = None) -> None:
        k = self.k
        k.durum, k.durum_t, k.alt = s, 0.0, ""
        varsayilan = {"sit": (4, 9), "groom": (4, 7), "lie": (6, 12), "sleep": (12, 22), "eat": (6, 9),
                      "drink": (6, 9)}
        self.dur = dur if dur is not None else rnd(*varsayilan.get(s, (2, 4)))
        if s == "stretch":
            self.dur = 2.9
        if s == "petted" and dur is None:
            self.dur = 2.8
        if s == "scratch":
            self.dur = 5.4
        if s == "wander":
            k.hedef = self._nokta_sec()
            k.hiz = 175 if random.random() < 0.18 else rnd(55, 85)
        if s == "chase":
            k.alt = "follow"
        if s == "idle" and random.random() < 0.12:
            self.ef.soyle(k, random.choice(["miyav", "mrr?"]))
        k.kneading = k.scratching = k.digging = k.wig = k.swipe = 0
        self.alt_t = 0.0

    def _nokta_sec(self):
        k = self.k
        for _ in range(14):
            p = (rnd(ZEMIN[0] + 40, ZEMIN[2] - 40), rnd(ZEMIN[1] + 20, ZEMIN[3] - 10))
            if math.hypot(p[0] - k.x, p[1] - k.y) > 200:
                return p
        return (SAHNE_W / 2, (ZEMIN[1] + ZEMIN[3]) / 2)

    def sonraki(self) -> None:
        if self.kovala:
            self.kur("chase")
            return
        if not self.otomatik:
            self.kur("idle", 9999)
            return
        son = self.k.durum
        if son == "sleep":
            self.kur("stretch")
            return
        secenek = [("wander", 5), ("idle", 2), ("sit", 2), ("groom", 1.1), ("stretch", 0.7), ("lie", 1),
                   ("sleep", 0.5), ("scratch", 0.6)]
        secenek = [o for o in secenek if o[0] != son or o[0] == "wander"]
        r = random.random() * sum(w for _, w in secenek)
        for ad, w in secenek:
            r -= w
            if r <= 0:
                self.kur(ad)
                return
        self.kur("wander")

    def _yere_indi(self, k: Kedi) -> None:
        if k.durum == "chase":
            k.alt, self.alt_t = "land", 0.0
            k.vx *= 0.15
            k.vy *= 0.15
            if math.hypot(self.mouse[0] - k.x, self.mouse[1] - k.y) < 45 * k.olcek:
                self.ef.soyle(k, "yakaladım!", 1.1)
        elif k.durum == "drop":
            k.vx = k.vy = 0
            k.kulak_dik()
            self.kur("idle", rnd(1.2, 2.2))
            if random.random() < 0.5:
                self.ef.soyle(k, "mrr…", 1)

    # -------------------------------------------------------- fare olayları

    def fare_hareket(self, x: float, y: float, simdi: float) -> None:
        self.mouse_sp = damp(self.mouse_sp, math.hypot(x - self.mouse[0], y - self.mouse[1]) * 30, 0.5, 1)
        self.mouse, self.mouse_t = (x, y), simdi

    def sev(self) -> None:
        k = self.k
        if k.durum == "sleep":
            k.eye_open = 0.4
        self.pet_poz = "sit" if k.durum in ("sit", "groom", "lie", "sleep") else "stand"
        k.vx = k.vy = 0
        self.kur("petted")
        self.ef.soyle(k, random.choice(["prrr…", "mırr"]), 1.4)
        k.goz_kirp(True)

    def kucaga_al(self) -> None:
        k = self.k
        self.kur("held", 9999)
        k.jump = k.jump_v = 0
        k.kulak_dik()
        self.ef.soyle(k, random.choice(["miyav!", "mrrr?"]), 1)

    def birak(self) -> None:
        k = self.k
        s = k.olcek
        ty = clamp(k.y + 30 * s, ZEMIN[1], ZEMIN[3])
        fall = (ty - k.y) / s + 30
        k.y, k.x = ty, clamp(k.x, ZEMIN[0], ZEMIN[2])
        k.jump, k.jump_v = max(4, fall), 0
        self.kur("drop", 9999)
        k.vx *= 0.3
        k.vy = 0

    def yuru(self, x: float, y: float) -> None:
        k = self.k
        k.hedef = (clamp(x, ZEMIN[0], ZEMIN[2]), clamp(y, ZEMIN[1], ZEMIN[3]))
        self.kur("goto", 9999)
        k.kulak_dik()

    # -------------------------------------------------------- her kare

    def karar(self, dt: float) -> Ifade:
        k, s, T = self.k, self.k.olcek, self.k.T
        self.alt_t = getattr(self, "alt_t", 0.0) + dt
        st, t = k.durum, k.durum_t
        f = Ifade()
        hx, hy = k.bas_konumu()
        fare_taze = T - self.mouse_t < 1.6
        dM = math.hypot(self.mouse[0] - hx, self.mouse[1] - hy)
        fare_yakin = fare_taze and dM < 360 * s
        fare = self.mouse

        self.look_t -= dt
        if self.look_t <= 0:
            self.look_t = rnd(0.9, 2.4)
            r = random.random()
            if r < 0.3:
                self.idle_look = "viewer"
                if random.random() < 0.45:
                    k.goz_kirp(True)
            elif r < 0.75:
                self.idle_look = (hx + rnd(-260, 260), hy + rnd(-140, 90))
            else:
                self.idle_look = None

        if st == "idle":
            f.bak = fare if fare_yakin else self.idle_look
            f.kuyruk_genlik, f.kuyruk_frekans = 0.3, 1.1
            if t > self.dur:
                self.sonraki()
        elif st in ("wander", "goto"):
            f.hareket, f.hiz = True, (110 if st == "goto" else k.hiz)
            hizli = f.hiz > 150
            f.kuyruk_genlik, f.kuyruk_frekans = (0.18, 2.6) if hizli else (0.32, 1.8)
            if fare_taze and dM < 240 * s:
                f.bak = fare
            if k.hedef and math.hypot(k.hedef[0] - k.x, k.hedef[1] - k.y) < 8:
                self.kur("sit") if st == "goto" else self.sonraki()
        elif st == "sit":
            f.poz, f.bak = "sit", fare if fare_yakin else self.idle_look
            f.kuyruk_genlik, f.kuyruk_frekans = 0.22, 0.9
            if t > self.dur:
                self.sonraki()
        elif st == "groom":
            f.poz, f.yalanma, f.goz, f.kuyruk_genlik, f.kuyruk_frekans = "sit", 1, 0.35, 0.15, 0.8
            k.alt = "rub" if int(t / 1.7) % 2 else "lick"
            if t > self.dur:
                self.kur("sit", rnd(2, 4))
        elif st == "stretch":
            if t < 2.1:
                f.poz, f.poz_hizi, f.kuyruk_genlik = "bow", 2.6, 0.1
                f.goz = 0.15 if 0.5 < t < 1.7 else 0.7
                if 0.55 < t < 1.6:
                    k.mouth_t = 1
            else:
                f.poz, f.poz_hizi = "stand", 4
            if t > self.dur:
                self.kur("wander") if self.otomatik else self.kur("idle", 9999)
        elif st == "lie":
            f.poz, f.poz_hizi, f.goz, f.kuyruk_genlik, f.kuyruk_frekans = "lie", 3, 0.62, 0.45, 0.7
            f.bak = fare if fare_yakin else ("viewer" if self.idle_look == "viewer" else None)
            if t > self.dur:
                self.sonraki()
        elif st == "sleep":
            f.poz, f.poz_hizi, f.goz, f.kuyruk_genlik, f.kuyruk_frekans = "sleep", 2.4, 0, 0.06, 0.45
            self.z_t -= dt
            if self.z_t <= 0:
                self.z_t = 1.3
                self.ef.zzz(k)
            if t > self.dur:
                self.sonraki()
        elif st == "nest":
            if t < 2.4:
                f.poz, f.goz, f.mirlama, f.kuyruk_genlik, f.kuyruk_frekans = "knead", 0.3, 1, 0.2, 0.8
                k.kneading = 1
            elif t < 3.1:
                k.kneading = 0
                if not k.alt:
                    k.alt = "turned"
                    k.dir *= -1
            else:
                f.poz, f.poz_hizi, f.goz = "sleep", 2.5, 0.3
            if t > 4.3:
                self.kur("sleep")
        elif st == "petted":
            f.poz, f.mutlu, f.mirlama, f.kulak_geri = self.pet_poz, 1, 1, -0.1
            f.kuyruk_genlik, f.kuyruk_frekans, f.kuyruk_uc, f.bak = 0.12, 0.7, 0.25, "viewer"
            if self.pet_poz == "stand":
                f.kuyruk_kivrim = 0.25
            self.heart_t -= dt
            if self.heart_t <= 0:
                self.heart_t = 0.32
                self.ef.kalp(k)
            if t > self.dur:
                self.kur("sit", rnd(3, 6))
        elif st == "held":
            f.poz, f.poz_hizi, f.kulak_geri, f.gozbebegi, f.goz = "held", 9, 0.45, 0.9, 1.12
            f.kuyruk_genlik, f.kuyruk_frekans = 0.05, 1
        elif st == "drop":
            f.poz, f.poz_hizi, f.kulak_geri, f.gozbebegi = "stand", 8, 0.3, 0.8
        elif st in ("eat", "drink"):
            yeme = st == "eat"
            f.poz, f.poz_hizi, f.kuyruk_genlik, f.kuyruk_frekans = ("eat" if yeme else "drink"), 4, 0.14, 0.6
            cyc = 2.1 if yeme else 3.6
            u = (t % cyc) / cyc
            if u > 0.8 and t > 1.5:
                f.egilme, f.goz, f.bak = -6, 1, self.idle_look
            elif yeme:
                f.goz = 0.55
                if u < 0.3:
                    f.egilme = 8
                else:
                    f.egilme = -1 + math.sin(T * 15) * 0.9
                    f.cigneme = 0.34 if math.sin(T * 15) > 0 else 0.04
            else:
                f.goz = 0.5
                w = math.sin(T * math.tau * 3.6)
                f.egilme, f.yalama = 3 + w * 1.7, (1 if w > 0.1 else 0)
            if t > self.dur:
                self.kur("sit", rnd(2.5, 4))
                k.lip_lick = 1.3
                self.ef.soyle(k, "mmm…" if yeme else "ahh", 1.4)
        elif st == "scratch":
            if t < 0.55:
                f.poz, f.poz_hizi = "rear", 6
            elif t < 4.8:
                f.poz, f.poz_hizi, f.goz, f.kulak_geri = "rear", 6, 0.55, 0.25
                f.kuyruk_genlik, f.kuyruk_frekans, f.kuyruk_uc = 0.5, 2.4, 0.5
                k.scratching = 1
            else:
                k.scratching = 0
            if t > self.dur:
                self.kur("stretch") if random.random() < 0.5 else self.kur("idle")
        elif st == "chase":
            f.bak, f.gozbebegi = fare, 0.85
            dx, dy = fare[0] - k.x, fare[1] - k.y
            d = math.hypot(dx, dy)
            if k.alt == "follow":
                if T - self.mouse_t > 3 and d < 260 * s:
                    f.poz, f.kuyruk_genlik, f.kuyruk_uc, f.gozbebegi = "sit", 0.15, 0.35, 0.7
                    k.vx *= 0.9
                else:
                    f.hareket = True
                    f.hedef = (fare[0] - sgn(dx) * 75 * s, fare[1])
                    f.hiz = 210 if d > 420 * s else 120 if d > 220 * s else 60
                    f.kuyruk_genlik, f.kuyruk_frekans, f.kuyruk_uc = 0.2, 2, 0.4
                    if 55 * s < d < 200 * s and self.mouse_sp < 500 and self.alt_t > 0.7 and abs(dy) < 160 * s:
                        k.alt, self.alt_t, self.pusu = "stalk", 0.0, rnd(0.7, 1.7)
            elif k.alt == "stalk":
                f.poz, f.kulak_geri, f.gozbebegi, f.kuyruk_uc, f.kuyruk_genlik = "crouch", 0.45, 1, 1.1, 0.04
                k.dir = sgn(dx)
                k.vx, k.vy = damp(k.vx, 0, 8, dt), damp(k.vy, 0, 8, dt)
                k.wig = 1 if self.alt_t > self.pusu * 0.45 else 0
                if d > 280 * s:
                    k.alt, self.alt_t, k.wig = "follow", 0.0, 0
                elif self.alt_t > self.pusu:
                    k.wig = 0
                    k.sicra(fare[0], fare[1])
                    k.alt, self.alt_t = "air", 0.0
            elif k.alt == "air":
                f.poz, f.poz_hizi, f.gozbebegi, f.kulak_geri, f.kuyruk_genlik = "leap", 14, 1, 0.2, 0
            elif k.alt == "land":
                f.poz, f.poz_hizi = ("crouch" if self.alt_t < 0.25 else "stand"), 8
                if self.alt_t > 0.8:
                    k.alt, self.alt_t = "follow", 0.0
            if not self.kovala:
                self.sonraki()
        elif st == "poz":
            f.poz, f.poz_hizi, f.bak = self.sabit_poz, 4, (fare if fare_yakin else self.idle_look)
            if self.sabit_poz in ("sleep",):
                f.goz = 0
        return f


class SahneWidget(QWidget):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setMinimumSize(720, 430)
        self.setMouseTracking(True)
        self.kedi = Kedi(x=SAHNE_W / 2, y=520, olcek=1.3, sinir=ZEMIN)
        self.efekt = KediEfektleri()
        self.davranis = DemoDavranis(self.kedi, self.efekt)
        self.davranis.kur("idle")
        self.durum_etiketi: QLabel | None = None
        self._basili = None
        self._saat = QElapsedTimer()
        self._saat.start()
        self._son = 0
        self._zamanlayici = QTimer(self)
        self._zamanlayici.timeout.connect(self._kare)
        self._zamanlayici.start(16)

    # sahne ↔ ekran dönüşümü
    def _olcek(self):
        K = min(self.width() / SAHNE_W, self.height() / SAHNE_H)
        return K, (self.width() - SAHNE_W * K) / 2, (self.height() - SAHNE_H * K) / 2

    def _sahneye(self, pos: QPointF):
        K, ox, oy = self._olcek()
        return (pos.x() - ox) / K, (pos.y() - oy) / K

    def _kare(self) -> None:
        simdi = self._saat.elapsed()
        dt = min(0.05, (simdi - self._son) / 1000) if self._son else 1 / 60
        self._son = simdi
        self.davranis.mouse_sp *= math.exp(-dt * 6)
        f = self.davranis.karar(dt)
        self.kedi.ifade_uygula(f, dt)
        self.kedi.guncelle(dt)
        self.efekt.guncelle(dt)
        if self.durum_etiketi is not None:
            self.durum_etiketi.setText(f"Durum: {DURUM_TR.get(self.kedi.durum, self.kedi.durum)}")
        self.update()

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor("#efe6dc"))
        K, ox, oy = self._olcek()
        p.translate(ox, oy)
        p.scale(K, K)
        # sade arka plan: duvar + zemin (oda çizimi değil)
        g = QLinearGradient(0, 0, 0, ZEMIN[1] - 40)
        g.setColorAt(0, QColor("#f6efe6"))
        g.setColorAt(1, QColor("#eadfd2"))
        p.fillRect(0, 0, SAHNE_W, ZEMIN[1] - 40, g)
        g2 = QLinearGradient(0, ZEMIN[1] - 40, 0, SAHNE_H)
        g2.setColorAt(0, QColor("#d9c3a8"))
        g2.setColorAt(1, QColor("#c7ab8d"))
        p.fillRect(0, ZEMIN[1] - 40, SAHNE_W, SAHNE_H - ZEMIN[1] + 40, g2)
        kedi_ciz(p, self.kedi)
        self.efekt.ciz(p, self.kedi)
        p.end()

    # fare
    def mouseMoveEvent(self, e) -> None:
        x, y = self._sahneye(e.position())
        self.davranis.fare_hareket(x, y, self.kedi.T)
        b = self._basili
        if b:
            if not b["drag"] and math.hypot(x - b["x"], y - b["y"]) > 6:
                b["drag"] = True
                self.davranis.kucaga_al()
                P, s = POZLAR["held"], self.kedi.olcek
                b["ox"], b["oy"] = -(P["S"][0] + 2) * s * self.kedi.dir, -(P["S"][1] - 14) * s
            if b["drag"]:
                self.kedi.x, self.kedi.y = x + b["ox"], y + b["oy"]
                self.setCursor(Qt.CursorShape.ClosedHandCursor)
                return
        self.setCursor(Qt.CursorShape.OpenHandCursor if self.kedi.kedide_mi(x, y) else Qt.CursorShape.ArrowCursor)

    def mousePressEvent(self, e) -> None:
        x, y = self._sahneye(e.position())
        self.davranis.fare_hareket(x, y, self.kedi.T)
        if self.kedi.kedide_mi(x, y):
            self._basili = {"x": x, "y": y, "drag": False}
        elif y > ZEMIN[1] - 20 and not self.davranis.kovala:
            self.davranis.yuru(x, y)

    def mouseReleaseEvent(self, _e) -> None:
        b, self._basili = self._basili, None
        if not b:
            return
        if b["drag"]:
            self.davranis.birak()
        else:
            self.davranis.sev()

    def leaveEvent(self, _e) -> None:
        self.davranis.mouse_t = -99


class OnizlemePenceresi(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Kutu · kedi önizleme")
        self.resize(1240, 680)
        self.sahne = SahneWidget()
        d = self.sahne.davranis

        panel = QVBoxLayout()
        etiket = QLabel()
        etiket.setStyleSheet("font-weight:600")
        self.sahne.durum_etiketi = etiket
        panel.addWidget(etiket)

        kutu = QGroupBox("Durumlar")
        grid = QGridLayout(kutu)
        dugmeler = [("Gezin", "wander"), ("Bekle", "idle"), ("Otur", "sit"), ("Yalan", "groom"),
                    ("Gerin", "stretch"), ("Uzan", "lie"), ("Uyu", "sleep"), ("Yoğur → uyu", "nest"),
                    ("Mama ye", "eat"), ("Su iç", "drink"), ("Tırmala", "scratch"), ("Sev", "petted")]
        for i, (ad, durum) in enumerate(dugmeler):
            b = QPushButton(ad)
            b.clicked.connect(lambda _=False, s=durum: d.sev() if s == "petted" else d.kur(s))
            grid.addWidget(b, i // 2, i % 2)
        panel.addWidget(kutu)

        poz_kutu = QGroupBox("Pozu dondur (14 poz)")
        pk = QVBoxLayout(poz_kutu)
        self.poz_sec = QComboBox()
        for ad in POZLAR:
            self.poz_sec.addItem(f"{POZ_ADLARI_TR[ad]} ({ad})", ad)
        pk.addWidget(self.poz_sec)
        goster = QPushButton("Pozu göster")
        goster.clicked.connect(self._poz_goster)
        pk.addWidget(goster)
        panel.addWidget(poz_kutu)

        ayar = QGroupBox("Ayarlar")
        ak = QVBoxLayout(ayar)
        oto = QCheckBox("Kendi kendine davransın")
        oto.setChecked(True)
        oto.toggled.connect(self._oto)
        ak.addWidget(oto)
        kov = QCheckBox("İmleci kovalasın")
        kov.toggled.connect(self._kovala)
        ak.addWidget(kov)
        ak.addWidget(QLabel("Tüy rengi"))
        kurk = QComboBox()
        for anahtar, ad in KURK_ADLARI.items():
            kurk.addItem(ad, anahtar)
        kurk.currentIndexChanged.connect(lambda _i: setattr(self.sahne.kedi, "kurk", kurk.currentData()))
        ak.addWidget(kurk)
        ak.addWidget(QLabel("Tüy dağınıklığı"))
        mess = QSlider(Qt.Orientation.Horizontal)
        mess.setRange(0, 100)
        mess.valueChanged.connect(lambda v: setattr(self.sahne.kedi, "daginiklik", v / 100))
        ak.addWidget(mess)
        panel.addWidget(ayar)

        ipucu = QLabel("Fare: kediye tıkla → sev · tutup sürükle → kucağa al · zemine tıkla → oraya yürü")
        ipucu.setWordWrap(True)
        ipucu.setStyleSheet("color:#6b5d55")
        panel.addWidget(ipucu)
        panel.addStretch(1)

        sag = QWidget()
        sag.setLayout(panel)
        sag.setFixedWidth(260)
        kok = QWidget()
        hl = QHBoxLayout(kok)
        hl.addWidget(self.sahne, 1)
        hl.addWidget(sag)
        self.setCentralWidget(kok)

    def _poz_goster(self) -> None:
        d = self.sahne.davranis
        d.sabit_poz = self.poz_sec.currentData()
        d.kur("poz", 9999)

    def _oto(self, acik: bool) -> None:
        d = self.sahne.davranis
        d.otomatik = acik
        if acik and d.k.durum in ("idle", "poz"):
            d.sonraki()

    def _kovala(self, acik: bool) -> None:
        d = self.sahne.davranis
        d.kovala = acik
        d.kur("chase") if acik else d.sonraki()


def main() -> None:
    app = QApplication.instance() or QApplication(sys.argv)
    w = OnizlemePenceresi()
    w.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
