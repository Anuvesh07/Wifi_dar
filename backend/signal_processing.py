from collections import deque
import numpy as np


class SignalWindow:
    def __init__(self):
        self.frames = deque(maxlen=256)

    def push(self, now, frame):
        amplitudes = frame.amplitudes
        # Normalize out changes in overall receiver gain.
        shape = amplitudes / amplitudes.mean()
        self.frames.append((now, shape))
        while now - self.frames[0][0] > 1:
            self.frames.popleft()
        if len(self.frames) < 5 or now - self.frames[0][0] < .65:
            return None
        samples = np.stack([s for _, s in self.frames])
        # Robust temporal dispersion across the retained subcarriers.
        deviation = np.abs(samples - np.median(samples, axis=0))
        return float(np.median(deviation)) * 100
