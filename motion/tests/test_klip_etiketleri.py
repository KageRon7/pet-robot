"""motion/clips içindeki her klibin geçerli bir duygu etiketi ve türü olduğunu denetler."""

import json
from pathlib import Path

from motion.klip import GECERLI_DUYGULAR, GECERLI_TURLER, KlipYukleyici

KLASOR = Path(__file__).resolve().parents[1] / "clips"


# Her klip dosyasında "emotion" 7 duygudan biri, "kind" de mood/special/move olmalı.
def test_her_klibin_etiketi_gecerli():
    dosyalar = sorted(KLASOR.glob("*.json"))
    assert dosyalar
    for yol in dosyalar:
        veri = json.loads(yol.read_text(encoding="utf-8"))
        assert veri.get("emotion") in GECERLI_DUYGULAR, yol.name
        assert veri.get("kind") in GECERLI_TURLER, yol.name


# "kind" alanı olmayan eski bir klip "mood" sayılmalı; bilinmeyen duygu "idle" olmalı.
def test_eksik_tur_ve_bilinmeyen_duygu(tmp_path):
    klip = {"name": "deneme", "emotion": "love", "loop": False,
            "keys": [{"t_ms": 0, "pose": {}}, {"t_ms": 100, "pose": {}}]}
    yol = tmp_path / "deneme.json"
    yol.write_text(json.dumps(klip), encoding="utf-8")
    k = KlipYukleyici.dosyadan_yukle(yol)
    assert k.tur == "mood"
    assert k.duygu == "idle"


# Geçerli tür okunmalı (özel tepki örneği).
def test_ozel_tur_okunur(tmp_path):
    klip = {"name": "hapsirma", "emotion": "startled", "kind": "special", "loop": False,
            "keys": [{"t_ms": 0, "pose": {}}, {"t_ms": 100, "pose": {}}]}
    yol = tmp_path / "hapsirma.json"
    yol.write_text(json.dumps(klip), encoding="utf-8")
    k = KlipYukleyici.dosyadan_yukle(yol)
    assert (k.duygu, k.tur) == ("startled", "special")
