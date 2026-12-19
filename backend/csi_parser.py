"""ESP-CSI csi_recv_router, ESP32 and ESP32-S3 LLTF. Discard the MAC field."""
import csv
import json
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class Frame:
    seq: int
    timestamp: int
    rssi: int
    noise: int
    channel: int
    amplitudes: np.ndarray


def parse(line: str) -> Frame:
    if len(line) > 4096 or not line.startswith("CSI_DATA,"):
        raise ValueError("No CSI record")
    try:
        row = next(csv.reader([line], strict=True))
        if len(row) != 25:
            raise ValueError("Unsupported format")
        seq, rssi, noise, channel, timestamp, size, invalid = (
            int(row[i]) for i in (1, 3, 14, 16, 18, 22, 23)
        )
        values = json.loads(row[24])
    except (csv.Error, RecursionError, ValueError) as exc:
        raise ValueError("Malformed CSI record") from exc
    if not (0 <= seq < 2**32 and -127 <= rssi <= 0 and -128 <= noise <= 0
            and 1 <= channel <= 14 and -2**31 <= timestamp < 2**32 and invalid in (0, 1)):
        raise ValueError("Invalid metadata")
    if (size != 128 or not isinstance(values, list) or len(values) != size
            or any(type(v) is not int or not -32768 <= v <= 32767 for v in values)):
        raise ValueError("Expected 64 complex LLTF bins")
    # The first four bytes may be invalid. Always trim the same two bins
    # to keep the frequency indices stable across packets.
    pairs = np.asarray(values[4:], dtype=float).reshape(-1, 2)
    amplitude = np.hypot(pairs[:, 0], pairs[:, 1])
    if np.count_nonzero(amplitude) < 16:
        raise ValueError("No usable signal")
    return Frame(seq, timestamp % 2**32, rssi, noise, channel, amplitude)
