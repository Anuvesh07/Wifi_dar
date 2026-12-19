from types import SimpleNamespace

import numpy as np
import pytest

from backend.motion_detector import Detector, MotionGate
from backend.replay import compare, summarize


@pytest.mark.parametrize("rate", [10, 20, 40])
def test_single_spikes_do_not_fire_and_quiet_rearms(rate):
    gate = MotionGate()
    for i in range(rate * 2):
        assert not gate.update(i/rate, 10 if i % 3 == 0 else 1, 20, 3)
    assert not gate.update(2, 4, 20, 3)
    assert gate.update(2.21, 4, 20, 3)
    assert gate.update(2.26, 1, 20, 3)
    assert gate.update(2.31, 4, 20, 3)
    assert gate.update(2.5, 1, 20, 3)
    assert not gate.update(2.7, 1, 20, 3)
    assert not gate.update(2.8, 5, 20, 3)
    assert gate.update(3.0, 5, 20, 3)


@pytest.mark.parametrize("scale", [.2, 1, 10])
def test_gain_swings_suppress_bursts_but_allow_strong_motion(scale):
    gate = MotionGate()
    for i in range(80):
        amplitude = (10 if i % 4 == 0 else 20) * scale
        assert not gate.update(i/20, 4.5 if 40 <= i < 80 else 1, amplitude, 3)
    for i in range(80, 97):
        assert not gate.update(i/20, 7, 20*scale, 3)
    assert gate.update(5, 7, 20*scale, 3)


def test_persistent_moderate_motion_can_pass_even_during_fading():
    gate = MotionGate()
    for i in range(80):
        assert not gate.update(i/20, 1 if i < 20 else 4, 10 if i % 2 else 20, 3)
    assert gate.update(4, 4, 20, 3)


def test_gap_clears_pending_motion_and_old_gain_history_expires():
    gate = MotionGate()
    assert not gate.update(0, 5, 20, 3)
    assert not gate.update(.6, 5, 20, 3)
    assert gate.update(.8, 5, 20, 3)
    for i in range(20, 160):
        gate.update(i/20, 1, 10 if i < 40 and i % 2 else 20, 3)
    assert gate.levels[0][0] >= 2.95
    assert not gate.update(8, 4, 20, 3)
    assert gate.update(8.2, 4, 20, 3)


def test_unstable_burst_cannot_fire_as_weak_samples_age_out():
    gate = MotionGate()
    for i in range(100):
        gate.update(i/20, 1, 10 if i < 15 else 20, 3)
    for i in range(100, 140):
        assert not gate.update(i/20, 4, 20, 3)


def test_invalid_radio_conditions_clear_pending_motion():
    d = Detector((3, -96))
    d.classify(0, 6, 20)
    assert d.classify(.2, 6, 20) == "Motion detected"
    frame = SimpleNamespace(rssi=-57, noise=-70, amplitudes=np.ones(62))
    assert d.update(.3, frame) == "Interference"
    assert not d.gate.active
    assert d.score is None
    frame.noise = -96
    assert d.update(.4, frame) == "Uncertain"


def test_replay_counts_onsets_once_and_resets_after_missing_input():
    samples = [(i/10, 20, 5, .1, "No motion") for i in range(12)]
    samples[5] = (.5, 20, None, .1, "Uncertain")
    old, new = compare(samples, (3, -95), 50)
    assert old == new == [.2, .8]
    assert summarize(new, [0]) == dict(hits=1, cues=1, other_onsets=1, cue_delays_s=[.2])
