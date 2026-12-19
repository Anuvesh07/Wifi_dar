import asyncio
import math
import numpy as np
import serial
from serial.tools import list_ports
from .link_traffic import LinkTraffic


def ports():
    return sorted(p.device for p in list_ports.comports())


def open_uart(port, baud, timeout=0.06):
    # Keep the ESP32 out of the bootloader when handing off the COM port.
    stream = serial.Serial(port=None, baudrate=baud, timeout=timeout, write_timeout=2)
    stream.dtr = False
    stream.rts = False
    stream.port = port
    stream.open()
    return stream


async def read_serial(port, baud, receive):
    """Read in chunks rather than invoking an OS read for each byte."""
    while True:
        try:
            with open_uart(port, baud, .035) as stream, LinkTraffic(stream) as link:
                pending = b""
                while True:
                    chunk = await asyncio.to_thread(stream.read, 2048)
                    *lines, pending = (pending + chunk).split(b"\n")
                    if len(pending) > 4096:
                        pending = b""
                    for raw in lines:
                        if raw.startswith(b"CDPR_"):
                            link.observe(raw.strip())
                        if raw.startswith(b"CSI_DATA,"):
                            receive(raw.rstrip(b"\r").decode("ascii", errors="replace"))
        except (OSError, serial.SerialException):
            await asyncio.sleep(2)


class Simulator:
    """A synthetic link with quiet intervals, movement and noise bursts."""
    def __init__(self):
        self.rng = np.random.default_rng(826)
        self.x = np.arange(64) / 64
        self.seq = 0

    def line(self, quiet=False):
        seq = self.seq
        self.seq += 1
        t = seq / 20
        x = self.x
        phase = t % 36
        moving = not quiet and (3 < phase < 8 or 14 < phase < 17 or 23 < phase < 29)
        noisy = not quiet and 32 < t % 72 < 34
        wave = math.sin(7*t) + 0.45*math.sin(13*t)
        a = 27 + 5*np.sin(16*x + t*.3) + 3*np.cos(27*x - t*.25)
        a += 1.6*math.sin(t*1.8) + self.rng.normal(0, .65)
        if moving or noisy:
            a += 5*wave + 9*np.cos(20*x + 5*t) + self.rng.normal(0, 1.8)
        a = np.maximum(2, a + self.rng.normal(0, .65, 64))
        angle = 10*x + .1*t
        data = np.rint(np.column_stack([a*np.sin(angle), a*np.cos(angle)])).astype(int)
        rssi = round(-51 + 2*math.sin(t*.6) + (wave*4 if moving else 0) + self.rng.normal(0, .8))
        noise = round((-71 if noisy else -95) + self.rng.normal(0, .6))
        return (f'CSI_DATA,{seq},00:00:00:00:00:00,{rssi},11,1,6,0,0,1,0,0,1,0,'
                f'{noise},0,6,0,{seq*50000 % 2**32},0,67,1,128,0,"{data.flatten().tolist()}"')
