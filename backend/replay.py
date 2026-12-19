"""Read-only comparison of the original and current decisions on saved CSI scores."""
import argparse
import json
import os
from pathlib import Path
import sqlite3

from .motion_detector import Detector


def compare(samples, baseline, sensitivity):
    """Replay both gates at identical sample times. No cue information is used here."""
    detector = Detector(baseline, sensitivity)
    limit = baseline[0] * 2 ** ((50 - sensitivity) / 40)
    previous = since = None
    old_active = active = False
    old, new = [], []
    for stamp, amplitude, score, gap, state in samples:
        invalid = score is None or state in ("Uncertain", "Interference", "Disconnected")
        if invalid or gap > .5 or (previous is not None and stamp - previous > .5):
            detector.reset()
            old_active = active = False
            since = None
        previous = stamp
        if invalid:
            continue
        # Original detector used a 150 ms hold and a 78% release threshold.
        if score > limit * (.78 if old_active else 1):
            if since is None:
                since = stamp
            if not old_active and stamp - since >= .15:
                old.append(stamp)
                old_active = True
        else:
            since, old_active = None, False
        motion = detector.classify(stamp, score, amplitude) == "Motion detected"
        if motion and not active:
            new.append(stamp)
        active = motion
    return old, new


def summarize(onsets, cues):
    if not cues:
        return {"alerts": len(onsets)}
    delays = [next((round(t-c, 3) for t in onsets if c <= t <= c+7), None) for c in cues]
    hits = sum(d is not None for d in delays)
    return {"hits": hits, "cues": len(cues), "other_onsets": len(onsets)-hits,
            "cue_delays_s": delays}


def replay(db, folder, session, sensitivity=None):
    info = db.execute(
        "SELECT label,start,end,sensitivity,threshold,noise_ref FROM sessions "
        "WHERE id=? AND interrupted=0 AND end IS NOT NULL", (session,)).fetchone()
    if not info or info[0] not in ("Walking", "Empty room validation"):
        raise ValueError(f"Expected a completed walking or empty-room session: {session}")
    label, start, end, recorded, threshold, noise = info
    cues = []
    if label == "Walking":
        paths = list(folder.glob(f"walking-{session}-*.jsonl"))
        if len(paths) != 1:
            raise ValueError(f"Expected one cue log for session {session}")
        for line in paths[0].read_text(encoding="utf-8").splitlines():
            entry = json.loads(line)
            cue = entry["cue"]
            if (entry["session"] != session or not start <= cue <= end - 7
                    or (cues and cue - cues[-1] < 10)):
                raise ValueError("Invalid or overlapping cues")
            cues.append(cue)
        if not cues:
            raise ValueError("Empty cue log")
    rows = db.execute("SELECT time,amplitude,score,gap_s,state FROM samples "
                      "WHERE session=? ORDER BY time", (session,)).fetchall()
    if not rows:
        raise ValueError("Session has no samples")
    setting = recorded if sensitivity is None else sensitivity
    old, new = compare(rows, (threshold, noise), setting)
    return dict(session=session, sensitivity=setting, samples=len(rows),
                original=summarize(old, cues), revised=summarize(new, cues))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sessions", type=int, nargs="+")
    parser.add_argument("--sensitivity", type=int)
    args = parser.parse_args()
    if args.sensitivity is not None and not 0 <= args.sensitivity <= 100:
        parser.error("Sensitivity must be between 0 and 100")
    local = Path.home() / ("AppData/Local" if os.name == "nt" else ".local/share")
    folder = Path(os.getenv("CDPR_DATA_DIR", local / "CDPR")).resolve()
    db = sqlite3.connect((folder / "monitor.sqlite3").as_uri() + "?mode=ro", uri=True)
    try:
        for session in args.sessions:
            print(json.dumps(replay(db, folder, session, args.sensitivity)))
    finally:
        db.close()
