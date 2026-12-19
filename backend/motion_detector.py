from collections import deque

from .calibration import Calibration
from .signal_processing import SignalWindow


class MotionGate:
    """Confirm sustained CSI changes, with extra protection during gain swings."""

    VERSION = "gain-aware-v2"

    def __init__(self):
        self.levels = deque(maxlen=1024)
        self.reset()

    def reset(self):
        self.levels.clear()
        self.active = False
        self.unstable = False
        self.rising = self.strong = self.falling = None

    def update(self, now, score, amplitude, limit):
        if self.levels and not 0 < now - self.levels[-1][0] <= .5:
            self.reset()
        self.levels.append((now, amplitude))
        while now - self.levels[0][0] > 5:
            self.levels.popleft()
        if self.active:
            if score >= 1.1 * limit:
                self.falling = None
            elif self.falling is None:
                self.falling = now
            elif now - self.falling >= .15:
                self.active = False
                self.falling = None
        elif score < 1.2 * limit:
            self.rising = self.strong = None
            self.unstable = False
        else:
            # Compare relative to the local upper quartile. A burst stays
            # suspect even if its first weak frames age out of the window.
            levels = sorted(a for _, a in self.levels)
            reference = levels[3 * len(levels) // 4]
            if sum(a < .8 * reference for a in levels) >= .10 * len(levels):
                self.unstable = True
            # Keep separate timers so weak evidence cannot satisfy the stronger
            # condition if the signal deteriorates during a candidate event.
            if self.rising is None:
                self.rising = now
            if score < 2 * limit:
                self.strong = None
            elif self.strong is None:
                self.strong = now
            if (
                now - self.rising >= (3 if self.unstable else .18)
                or (self.strong is not None and now - self.strong >= .9)
            ):
                self.active = True
                self.unstable = False
                self.rising = self.strong = None
        return self.active


class Detector:
    def __init__(self, baseline=None, sensitivity=50):
        self.baseline = baseline
        self.sensitivity = sensitivity
        self.calibration = None
        self.reset()

    def reset(self, *, preserve_calibration=False):
        self.window = SignalWindow()
        self.gate = MotionGate()
        self.intensity = 0
        self.score = None
        if self.calibration:
            if preserve_calibration:
                self.calibration.pause()
            else:
                self.calibration = Calibration(self.calibration.seconds)

    def calibrate(self, seconds):
        self.calibration = None
        self.reset()
        self.calibration = Calibration(seconds)

    def classify(self, now, score, amplitude):
        """Apply the same decision logic to live or previously saved scores."""
        limit = self.baseline[0] * 2 ** ((50 - self.sensitivity) / 40)
        self.intensity = min(100, round(22 * score / limit))
        if self.gate.update(now, score, amplitude, limit):
            return "Motion detected"
        return "No motion"

    def update(self, now, frame):
        if self.baseline and not self.calibration and (
            frame.noise > self.baseline[1] + 10 or frame.rssi - frame.noise < 12
        ):
            self.reset()
            return "Interference"
        self.score = self.window.push(now, frame)
        if self.calibration:
            if self.score is not None:
                baseline = self.calibration.add(now, self.score, frame.noise)
                if baseline:
                    self.baseline = baseline
                    self.calibration = None
            if self.calibration:
                return "Calibrating"
        if self.score is None or not self.baseline:
            self.gate.reset()
            self.intensity = 0
            return "Uncertain"
        return self.classify(now, self.score, float(frame.amplitudes.mean()))
