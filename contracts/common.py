"""Bütün sözleşmelerin ortak parçaları: sürüm numarası, sabit listeler ve temel model.

Bu dosyadaki listeler "kapalı"dır: listede olmayan bir değer gelirse Pydantic hata verir.
"""

from enum import StrEnum

from pydantic import BaseModel, ConfigDict

# Arayüz Sözleşmeleri dokümanının sürümü. Doküman değişince burası da değişir.
CONTRACT_VERSION = "0.3"  # 0.3 (12 Aralık): H defter sözleşmesi


class EventType(StrEnum):
    """A2 olay listesi: CV modülünün gönderebileceği anlamlı olaylar."""

    USER_ARRIVED = "user_arrived"
    USER_LEFT = "user_left"
    SMILE = "smile"
    YAWN = "yawn"
    DROWSY = "drowsy"
    LOOKING_AT_ROBOT_LONG = "looking_at_robot_long"
    # 19 Ekim (Ferhat onayı): Mustafa'nın yüz ifadesi olayları
    SAD = "sad"  # kullanıcı üzgün görünüyor -> önerilen tepki: sad
    ANGRY = "angry"  # kullanıcı sinirli görünüyor -> önerilen tepki: startled
    SURPRISED = "surprised"  # kullanıcı şaşkın görünüyor -> önerilen tepki: curious
    # 8 Aralık (Ferhat onayı, sözleşme 0.2): Mustafa'nın yeni olayları (duygular-olaylar.py)
    # El ve yüz
    HAND_NEAR = "hand_near"  # el kameraya yaklaştı
    FACE_COVERED = "face_covered"  # el yüzü kapattı
    FACE_UNCOVERED = "face_uncovered"  # el çekildi, yüz geri geldi (duration_s = kaç sn kapalı kaldı)
    # Baş
    HEAD_DOWN_LONG = "head_down_long"  # baş uzun süre öne eğik (telefona bakıyor olabilir)
    ANSWER_YES = "answer_yes"  # kafayla "evet" (yukarı-aşağı)
    ANSWER_NO = "answer_no"  # kafayla "hayır" (sağa-sola)
    # Oda ışığı
    ROOM_DARK = "room_dark"  # oda birden karardı
    ROOM_BRIGHT = "room_bright"  # oda birden aydınlandı
    # İkinci kişi
    SECOND_FACE_APPEARED = "second_face_appeared"  # görüntüde ikinci bir yüz var
    SECOND_FACE_GONE = "second_face_gone"  # ikinci yüz gitti
    # El işaretleri
    HAND_WAVE = "hand_wave"  # el sallama (selam)
    THUMBS_UP = "thumbs_up"  # baş parmak yukarı
    MIDDLE_FINGER = "middle_finger"  # orta parmak
    STOP = "stop"  # dik açık avuç, kıpırdamadan (dur işareti)
    SHUSH = "shush"  # işaret parmağı ağzın önünde (şşş)
    SALUTE = "salute"  # el alında, yatay (asker selamı)
    # Eşyalar: bu üç olayda "label" alanı (ObjectLabel) zorunludur
    OBJECT_APPEARED = "object_appeared"  # listedeki bir eşya görüntüye girdi
    OBJECT_GONE = "object_gone"  # o eşya görüntüden çıktı
    OBJECT_SHOWN = "object_shown"  # eşya elle kameraya doğru tutuluyor


# Eşya olayları: bunlarda label dolu olmalı, diğer olaylarda boş.
OBJECT_EVENTS = frozenset({EventType.OBJECT_APPEARED, EventType.OBJECT_GONE, EventType.OBJECT_SHOWN})


class ObjectLabel(StrEnum):
    """Eşya olaylarındaki "label" listesi (8 Aralık, sözleşme 0.2).

    Değerler kameranın nesne tanıyıcısının (COCO) adlarıdır; boşluklu olanlar da aynen yazılır.
    """

    CUP = "cup"
    BOTTLE = "bottle"
    CELL_PHONE = "cell phone"
    GAME_CONTROLLER = "game controller"
    REMOTE = "remote"  # TV kumandası
    SPORTS_BALL = "sports ball"
    TEDDY_BEAR = "teddy bear"
    BEAR = "bear"  # tanıyıcı bazen oyuncak ayıya "bear" der
    BOOK = "book"
    LAPTOP = "laptop"
    SCISSORS = "scissors"
    BACKPACK = "backpack"
    UMBRELLA = "umbrella"
    APPLE = "apple"
    BANANA = "banana"
    ORANGE = "orange"
    BOWL = "bowl"


class HeadDir(StrEnum):
    """A1 head_dir: kullanıcının başını çevirdiği yön, KULLANICININ KENDİ yönüne göre (sözleşme 0.2)."""

    CENTER = "center"
    LEFT = "left"
    RIGHT = "right"
    UP = "up"
    DOWN = "down"


class Emotion(StrEnum):
    """B2 duygu listesi: beynin seçebileceği duygular."""

    IDLE = "idle"
    HAPPY = "happy"
    CURIOUS = "curious"
    SLEEPY = "sleepy"
    SAD = "sad"
    PLAYFUL = "playful"
    STARTLED = "startled"


class ContractModel(BaseModel):
    """Bütün mesaj modellerinin atası.

    - extra="forbid": dokümanda olmayan bir alan gelirse hata verir ("gulumseme" gibi yazım hataları yakalanır).
    - frozen=True: mesaj oluşturulduktan sonra değiştirilemez; bir modül başkasının mesajını yanlışlıkla bozamaz.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    # Mesajı tek satırlık JSON metnine çevirir (göndermeden önce kullanılır).
    def to_json(self) -> str:
        return self.model_dump_json()

    # Gelen JSON metnini kontrol edip modele çevirir; format yanlışsa ValidationError fırlatır.
    @classmethod
    def from_json(cls, text: str | bytes):
        return cls.model_validate_json(text)
