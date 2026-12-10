"""Sözleşme D: Uygulama (avatar + Hub) ↔ Router. TASLAK, Ferhat onayı bekliyor.

İki yön var, ikisi de aynı bilgisayarda UDP üzerinden tek paket = tek JSON:

- D1 router → uygulama (port 5555, avatarın bugün dinlediği port):
    - AvatarMood  {"emotion", "clip"}       -> ekrandaki kedinin ruh hali (bugün zaten gidiyor)
    - AvatarLook  {"look_x", "look_y"}      -> kedinin bakışı (bugün zaten gidiyor)
    - AppStatus   {"type": "status", ...}   -> YENİ: Hub'ın ana sayfası için durum özeti
- D2 uygulama → router (port 5556, YENİ): AppCommand {"type": "command", "seq", "cmd", "value"}

Kurallar:
- Router hiçbir zaman uygulamayı beklemez; uygulama kapalıysa paketler sessizce kaybolur.
- D2 sadece 127.0.0.1'den kabul edilir. Liste dışı komut gelirse router yok sayar ve loglar.
- Gizlilik: bu mesajlarda kamera veya ekran görüntüsü için alan YOKTUR, eklenmez.
- Bugünkü avatar (robot_koprusu.py) "emotion" veya "look_x" anahtarı olmayan paketi yok sayar,
  bu yüzden AppStatus eski avatarı bozmaz. Bu yüzden durum içindeki ruh hali "mood" adını taşır.
"""

from enum import StrEnum
from typing import Literal

from pydantic import Field, model_validator

from .brain import Mood, RecentEvent
from .common import ContractModel, Emotion

AVATAR_PORT = 5555  # D1: uygulamanın dinlediği port (router/avatar_gonderici.py ile aynı)
COMMAND_PORT = 5556  # D2: router'ın dinlediği port
COMMAND_HOST = "127.0.0.1"  # D2 sadece bu bilgisayardan gelir
STATUS_MAX_HZ = 10.0  # router saniyede en fazla bu kadar AppStatus yollar
STATUS_MAX_EVENTS = 5  # AppStatus.recent_events en fazla bu kadar olay taşır


class BrainKind(StrEnum):
    """Hangi beyin çalışıyor: .env'deki BEYIN ayarının değerleri."""

    KURALLAR = "kurallar"  # brain/kurallar.py
    CLAUDE = "claude"  # gerçek Claude
    SAHTE = "sahte"  # anahtarsız sahte Claude


class RobotLink(StrEnum):
    """Router hareketleri nereye yolluyor."""

    SIMULATOR = "simulator"  # motion/ simülatörü
    ESP32 = "esp32"  # gerçek robot (ROBOT_PORT)
    NONE = "none"  # hiçbiri bağlı değil


class AppCmd(StrEnum):
    """D2 komut listesi (kapalı liste)."""

    SET_BRAIN = "set_brain"  # value: BrainKind değeri, ör. "claude"
    SET_AVATAR = "set_avatar"  # value: true/false, ekrandaki kedi açık mı
    GAME_MODE = "game_mode"  # value: true/false, kedi oyunda köşeye kıvrılsın mı
    PLAY_CLIP = "play_clip"  # value: klip adı (contracts.clip_id kuralı), ör. "hapsirma"
    NEUTRAL = "neutral"  # value: null, robot nötr poza döner


# ---------- D1: router → uygulama ----------


class AvatarMood(ContractModel):
    """D1 ruh hali: ekrandaki kedi bu duyguya geçer; clip doluysa önce o klip aranır."""

    emotion: Emotion
    clip: str | None = None


class AvatarLook(ContractModel):
    """D1 bakış: -1..+1. x: -1 sol, +1 sağ; y: -1 yukarı, +1 aşağı."""

    look_x: float = Field(ge=-1, le=1)
    look_y: float = Field(ge=-1, le=1)


class AppStatus(ContractModel):
    """D1 durum özeti: Hub'ın ana sayfası bunu gösterir."""

    type: Literal["status"] = "status"
    t: float = Field(description="Unix zamanı (saniye)")
    mood: Mood
    brain: BrainKind
    robot: RobotLink
    camera_active: bool = Field(description="Kameradan son 3 sn içinde A1 geldi mi")
    user_present: bool
    recent_events: list[RecentEvent] = Field(default_factory=list, max_length=STATUS_MAX_EVENTS)
    last_memory_note: str | None = Field(default=None, description="Günlükte gösterilecek son not")
    game_mode: bool = False


# ---------- D2: uygulama → router ----------


class AppCommand(ContractModel):
    """D2 komut: uygulama router'dan bir ayar veya hareket ister. Cevap yok; sonuç sonraki AppStatus'ta görünür."""

    type: Literal["command"] = "command"
    seq: int = Field(ge=0, description="Komut sıra numarası, sadece log için")
    cmd: AppCmd
    value: str | bool | None = None

    # Her komutun value alanı doğru türde mi diye bakar; yanlışsa mesaj reddedilir.
    @model_validator(mode="after")
    def _value_matches_cmd(self) -> "AppCommand":
        if self.cmd == AppCmd.SET_BRAIN:
            if not isinstance(self.value, str) or self.value not in {b.value for b in BrainKind}:
                raise ValueError("set_brain için value bir BrainKind olmalı (kurallar, claude, sahte)")
        elif self.cmd in (AppCmd.SET_AVATAR, AppCmd.GAME_MODE):
            if not isinstance(self.value, bool):
                raise ValueError(f"{self.cmd.value} için value true veya false olmalı")
        elif self.cmd == AppCmd.PLAY_CLIP:
            if not isinstance(self.value, str) or not self.value.strip():
                raise ValueError("play_clip için value boş olmayan bir klip adı olmalı")
        elif self.cmd == AppCmd.NEUTRAL and self.value is not None:
            raise ValueError("neutral komutunda value null olmalı")
        return self
