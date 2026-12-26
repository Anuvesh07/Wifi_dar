# CDPR · Wi-Fi room monitor

**Watch movement change a Wi-Fi signal.** CDPR reads channel state information (CSI) from an ESP32, compares it with a quiet-room baseline and shows changes in a local dashboard. You can explore the whole interface with the built-in simulator.

**[Watch the CDPR video on YouTube](https://www.youtube.com/watch?v=J7gPahkFBBk)**

[Quick start](#quick-start) · [Connect an ESP32](#connect-an-esp32) · [How it works](#how-it-works) · [Test results](#test-results) · [Roadmap](#roadmap) · [Privacy](#privacy-and-storage) · [License](#license)

![A person changes reflected Wi-Fi paths between the router and ESP32. The laptop supplies local test traffic and receives measurements over USB.](documentation/room.svg)

> **Prototype scope** — CDPR detects signal changes associated with motion. A person sitting still may produce a quiet signal. Never use “No motion” to conclude that the room is empty.

## Quick start

On Windows, install Python 3.13 and Node.js. From the repository root, run these commands in PowerShell. The first install needs internet access.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
npm.cmd --prefix frontend ci --ignore-scripts
npm.cmd --prefix frontend run build
.\.venv\Scripts\python.exe launch.py
```

For later launches, double-click **Start CDPR.cmd**. Open [the local dashboard](http://127.0.0.1:8765/) if needed. To skip opening a tab, add `--no-browser` to the launch command. Press **Ctrl+C** in the terminal to stop the service.

### Try the simulator

![Dashboard in Simulated data mode with the signal surface, motion state, amplitude graph, subcarrier heatmap and activity log](documentation/monitor.png)

Every launch starts in **Simulated data**. CDPR generates 62 seconds of history and continues at 20 packets per second. These readings describe a simulation. A disconnected board never silently switches to the simulator.

1. Select **30s**. Compare spikes in **CSI amplitude** with vertical patterns in the **Subcarrier heatmap**. Pause to inspect a moment. The activity log and active recording keep running.
2. Choose **Calibrate** for an eight-second quiet simulation plus signal warm-up. The ESP32 needs five quiet minutes.
3. Select **Start test**, choose a label and start recording. Stop the test after a few seconds. Labels describe your experiment and have no effect on the signal or detector.
4. Open **Test sessions → Export CSV**. Sessions are filtered by source. Recording locks the source and sensitivity controls.

Use the bell for motion notifications in the current tab. **Settings** lets you change sensitivity or delete stored data for the selected source.

## Connect an ESP32

The tested receiver was a **classic ESP32-D0WD-V3**, 4 MB flash, with CDPR firmware **1.0.3**. The firmware image targets the classic ESP32. Do not flash it onto an ESP32-S3.

| Step | What to do |
| --- | --- |
| Prepare | Follow the [firmware guide](firmware/esp32-csi/README.md). Put the board and router on opposite sides of the test area. Keep both fixed. |
| Connect | Use a USB data cable. Put the laptop and board on the same private LAN, with 2.4 GHz Wi-Fi for the ESP32 and client-to-client traffic enabled. |
| Configure | Select **Simulator** to release the port. For COM4, run **Set up CDPR Wi-Fi.cmd**. For another port, use `.\.venv\Scripts\python.exe -m backend.setup_wifi --port COM7` with your port. Repeat after resetting the board. |
| Verify | Open **Simulated data**, choose the board’s port, set **921600 baud** and click **Apply source**. Check that the packet count increases. |
| Calibrate | Leave the room empty for **five minutes**. Recalibrate if you move the board, router or furniture, or change the port assignment. |

While the receiver is selected, the laptop sends small UDP packets through the router to the ESP32. This keeps measurements flowing even on a quiet network. Select **Simulator** or stop the service to end this traffic. Closing a browser tab leaves the service running.

## How it works

![The ESP32 and simulator feed a common parser. It selects 62 bins and measures one-second variation before comparing it with baseline noise.](documentation/pipeline.svg)

The upper signal surface shows recent subcarrier samples in perspective. The amplitude plot shows their average strength in arbitrary units. The heatmap separates the **62 usable bins** over time, with colour relative to the displayed range. Missing samples can leave blank columns.

| Dashboard state | Interpretation |
| --- | --- |
| **Motion detected** | Signal variation stayed above the detection threshold long enough to trigger an alert. |
| **No motion** | The detector sees no sustained change. Someone may still be present. |
| **Calibrating** | CDPR is learning the quiet-room baseline. |
| **Interference** | Increased noise or a weak signal makes the measurement unreliable. |
| **Uncertain** | The baseline is missing or there is too little recent data. |
| **Disconnected** | Valid packets stopped for more than two seconds, or the dashboard lost the service. |

<details>
<summary><strong>Signal processing and recovery</strong></summary>

PySerial reads the selected port. The simulator uses the same CSV format. The parser accepts 25 fields with 128 CSI values and skips two potentially invalid complex bins.

NumPy normalizes each frame by its mean magnitude, then computes median absolute deviation over a one-second window. The empty-room baseline supplies a threshold and noise reference. The detector checks five seconds of raw amplitudes for repeated drops. If reception is unstable, it needs stronger or longer evidence. Brief dips do not clear an alert. Sustained quiet rearms the detector.

Motion intensity is a capped score relative to the sensitivity-adjusted baseline. It is not a probability. See the [decision rules](documentation/detector.md) for exact thresholds.

Gaps over half a second pause calibration until the window refills. Gaps over two seconds or a receiver sequence restart reset calibration. Serial errors trigger a retry. Changing Wi-Fi channels interrupts recording and selects the new channel’s baseline. After a restart, reselect the same port to reuse its channel baseline.

</details>

## Test results

The [assisted hardware test](documentation/ESP32-firmware-test.md) delivered **21.89 valid measurements per second** with no skipped sequence numbers or queue drops. That test verified acquisition. Walking and empty-room trials measure detection quality separately.

| Run at 60% sensitivity | Walking cues with a fresh alert | Alerts in 10 empty minutes |
| --- | ---: | ---: |
| Original detector, live trial | 14/20 | 13 |
| Original detector, saved-data replay | 13/20 | 10 |
| Revised detector, same replay | **17/20** | **1** |
| Target for fresh live trials | ≥ 18/20 | ≤ 1 |

![In offline replay, the new detector increased hits from 13 to 17 out of 20 and reduced empty-room alerts from 10 to 1.](documentation/replay.svg)

**Why the numbers differ.** The receiver typically delivers about 20 samples per second. Recordings store about five, so replay can miss or shift transitions. A hit counted once per cue if a fresh alert appeared within seven seconds. Cue timing includes the participant’s reaction time.

The revised detector was tuned on these recordings. At 50% sensitivity it missed more weak changes. **Fresh live validation is pending.** Next, keep sensitivity at 60%, repeat 20 walks and record a separate ten-minute empty-room test.

[Review the replay comparison](documentation/detector.md) · [Run the room trials](documentation/validation.md)

## Roadmap

| Phase | Status | Goal |
| --- | --- | --- |
| 0 · Room preparation | Protocol ready | Fix the hardware positions, mark routes and establish a baseline. |
| 1 · Wi-Fi sensing | Working prototype | Capture CSI, filter noise and validate the revised detector on fresh trials. |
| 2 · Doorway counting | Planned | Use two sensing zones to distinguish entry, exit and a turnaround. |
| 3 · Spatial display | Optional | Map anonymous moving targets with an additional radar sensor. |
| 4 · Reliability | Planned | Test long runs, interference, coverage and recovery from disconnects. |

## Privacy and storage

Use CDPR only in a room you control with everyone’s consent. The FastAPI service listens on loopback. Charts, fonts and icons are bundled locally. The monitor uses no camera, microphone or cloud processing. All local tabs share one source and recording. Other programs on this computer may access the local service, which has no account system.

- **Database** — SQLite lives at `%USERPROFILE%\AppData\Local\CDPR\monitor.sqlite3` on Windows. Set `CDPR_DATA_DIR` before launch to override it. Run one service per database.
- **Live data** — The chart buffer stays in memory. CDPR discards raw serial lines, credentials and MAC addresses. It displays the latest 100 state changes. Hardware events older than seven days are pruned on the next event for that port. Simulated activity is transient.
- **Recordings** — Labelled tests and baselines persist until deleted. Each saved row includes bin magnitudes, detector state, sensitivity and the largest packet gap since the previous sample. Unix timestamps use seconds. The device counter uses microseconds and can wrap.
- **Exports** — Stop recording explicitly. A service interruption marks unfinished tests as interrupted. Deleting a source’s data leaves previously downloaded CSV files on disk. Store exports outside synced folders when appropriate.

## Rebuild or verify

After editing the frontend, rebuild the bundle. For runtime-only Python dependencies use `requirements.txt`. The development dependencies include the test tools.

```powershell
npm.cmd --prefix frontend run build
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m tests.browser_check
```

The browser check uses installed Chrome and an isolated temporary database. Screenshots are written under `tmp`.

## License

WiFi_DAR (CDPR) is licensed under the [Apache License, Version 2.0](LICENSE). You may use, modify and distribute the original code, including in commercial products, under those terms.

Third-party software, fonts and icons retain their own licenses. Review the [third-party notices](THIRD_PARTY_NOTICES.md) before redistributing a dashboard build or firmware archive.
