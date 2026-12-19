# Motion detector verification

The dashboard reports `gain-aware-v2` in its local WebSocket snapshots. The ESP32 firmware, one-second CSI dispersion score and calibration format are unchanged. Existing baselines remain usable if the router, channel, receiver and room layout have stayed fixed.

## Decision rules

- The signal level used for comparison is the calibrated score threshold times `2 ** ((50 - sensitivity) / 40)`.
- A candidate starts at 1.2 times that level. Normally it must last 180 ms. An active alert clears below 1.1 times the level for 150 ms.
- The detector keeps up to five seconds of raw mean amplitudes. If at least 10% are below 80% of the upper quartile, the current candidate requires extra evidence. It can pass with 900 ms continuously at twice the comparison level, or three seconds at the ordinary entry threshold. The stricter rule stays in force for the entire candidate.
- Missing data, interference, source changes and calibration clear pending decisions. A sensitivity change also clears the decision history. Cue times and test labels play no role in live detection.

## Replay

Run `python -m backend.replay 2 3 4 5` on the recording laptop. The tool opens SQLite read-only and expects the walking cue logs beside the database. It compares both decision rules on the same saved score and amplitude samples, using each session's recorded sensitivity unless overridden with `--sensitivity`. It counts the first fresh motion onset within seven seconds of each cue. Extra onsets are reported separately. A continuous alert cannot count for a second crossing.

The recordings contain roughly five samples per second. The live receiver typically delivers about twenty. A replay can miss transitions or shift their timing. The old detector's replay counts therefore differ from the original live counts. Thresholds were explored on these same sessions, so these results describe tuning only.

| Saved session | Sensitivity | Original replay | Revised replay |
| --- | ---: | ---: | ---: |
| 2 · Practice | 50% | 6/10 | 3/10 |
| 3 · Walking | 50% | 8/20 | 7/20 |
| 4 · Walking | 60% | 13/20 | 17/20 |
| 5 · Empty room | 60% | 10 alerts | 1 alert |

At 60%, cues 11, 13 and 15 had no fresh onset in the revised replay. Cue 5 was borderline at 6.991 seconds. Other onsets during the walking recording increased from two to three. The stronger filter missed more weak changes at 50%. Retain 60% for the next comparison. A live 35-second connection check after loading the revision received 734 valid packets on channel 10 with zero rejections. No walking or empty-room labels were collected in that check.

## Next live test

Keep sensitivity at 60% throughout the next two recordings. Repeat 20 walks on the same path, then leave the room for a separate ten-minute run. Log any skipped cues or late starts. Confirm the room was empty. Check for carried alerts, periods without usable readings and extra onsets. The targets remain at least 18 of 20 walking hits and at most one false alert in ten minutes. Measure true latency from actual walk starts where available.
