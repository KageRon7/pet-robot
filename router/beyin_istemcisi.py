"""
Beyne soru sorma yolu.

Ne işe yarar: Router'ın bir olay için beyne B1 bağlamı gönderdiği yer.
Soru ayrı görevde gider, router beklemez. Cevap gelmezse (zaman aşımı,
hata) None döner ve kedi refleksle devam eder.
Hangi beyin? .env dosyasındaki BEYIN ayarı seçer:
  BEYIN=kurallar (varsayılan) -> brain/kurallar.py
  BEYIN=claude                -> brain/claude_beyin.py, gerçek Claude (ANTHROPIC_API_KEY gerekir)
  BEYIN=sahte                 -> brain/claude_beyin.py, sahte Claude (anahtarsız deneme)
Claude beyni sorun yaşarsa kendisi kural beynine döner.
"""

import asyncio
import os
from datetime import datetime

from contracts import BrainContext, Emotion, Mood, RecentEvent, Session

SON_OLAY_PENCERESI_S = 5 * 60  # B1: son 5 dakikadaki olaylar
BEYIN_ZAMAN_ASIMI_S = 5.0


class BaglamTutucu:
    """Gelen olayları hatırlar ve her olay için B1 bağlamını kurar."""

    # Boş bir hafızayla başlar.
    def __init__(self) -> None:
        # Her kayıt: (zaman, olay, eşya adı). Eşya adı sadece object_* olaylarında dolu, yoksa None.
        self._son_olaylar: list[tuple[float, object, object]] = []
        self._masaya_gelis: float | None = None

    # Yeni bir olayı hatırlar. label = eşya adı (örn. "cup"); eşya olayı değilse None kalır.
    def olay_ekle(self, olay, simdi: float, label=None) -> None:
        ad = str(getattr(olay, "value", olay))
        if ad == "user_arrived":
            self._masaya_gelis = simdi
        elif ad == "user_left":
            self._masaya_gelis = None
        self._son_olaylar.append((simdi, olay, label))
        # 5 dakikadan eski olayları unut (k[0] = kaydın zamanı)
        self._son_olaylar = [k for k in self._son_olaylar if simdi - k[0] <= SON_OLAY_PENCERESI_S]

    # Beyne gidecek B1 bağlamını kurar; eşya adı da olayla birlikte gider.
    def olustur(self, simdi: float) -> BrainContext:
        dakika = 0.0 if self._masaya_gelis is None else (simdi - self._masaya_gelis) / 60
        return BrainContext(
            now=datetime.fromtimestamp(simdi).replace(microsecond=0),
            current_mood=Mood(emotion=Emotion.IDLE, intensity=0.3),  # ileride gerçek ruh hali
            session=Session(user_present_minutes=round(dakika, 1), last_break_minutes_ago=round(dakika, 1)),
            recent_events=[
                RecentEvent(event=o, ago_s=round(simdi - z, 1), label=l) for z, o, l in self._son_olaylar
            ],
            memories=[],  # ileride RAG / hafıza buraya gelecek
        )




_claude_beyin = None  # Claude beyni bir kez kurulur, sonra hep aynısı kullanılır
_secim_yapildi = False  # .env bir kez okunur
_beyin_turu = "kurallar"  # şu an çalışan beyin: "kurallar", "claude" ya da "sahte"
BEYIN_TURLERI = ("kurallar", "claude", "sahte")


# İstenen beyni kurar. Claude kurulamazsa (anahtar yok vb.) kural beynine döner.
def _beyni_kur(secim: str) -> None:
    global _claude_beyin, _beyin_turu
    _claude_beyin = None
    _beyin_turu = "kurallar"
    if secim not in ("claude", "sahte"):
        print("[BEYİN] kural beyni kullanılıyor")
        return
    from brain.claude_beyin import ClaudeBeyin, GercekClaudeIstemci, SahteClaudeIstemci

    try:
        istemci = GercekClaudeIstemci() if secim == "claude" else SahteClaudeIstemci()
    except Exception as hata:  # anahtar yoksa kedi kural beyniyle devam eder
        print(f"[BEYİN] Claude beyni kurulamadı ({hata}), kural beyni kullanılıyor")
        return
    _claude_beyin = ClaudeBeyin(istemci)
    _beyin_turu = secim
    print(f"[BEYİN] {secim} beyni kullanılıyor")


# .env'deki BEYIN ayarına göre Claude beynini bir kez kurar; kural beyni seçiliyse None döner.
def _claude_beynini_al():
    global _secim_yapildi
    if not _secim_yapildi:
        _secim_yapildi = True
        try:
            from dotenv import load_dotenv

            load_dotenv()
        except ImportError:
            pass
        _beyni_kur(os.environ.get("BEYIN", "kurallar").strip().lower())
    return _claude_beyin


