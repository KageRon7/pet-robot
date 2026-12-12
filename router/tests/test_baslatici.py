import socket
import sys

from router.baslatici import Baslatici, port_bos


def test_dolu_port_dolu_gorunur():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.bind(("127.0.0.1", 0))
        dolu = s.getsockname()[1]
        assert port_bos(dolu) is False


def test_robot_varsa_router_robotla_acilir():
    b = Baslatici(durum_degisti=lambda *a: None)
    b.robot_portu = "COM7"
    assert b._router_komutu()[-2:] == ["--robot", "COM7"]


def test_robot_yoksa_router_penceresiz_acilir():
    b = Baslatici(durum_degisti=lambda *a: None)
    b.robot_portu = None
    assert b._router_komutu() == [sys.executable, "-u", "-m", "router.canli", "--penceresiz"]


def test_avatar_hubdaysa_ayri_acilmaz():
    b = Baslatici(avatar_ayri_surec=False, durum_degisti=lambda *a: None)
    assert "avatar" not in b.parcalar

from router.canli import robot_adresi

def test_robot_adresi():
    assert robot_adresi(["--robot", "COM5"]) == "COM5"
    assert robot_adresi(["--esp32"]) == "rfc2217://localhost:4000"
    assert robot_adresi(["--penceresiz"]) is None