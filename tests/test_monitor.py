import asyncio
import csv
import io
import time
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from serial import SerialException

from backend.csi_parser import parse
from backend.database import Database
from backend.monitor import Monitor
from backend.serial_reader import Simulator, read_serial
from backend.server import app


def example(data=None, timestamp=-42):
    if data is None:
        data = [71, 35, 23, 3] + [3, -4] * 62
    return (f'CSI_DATA,195,00:11:22:33:44:55,-58,11,1,6,1,0,1,0,1,0,0,-93,0,13,2,'
            f'{timestamp},0,67,1,128,1,"{data}"')


def test_s3_layout_and_privacy():
    frame = parse(example())
    assert (frame.seq, frame.channel, frame.rssi, frame.noise) == (195, 13, -58, -93)
    assert frame.timestamp == 2**32 - 42
    assert frame.amplitudes.tolist() == [5] * 62
    assert "00:11" not in repr(frame)


@pytest.mark.parametrize("line", [
    "boot", "CSI_DATA,", example()[:-3], example([]), example([0]*128),
    example([True]*128), example([3.5]*128), example([40000]*128),
    example().replace(",13,2,", ",99,2,"), example().replace(",128,", ",127,"),
    example().replace(",128,1,", ",128,2,"), example(timestamp=2**32),
    example().replace(",195,", ",-5,"), "CSI_DATA,"+"0"*4100
])
def test_bad_rows_rejected(line):
    with pytest.raises(ValueError):
        parse(line)


def test_distinguishes_synthetic_motion_and_interference():
    monitor = Monitor(Database(":memory:"))
    sim = Simulator()
    for i in range(720):
        monitor.receive(sim.line(), i/20, i/20)
    events = list(reversed(monitor.history))
    motion = [e["time"] for e in events if e["state"] == "Motion detected"]
    assert len(motion) == 3
    assert all(0 < hit - start < 2 for hit, start in zip(motion, [3,14,23]))
    assert [e["state"] for e in events[-3:]] == ["Interference","Uncertain","No motion"]


def test_calibration_persists_by_source_channel(tmp_path):
    path = tmp_path / "cdpr.sqlite3"
    db = Database(path)
    m = Monitor(db, "COM4")
    sim = Simulator()
    for i in range(60):
        m.receive(sim.line(quiet=True), i/20, i/20)
    assert m.state == "Uncertain"
    m.detector.calibrate(300)
    for i in range(60, 6100):
        m.receive(sim.line(quiet=True), i/20, i/20)
    assert m.state == "No motion"
    db.db.close()
    db = Database(path)
    assert db.baseline("COM4", 6) == m.detector.baseline
    assert db.baseline("COM5", 6) is None
    assert db.baseline("Simulator", 6) is None
    assert db.baseline("COM4", 1) is None
    m = Monitor(db, "COM4")
    m.receive(sim.line())
    assert m.detector.baseline
    m.receive(example())
    assert m.detector.baseline is None
    db.db.close()


def test_calibration_pauses_for_short_gaps_but_restarts_after_disconnect():
    m = Monitor(Database(":memory:"), "COM4")
    sim = Simulator()
    m.detector.calibrate(300)
    for i in range(60):
        m.receive(sim.line(quiet=True), i/20, i/20)
    before = m.detector.calibration.elapsed
    assert before > 2
    m.receive(sim.line(quiet=True), 3.7, 3.7)
    assert m.detector.calibration.elapsed == before
    for i in range(1, 21):
        m.receive(sim.line(quiet=True), 3.7+i/20, 3.7+i/20)
    assert before < m.detector.calibration.elapsed < before + .5
    m.receive(sim.line(quiet=True), 7, 7)
    assert m.detector.calibration.progress == 0


def test_timeout_recovery_and_rejected_frames():
    m = Monitor(Database(":memory:"), "COM5")
    m.receive(example(), 10, 10)
    m.detector.calibrate(300)
    m.receive("CSI_DATA,broken", 11, 11)
    assert m.rejected == 1
    with patch("backend.monitor.time.monotonic", return_value=13):
        assert m.snapshot(0)["state"] == "Disconnected"
    assert m.detector.calibration.progress == 0
    m.receive(example(), 15, 15)
    assert m.state == "Calibrating"
    assert m.peak_gap == 5


def test_recovery_after_interrupted_test(tmp_path):
    path = tmp_path / "db"
    db = Database(path)
    m = Monitor(db)
    m.record("Walking")
    m.receive(Simulator().line())
    db.db.close()
    db = Database(path)
    row = db.sessions("Simulator")[0]
    assert row["interrupted"] and row["end"]
    assert db.sessions("COM2") == []
    db.delete("Simulator")
    assert db.db.execute("select count(*) from samples").fetchone()[0] == 0
    db.db.close()


def test_serial_retry_and_fragmented_lines():
    raw = example().encode()
    lines = []
    attempts = []
    class Port:
        def open(self):
            assert self.port == "COM7" and not self.dtr and not self.rts
        def __enter__(self):
            return self
        def __exit__(self,*args):
            pass
        def read(self, size):
            return next(self.chunks)
        chunks = iter([b"boot\n"+raw[:20],raw[20:]+b"\r\n"+raw+b"\n"])

    def connect(*args, **kw):
        attempts.append(args)
        if len(attempts)==1:
            raise SerialException()
        return Port()

    def receive(line):
        lines.append(parse(line))
        if len(lines)==2:
            raise asyncio.CancelledError()

    with patch("backend.serial_reader.serial.Serial",connect),pytest.raises(asyncio.CancelledError):
        asyncio.run(read_serial("COM7",921600,receive))
    assert len(attempts)==2 and len(lines)==2


def test_controls_and_storage(tmp_path, monkeypatch):
    monkeypatch.setenv("CDPR_DATA_DIR", str(tmp_path))
    origin = {"Origin":"http://127.0.0.1"}
    with TestClient(app,base_url=origin["Origin"]) as client:
        with client.websocket_connect("ws://127.0.0.1/ws",headers=origin) as ws:
            data = ws.receive_json()
            assert data["simulated"] and data["points"]
            def post(action,**opts):
                return client.post("/api/control",headers=origin,json=dict(
                    action=action,generation=data["generation"],**opts))
            assert client.post("/api/control",json={}).status_code == 403
            assert post("source",source="invalid").status_code==400
            assert post("record",label="=SUM(1)").status_code==400
            assert post("record",label="Walking").status_code==200
            assert post("sensitivity",value=95).status_code==409
            assert post("delete").status_code==409
            time.sleep(.4)
            assert post("stop").status_code==200
            session=client.get("/api/sessions").json()["rows"][0]["id"]
            output=client.get(f"/api/export/{session}").text
            assert "00:00:00" not in output
            rows=list(csv.DictReader(io.StringIO(output)))
            assert rows and rows[0]["label"]=="Walking"
            assert post("delete").status_code==200
            assert client.get(f"/api/export/{session}").status_code==404
            assert post("record",label="Walking").status_code==409
