# Phase 1 room trials

The [hardware stream test](../firmware/esp32-csi/README.md#receiver-behavior-and-diagnostics) passed with laptop assistance. See [detector checks](detector.md) for replay results. Use fresh recordings to measure live performance.

Agree on participation, keep router and receiver fixed and use the same walking route. Record the source, channel, firmware revision, sensitivity, room layout and any fan or door changes. Use a second observer or a clock to log the ground truth separately. A stationary person may produce no movement signal.

| Stage | Protocol | What to check |
| --- | --- | --- |
| Baseline | Calibrate for 5 empty minutes | The baseline completes and the signal settles. Restart if a person enters. |
| Practice | 10 walks | Adjust placement or sensitivity. Recalibrate after changes in placement. |
| Sitting still | 3 minutes | Note any changes while stationary. |
| Hand movement | 2 minutes | Note changes that register. |
| Fan running | 3 minutes | Count alerts and interference states. |
| Door movement | 10 open/close cycles | Separate door responses from walking. |
| Doorway walk | 10 passes | Note missed routes. |
| Walking validation | 20 new passes spaced at least 10 seconds apart | Freeze sensitivity and record pass start and end against the laptop clock. |
| Empty room validation | 10 fresh minutes | Count distinct motion onsets. |
| Continuous operation | 60 minutes | Record maximum gap and packet continuity. |
| Recovery | Unplug and reconnect the board, then restart the service | Verify disconnection, reconnection, port reselection and baseline recovery. |

Use one labelled recording per test. Export each CSV from **Test sessions**. Use the **time** column for host time and **state** for detected transitions. Record the first new motion onset during each walk or up to two seconds after its end. Count it once. Record onset minus walk start separately for latency. Saved samples are spaced about 0.2 seconds apart, so mark borderline timing results for review. Check each recording's beginning and end as well as **gap_s** and the monitor's maximum gap. Exclude interrupted or disconnected runs from pass claims and repeat them. Treat interference and uncertain periods as missing evidence.

| Criterion | Target | Observed |
| --- | --- | --- |
| Walking hits | At least 18 / 20 | Pending |
| False alerts | At most 1 / 10 empty minutes | Pending |
| Detection delay | Within 2 seconds | Pending |
| Continuous running | 60 minutes | Pending |
| Unexplained gaps | Under 5 seconds | Pending |
| Recovery | Successful | Pending |
| Camera and cloud processing | Neither used | Verify on hardware |

Do not infer occupancy, identity, entry direction, body position or an empty room from this prototype.
