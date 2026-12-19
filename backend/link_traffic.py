"""Send fixed, low-rate test packets over the laptop's own LAN to the USB receiver."""
from contextlib import AbstractContextManager
import ipaddress
import socket
import threading
import time

import psutil

LAN = tuple(ipaddress.ip_network(n) for n in ("10.0.0.0/8","172.16.0.0/12","192.168.0.0/16"))
PACKET = b"CDPR-LINK-TEST" + bytes(498)


def local_endpoint(raw):
    """Only accept a directly attached, private unicast IPv4 peer."""
    try:
        peer = ipaddress.IPv4Address(raw.decode("ascii"))
        if not any(peer in network for network in LAN):
            return None
        addresses = [a for rows in psutil.net_if_addrs().values() for a in rows
                     if a.family == socket.AF_INET and a.netmask]
        if any(a.address == str(peer) for a in addresses):
            return None
        for address in addresses:
            subnet = ipaddress.ip_network((address.address,address.netmask),strict=False)
            if (subnet.prefixlen >= 8 and peer in subnet
                    and peer not in (subnet.network_address,subnet.broadcast_address)):
                return address.address, str(peer)
    except (ValueError, OSError, psutil.Error):
        pass
    return None


class LinkTraffic(AbstractContextManager):
    """Acquire one peer from a CDPR status exchange and forget it on disconnect."""
    def __init__(self, stream):
        self.stream = stream
        self.stop = threading.Event()
        self.thread = None
        self.endpoint = None
        self.requested = None
        self.last_status = 0

    def observe(self, line):
        now = time.monotonic()
        if line in (b"CDPR_LINK_LOST", b"CDPR_READY_V1", b"CDPR_SWITCHING", b"CDPR_JOIN_FAILED"):
            self.endpoint = self.requested = None
        if line in (b"CDPR_PROFILE,0",b"CDPR_PROFILE,1",b"CDPR_PROFILE,2",
                    b"CDPR_PROFILE,3",b"CDPR_PROFILE,4",b"CDPR_PROFILE,5"):
            self.last_status = now
            if self.endpoint is None and (self.requested is None or now-self.requested>5):
                self.stream.write(b"CDPR_SELF\n")
                self.requested = now
        elif line.startswith(b"CDPR_SELF,") and self.requested is not None and now-self.requested<5:
            self.requested = None
            self.endpoint = local_endpoint(line[10:])
            if self.endpoint and self.thread is None:
                self.thread = threading.Thread(target=self._send,daemon=True)
                self.thread.start()
        return self.endpoint is not None

    def _send(self):
        while not self.stop.is_set():
            target = self.endpoint
            if not target or time.monotonic()-self.last_status>6:
                self.endpoint = None
                self.stop.wait(.1)
                continue
            local, peer = target
            try:
                with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock:
                    sock.setsockopt(socket.IPPROTO_IP,socket.IP_TTL,1)
                    sock.bind((local,0))
                    while (target==self.endpoint and not self.stop.is_set()
                           and time.monotonic()-self.last_status<6):
                        sock.sendto(PACKET, (peer,50099))
                        self.stop.wait(.033)
            except OSError:
                self.endpoint = None
                self.stop.wait(.25)

    def __exit__(self,*args):
        self.stop.set()
        if self.thread:
            self.thread.join(timeout=.5)
        self.endpoint = None
