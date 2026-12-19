import asyncio
from collections import deque
import time

from .csi_parser import parse
from .motion_detector import Detector
from .serial_reader import Simulator, read_serial


class Monitor:
    def __init__(self, storage, source="Simulator", baud=921600):
        self.db = storage
        self.source = source
        self.sim = source == "Simulator"
        self.baud = baud
        self.detector = Detector((3., -95.) if self.sim else None)
        self.history = deque(storage.history(source), maxlen=100)
        self.points = deque(maxlen=1400)
        self.times = deque(maxlen=500)
        self.state = "Disconnected"
        self.frame = None
        self.last = self.last_point = self.last_sample = None
        self.peak_gap = self.gap = 0
        self.rejected = self.received = 0
        self.session = None
        self.label = None
        self.start = None
        self.generation = str(time.time_ns())

    def transition(self, state, stamp):
        if state != self.state:
            self.state = state
            self.history.appendleft(dict(time=stamp, state=state))
            if not self.sim:
                self.db.event(self.source, stamp, state)

    def receive(self, line, now=None, stamp=None):
        now = time.monotonic() if now is None else now
        stamp = time.time() if stamp is None else stamp
        try:
            frame = parse(line)
        except ValueError:
            self.rejected += 1
            return
        if self.frame is None or frame.channel != self.frame.channel:
            if self.frame:
                self.stop(True)
                self.detector = Detector(sensitivity=self.detector.sensitivity)
                self.points.clear()
                self.generation = str(time.time_ns())
            self.detector.baseline = self.db.baseline(self.source, frame.channel) or (
                (3., -95.) if self.sim else None)
        if self.last is not None:
            interval = now - self.last
            self.peak_gap = max(self.peak_gap, interval)
            self.gap = max(self.gap, interval)
            restarted = frame.seq < self.frame.seq
            if interval > .5 or restarted:
                self.detector.reset(preserve_calibration=interval <= 2 and not restarted)
                self.times.clear()
        self.last = now
        self.frame = frame
        self.received += 1
        self.times.append(now)
        while self.times and now - self.times[0] >= 1:
            self.times.popleft()
        learning = self.detector.calibration
        state = self.detector.update(now, frame)
        if learning and not self.detector.calibration:
            self.db.save(self.source, frame.channel, self.detector.baseline)
        self.transition(state, stamp)
        if self.last_point is None or now - self.last_point >= .045:
            self.last_point = now
            bins = frame.amplitudes.round(2).tolist()
            point = dict(i=self.received, t=stamp, a=round(float(frame.amplitudes.mean()), 2),
                         bins=bins, rssi=frame.rssi)
            self.points.append(point)
            if self.session and (self.last_sample is None or now - self.last_sample >= .19):
                self.db.sample(self.session, point, frame, self.detector, state, self.gap)
                self.last_sample = now
                self.gap = 0

    async def run(self):
        if not self.sim:
            await read_serial(self.source, self.baud, self.receive)
            return
        generator = Simulator()
        # Seed a short simulated trace so a new preview shows both types of activity.
        now, stamp = time.monotonic(), time.time()
        for n in range(1240, 0, -1):
            self.receive(generator.line(), now - n / 20, stamp - n / 20)
        deadline = time.monotonic()
        # Simulation setup time is not a sensor outage.
        delta = deadline - now
        self.last += delta
        self.last_point += delta
        self.times = deque((t + delta for t in self.times), maxlen=500)
        self.detector.window.frames = deque(
            ((t + delta, shape) for t, shape in self.detector.window.frames), maxlen=256)
        for entry in self.history:
            entry["time"] += delta
        for point in self.points:
            point["t"] += delta
        while True:
            self.receive(generator.line(quiet=bool(self.detector.calibration)))
            deadline = max(deadline + .05, time.monotonic())
            await asyncio.sleep(deadline - time.monotonic())

    def check(self):
        age = time.monotonic() - self.last if self.last is not None else None
        if age is None or age > 2:
            if self.state != "Disconnected":
                self.detector.reset()
                self.transition("Disconnected", time.time())
        elif age > .5 and self.state != "Disconnected":
            self.transition("Uncertain", time.time())
        return age

    def record(self, label):
        self.session = self.db.start(self.source, label, self.detector)
        self.label = label
        self.start = time.time()
        self.gap = 0
        self.last_sample = None

    def stop(self, interrupted=False):
        if self.session:
            self.db.stop(self.session, interrupted)
            self.session = self.label = self.start = None

    def snapshot(self, cursor):
        age = self.check()
        frame = self.frame
        calibration = self.detector.calibration
        return dict(source=self.source, simulated=self.sim, baud=self.baud, generation=self.generation,
                    detector=self.detector.gate.VERSION,
                    state=self.state, time=time.time(), age=age, rate=sum(
                        time.monotonic() - t < 1 for t in self.times),
                    channel=frame.channel if frame else None, rssi=frame.rssi if frame else None,
                    noise=frame.noise if frame else None, sequence=frame.seq if frame else None,
                    count=self.received, rejected=self.rejected, gap=max(self.peak_gap, age or 0),
                    sensitivity=self.detector.sensitivity, calibrated=bool(self.detector.baseline),
                    intensity=self.detector.intensity if self.state in ("Motion detected","No motion") else None,
                    progress=calibration.progress if calibration else None,
                    events=list(self.history), session=self.session, label=self.label, start=self.start,
                    points=[p for p in self.points if p["i"] > cursor])
