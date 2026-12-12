from types import SimpleNamespace

from router.robot_bul import robot_portu_bul


def port(ad, vid, pid):
    return SimpleNamespace(device=ad, vid=vid, pid=pid)


def test_esp32_cipi_olan_port_bulunur(monkeypatch):
    monkeypatch.setenv("ROBOT_PORT", "oto")
    portlar = [port("COM1", None, None), port("COM7", 0x10C4, 0xEA60)]
    assert robot_portu_bul(portlar) == "COM7"


def test_robot_takili_degilse_none(monkeypatch):
    monkeypatch.setenv("ROBOT_PORT", "oto")
    assert robot_portu_bul([port("COM1", 0x046D, 0x0825)]) is None  # webcam, robot değil


def test_sim_ise_hic_aranmaz(monkeypatch):
    monkeypatch.setenv("ROBOT_PORT", "sim")
    assert robot_portu_bul([port("COM7", 0x10C4, 0xEA60)]) is None


def test_elle_yazilan_port_kazanir(monkeypatch):
    monkeypatch.setenv("ROBOT_PORT", "rfc2217://localhost:4000")
    assert robot_portu_bul([port("COM7", 0x10C4, 0xEA60)]) == "rfc2217://localhost:4000"


def test_ayar_yoksa_otomatik_arar(monkeypatch):
    monkeypatch.delenv("ROBOT_PORT", raising=False)
    assert robot_portu_bul([port("COM4", 0x1A86, 0x7523)]) == "COM4"