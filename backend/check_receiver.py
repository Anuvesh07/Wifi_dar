"""End-to-end hardware test. Only prints aggregate results. Default is read-only."""
import argparse
import json
import time

from .csi_parser import parse
from .serial_reader import open_uart
from .link_traffic import LinkTraffic


def parse_diagnostics(line):
    columns = line.split(b",")
    field_sets = {
        b"CDPR_LINK": ("callbacks", "to_station", "from_bssid"),
        b"CDPR_STATS": ("ping_replies", "ping_timeouts", "ap_frames", "short_frames",
                        "rx_errors", "queue_drops"),
    }
    fields = field_sets.get(columns[0])
    if (not fields or len(columns) != len(fields)+1 or
            not all(value.isdigit() and len(value) <= 10 for value in columns[1:])):
        return None
    return dict(zip(fields, map(int, columns[1:])))


def serial_lines(stream, deadline):
    pending = b""
    while time.monotonic() < deadline:
        *rows, pending = (pending + stream.read(2048)).split(b"\n")
        if len(pending) > 4096:
            pending = b""
        for raw in rows:
            yield raw.strip()


def select_profile(stream, profile):
    if profile not in range(6):
        raise ValueError("Unknown receiver profile")
    for line in serial_lines(stream,time.monotonic()+6):
        if line == b"CDPR_READY_V1":
            raise RuntimeError("Run local Wi-Fi setup first")
        if line.startswith(b"CDPR_PROFILE,"):
            if line == f"CDPR_PROFILE,{profile}".encode("ascii"):
                return
            break
    else:
        raise RuntimeError("No CDPR profile banner received")
    stream.write(f"CDPR_MODE {profile}\n".encode("ascii"))
    for line in serial_lines(stream,time.monotonic()+30):
        if line == f"CDPR_PROFILE,{profile}".encode("ascii"):
            return
        if line == b"CDPR_READY_V1":
            raise RuntimeError("Wi-Fi setup required after profile change")
    raise RuntimeError("Profile switch was not confirmed")


def measure(stream, seconds, link=None):
    start = time.monotonic()
    times = []
    last = None
    missing = restarts = bad = 0
    channels = set()
    ready = False
    profile = None
    first, latest = {}, {}
    for line in serial_lines(stream, start+seconds):
        if link is not None and line.startswith(b"CDPR_"):
            link.observe(line)
        if line.startswith(b"CDPR_PROFILE,") and line[13:] in (b"0",b"1",b"2",b"3",b"4",b"5"):
            profile=int(line[13:])
        if line == b"CDPR_READY_V1":
            ready = True
        if line.startswith((b"CDPR_STATS,", b"CDPR_LINK,")):
            current = parse_diagnostics(line)
            if current:
                for field,value in current.items():
                    first.setdefault(field,value)
                    latest[field] = value
            continue
        if not line.startswith(b"CSI_DATA,"):
            continue
        try:
            frame = parse(line.decode("ascii"))
        except ValueError:
            bad += 1
            continue
        if last is not None:
            if frame.seq <= last:
                restarts += 1
            else:
                missing += frame.seq - last - 1
        times.append(time.monotonic())
        channels.add(frame.channel)
        last = frame.seq
    end = time.monotonic()
    gap = max(b-a for a,b in zip([start]+times,times+[end]))
    stats = {k:latest[k]-v for k,v in first.items()} if first and first != latest else {}
    return dict(seconds=round(end-start,2), valid=len(times), rejected=bad,
                packets_per_second=round(len(times)/(end-start),2),
                max_gap_seconds=round(gap,3), skipped_sequences=missing,
                sequence_restarts=restarts, channels=sorted(channels),
                setup_banner=ready, profile=profile, diagnostic_delta=stats,
                stream_ok=bool(len(times)>=seconds*8 and gap<.5 and not restarts
                               and not bad and not missing and not stats.get("queue_drops")))


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port",default="COM4")
    parser.add_argument("--seconds",type=int,default=30)
    parser.add_argument("--profile",type=int,choices=range(6))
    parser.add_argument("--assist",action="store_true",help="Generate laptop-to-board traffic on the local network")
    args=parser.parse_args()
    if args.seconds<1:
        parser.error("Use at least one second")
    with open_uart(args.port,921600,.04) as stream:
        if args.profile is not None:
            select_profile(stream,args.profile)
        if args.assist:
            with LinkTraffic(stream) as link:
                for line in serial_lines(stream,time.monotonic()+12):
                    if link.observe(line):
                        break
                else:
                    raise SystemExit("No matching local receiver address. Check USB and Wi-Fi setup.")
                measure(stream,2,link)
                result=measure(stream,args.seconds,link)
        else:
            result=measure(stream,args.seconds)
    print(json.dumps(result,indent=2))
    if not result["stream_ok"]:
        if result["setup_banner"]:
            print("Firmware is ready. Complete Wi-Fi setup locally.")
        raise SystemExit(1)
