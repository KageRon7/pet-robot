"""
Takılı robotu (ESP32) USB seri portlarında bulur.

.env'deki ROBOT_PORT:
    oto (ya da boş)  -> takılı portlara bakar, ESP32 çipi olanı seçer (yoksa None)
    sim              -> robot hiç aranmaz (None)
    COM5, rfc2217:// -> elle yazılan port aynen kullanılır (Wokwi için rfc2217://localhost:4000)
"""

import os

# ESP32 kartlarında sık görülen USB-seri çipleri: (VID, PID)
ESP32_CIPLERI = {
    (0x10C4, 0xEA60),  # Silicon Labs CP210x
    (0x1A86, 0x7523),  # WCH CH340
    (0x1A86, 0x55D4),  # WCH CH9102
    (0x0403, 0x6001),  # FTDI FT232
    (0x303A, 0x1001),  # ESP32-S3 / C3 yerleşik USB
}


# Robotun portunu döndürür; robot yoksa ya da istenmiyorsa None.
# portlar: testte sahte liste verilir; verilmezse bilgisayardaki gerçek portlara bakılır.
def robot_portu_bul(portlar=None) -> str | None:
    ayar = os.environ.get("ROBOT_PORT", "oto").strip()
    if ayar.lower() == "sim":
        return None
    if ayar.lower() not in ("", "oto"):
        return ayar  # elle yazılan kazanır
    if portlar is None:
        from serial.tools import list_ports  # pyserial

        portlar = list_ports.comports()
    for port in portlar:
        if (port.vid, port.pid) in ESP32_CIPLERI:
            return port.device
    return None