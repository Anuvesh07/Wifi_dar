import numpy as np


class Calibration:
    def __init__(self, seconds):
        self.seconds = seconds
        self.elapsed = 0
        self.last = None
        self.scores = []
        self.noises = []
        self.progress = 0

    def pause(self):
        self.last = None

    def add(self, now, score, noise):
        if self.last is not None:
            self.elapsed += now - self.last
        self.last = now
        self.scores.append(score)
        self.noises.append(noise)
        self.progress = min(1, self.elapsed / self.seconds)
        if self.progress < 1 or len(self.scores) < self.seconds * 4:
            return None
        center = np.median(self.scores)
        mad = np.median(np.abs(self.scores - center))
        return (float(max(1, center + max(6 * mad, .65 * center))),
                float(np.median(self.noises)))