# Çalışırken beyni değiştirir (uygulamadan gelen set_brain komutu, sözleşme D2).
# Liste dışı değer yok sayılır; Claude kurulamazsa kural beynine düşer. Çalışan beynin adını döner.
def beyin_ayarla(secim: str) -> str:
    global _secim_yapildi
    secim = str(secim).strip().lower()
    if secim not in BEYIN_TURLERI:
        print(f"[BEYİN] bilinmeyen beyin '{secim}' istendi, değişmedi")
        return beyin_turu()
    _secim_yapildi = True  # artık .env'e bakılmaz, uygulamanın seçimi geçerli
    _beyni_kur(secim)
    return _beyin_turu


# Şu an çalışan beynin adı: "kurallar", "claude" ya da "sahte".
def beyin_turu() -> str:
    _claude_beynini_al()
    return _beyin_turu

_secim_yapildi = False  # .env bir kez okunur


# .env'deki BEYIN ayarına göre Claude beynini bir kez kurar; kural beyni seçiliyse None döner.
def _claude_beynini_al():
    global _claude_beyin, _secim_yapildi
    if not _secim_yapildi:
        _secim_yapildi = True
        try:
            from dotenv import load_dotenv

            load_dotenv()
        except ImportError:
            pass
        secim = os.environ.get("BEYIN", "kurallar").strip().lower()
        if secim not in ("claude", "sahte"):
            print("[BEYİN] kural beyni kullanılıyor")
            return None
        from brain.claude_beyin import ClaudeBeyin, GercekClaudeIstemci, SahteClaudeIstemci

        try:
            istemci = GercekClaudeIstemci() if secim == "claude" else SahteClaudeIstemci()
        except Exception as hata:  # anahtar yoksa kedi kural beyniyle devam eder
            print(f"[BEYİN] Claude beyni kurulamadı ({hata}), kural beyni kullanılıyor")
            return None
        _claude_beyin = ClaudeBeyin(istemci)
        print(f"[BEYİN] {secim} beyni kullanılıyor")
    return _claude_beyin


# Bağlamı seçili beyne gönderir ve kararı döner.
async def _beyne_gonder(baglam: BrainContext):
    from brain.kurallar import karar_ver

    print(f"[BEYİN-SORU] gönderildi ({len(baglam.recent_events)} son olay)")
    claude = _claude_beynini_al()
    if claude is not None:
        return await claude.karar_ver(baglam)
    # decide senkron bir fonksiyon; ayrı thread'de çalıştırıyoruz ki router donmasın.
    return await asyncio.to_thread(karar_ver, baglam)


async def beyne_sor(baglam: BrainContext):
    """Beyne sorar. Cevap alınamazsa None döner, asla hata fırlatmaz."""
    try:
        return await asyncio.wait_for(_beyne_gonder(baglam), timeout=BEYIN_ZAMAN_ASIMI_S)
    except asyncio.TimeoutError:
        print("[BEYİN-SORU] cevap gelmedi (zaman aşımı), refleksle devam")
    except Exception as hata:
        print(f"[BEYİN-SORU] HATA: {hata!r}, refleksle devam")
    return None
async def tik_sor(baglam: BrainContext):
    """Davranış beynine tik gönderir (~1 sn'de bir). None = yapacak bir şey yok. Asla hata fırlatmaz.

    Claude beyni seçili olsa da tik doğrudan davranış beynine gider (sıkılma, uyku, ilgi isteme).
    """
    try:
        from brain.kurallar import tik

        return await asyncio.wait_for(asyncio.to_thread(tik, baglam), timeout=BEYIN_ZAMAN_ASIMI_S)
    except asyncio.TimeoutError:
        print("[BEYİN-TİK] cevap gelmedi (zaman aşımı)")
    except Exception as hata:
        print(f"[BEYİN-TİK] HATA: {hata!r}")
    return None


def beyin_basamagi() -> str | None:
    """Davranış beyninin şu anki basamağı: 'dinlenme', 'ilgilenme', 'sikilma', 'uyku', 'kose'.

    Kafa takibi bunu sorar. Beyin henüz yüklenmediyse ya da hata olursa None döner.
    Not: davranis._beyin iç değişken; beyin ekibi ileride basamak() diye bir fonksiyon açarsa buradan ona geçilir.
    """
    try:
        from brain import davranis

        return davranis._beyin.durum.basamak
    except Exception:
        return None