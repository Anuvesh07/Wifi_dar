"""Interactive, RAM-only setup for CDPR firmware. Never stores or prints credentials."""
import argparse
import getpass
import sys
import time
import warnings

import serial
from serial.tools import list_ports

from .csi_parser import parse
from .serial_reader import open_uart
from .link_traffic import LinkTraffic

READY = b"CDPR_READY_V1"


def encode_setup(ssid, password):
    name, key = ssid.encode("utf-8"), password.encode("utf-8")
    if not 1 <= len(name) <= 32 or not 8 <= len(key) <= 63 or b"\0" in name + key:
        raise ValueError("Enter a 1–32 byte network name and an 8–63 byte passphrase.")
    return f"CDPR1 {name.hex()} {key.hex()}\n".encode("ascii")


def wait_for_receiver(stream, seconds=5):
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        line = stream.read_until(b"\n", 1024).strip()
        if line == READY:
            return True
        if line.startswith(b"CDPR_PROFILE,"):
            return False
        if line.startswith(b"CSI_DATA,"):
            try:
                parse(line.decode("ascii"))
            except ValueError:
                continue
            return False
    raise RuntimeError("No CDPR setup banner. Check firmware, port and power, then reset the board.")


def join(stream, ssid, password, seconds=75, link=None):
    data = encode_setup(ssid, password)
    stream.reset_input_buffer()
    if stream.write(data) != len(data):
        raise RuntimeError("Incomplete USB write. Reset the receiver.")
    connected = False
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        line = stream.read_until(b"\n", 1024).strip()
        if link is not None:
            link.observe(line)
        if line in (b"CDPR_BAD_CONFIG", b"CDPR_JOIN_FAILED", b"CDPR_NO_GATEWAY"):
            raise RuntimeError("Join failed. Check the network name, password and 2.4 GHz router.")
        if line == b"CDPR_CONNECTED":
            connected = True
            until = min(until, time.monotonic() + 10)
        if line.startswith(b"CSI_DATA,"):
            try:
                return parse(line.decode("ascii"))
            except ValueError:
                continue
    if connected:
        raise RuntimeError("Wi-Fi joined but no valid CSI arrived. Check gateway replies and the CSI settings.")
    raise RuntimeError("No confirmation from the receiver. Check the connection and reset the board.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", default="COM4")
    args = parser.parse_args()
    if not sys.stdin.isatty():
        raise RuntimeError("Use an interactive local terminal.")
    if not any(p.device == args.port and (p.vid, p.pid) == (0x10C4, 0xEA60)
               for p in list_ports.comports()):
        raise RuntimeError("Matching CP210x bridge missing. Check Device Manager.")
    print("Use only with your own board running the verified CDPR image.")
    print("Wi-Fi details travel over the USB cable without encryption and last until reset.")
    with open_uart(args.port, 921600, .35) as stream:
        if not wait_for_receiver(stream):
            print("Receiver already connected. Select this port in the dashboard.")
            return
        warnings.simplefilter("error", getpass.GetPassWarning)
        ssid = input("2.4 GHz Wi-Fi name: ")
        key = getpass.getpass("Wi-Fi passphrase (hidden): ")
        print("Checking the connection and first CSI packet...")
        with LinkTraffic(stream) as link:
            frame = join(stream, ssid, key, link=link)
        print(f"Valid CSI received on channel {frame.channel}, RSSI {frame.rssi} dBm.")
    print(f"Select {args.port} at 921600 baud in the dashboard.")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, RuntimeError, serial.SerialException, getpass.GetPassWarning) as exc:
        sys.exit(str(exc))
    except (KeyboardInterrupt, EOFError):
        sys.exit("Setup cancelled.")
