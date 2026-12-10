"""Sözleşme D (uygulama ↔ router) testleri. Çalıştırmak: python -m pytest contracts/tests/test_arayuz.py -v"""

import json

import pytest
from pydantic import ValidationError

from contracts import AppCmd, AppCommand, AppStatus, AvatarLook, AvatarMood, BrainKind, RobotLink


# Örnek bir durum mesajı üretir (testlerde tekrar yazmamak için).
def _durum(**degisen):
    alanlar = dict(
        t=1765360000.0,
        mood={"emotion": "happy", "intensity": 0.7},
        brain="kurallar",
        robot="simulator",
        camera_active=True,
        user_present=True,
        recent_events=[{"event": "smile", "ago_s": 3.0}],
    )
    alanlar.update(degisen)
    return AppStatus.model_validate(alanlar)


# ---------- D1 ----------

# Bugün router'ın avatara yolladığı iki mesaj sözleşmeye uymalı.
def test_bugunku_avatar_mesajlari():
    assert AvatarMood.from_json('{"emotion": "happy", "clip": null}').emotion == "happy"
    assert AvatarLook.from_json('{"look_x": -0.4, "look_y": 0.1}').look_x == -0.4


# Bakış -1..+1 dışında olamaz.
def test_bakis_siniri():
    with pytest.raises(ValidationError):
        AvatarLook(look_x=1.5, look_y=0)


# Durum mesajı JSON'a gidip geri gelince aynı kalmalı.
def test_durum_gidip_gelir():
    durum = _durum(last_memory_note="Kaan bugün çok güldü")
    assert AppStatus.from_json(durum.to_json()) == durum
    assert json.loads(durum.to_json())["type"] == "status"


# Durum mesajında "emotion" ve "look_x" anahtarı olmamalı: bugünkü avatar bu paketi yok saysın.
def test_durum_eski_avatari_bozmaz():
    veri = json.loads(_durum().to_json())
    assert "emotion" not in veri and "look_x" not in veri and "clip" not in veri


# Gizlilik: listede olmayan (ör. görüntü) alanı kabul edilmez.
def test_durumda_goruntu_alani_yok():
    with pytest.raises(ValidationError):
        _durum(frame="base64...")


# En fazla 5 olay taşınır.
def test_durum_en_fazla_bes_olay():
    with pytest.raises(ValidationError):
        _durum(recent_events=[{"event": "smile", "ago_s": float(i)} for i in range(6)])


# ---------- D2 ----------

# Her komutun doğru örneği kabul edilmeli.
@pytest.mark.parametrize(
    "metin",
    [
        '{"type": "command", "seq": 1, "cmd": "set_brain", "value": "claude"}',
        '{"type": "command", "seq": 2, "cmd": "set_avatar", "value": false}',
        '{"type": "command", "seq": 3, "cmd": "game_mode", "value": true}',
        '{"type": "command", "seq": 4, "cmd": "play_clip", "value": "hapsirma"}',
        '{"type": "command", "seq": 5, "cmd": "neutral", "value": null}',
    ],
)
def test_gecerli_komutlar(metin):
    komut = AppCommand.from_json(metin)
    assert isinstance(komut.cmd, AppCmd)


# Yanlış türde value veya liste dışı komut reddedilmeli.
@pytest.mark.parametrize(
    "metin",
    [
        '{"type": "command", "seq": 1, "cmd": "set_brain", "value": "gpt"}',
        '{"type": "command", "seq": 2, "cmd": "set_avatar", "value": "evet"}',
        '{"type": "command", "seq": 3, "cmd": "play_clip", "value": ""}',
        '{"type": "command", "seq": 4, "cmd": "neutral", "value": true}',
        '{"type": "command", "seq": 5, "cmd": "shutdown", "value": null}',
        '{"type": "command", "seq": -1, "cmd": "neutral"}',
    ],
)
def test_gecersiz_komutlar(metin):
    with pytest.raises(ValidationError):
        AppCommand.from_json(metin)


# BrainKind değerleri router/beyin_istemcisi.py'deki BEYIN seçenekleriyle aynı olmalı.
def test_beyin_secenekleri():
    assert {b.value for b in BrainKind} == {"kurallar", "claude", "sahte"}
    assert RobotLink("esp32") == RobotLink.ESP32
