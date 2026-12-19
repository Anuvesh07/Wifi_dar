# CDPR · Wi-Fi room monitor

CDPR uses Wi-Fi channel state information from an ESP32 to detect movement and display signal changes in a local dashboard. You can try the simulator without hardware.

On a fresh checkout, follow [Rebuild or verify](#rebuild-or-verify) to install the dependencies and build the interface. Then double-click **Start CDPR.cmd** on Windows. The dashboard opens at [127.0.0.1:8765](http://127.0.0.1:8765/). Keep the terminal open and use Ctrl+C there to stop. To start without opening a tab, run `python launch.py --no-browser` with the dependencies installed in your active environment.

**Every launch starts in Simulated data.** A generated 62-second history and continuing 20 packet/s signal exercise the parser, plots and detector. They tell you nothing about movement in your room. The simulator never takes over from a disconnected board.

## Try it

1. Change the time range and pause the plots. The activity log and any test keep running. Enable the bell for in-tab motion alerts.
2. Choose **Calibrate** for an eight-second synthetic baseline plus signal warm-up. Hardware calibration needs five quiet minutes.
3. Choose **Start test**, label a recording and stop it after a few seconds. The label describes your intended trial. It does not control the detector or simulated movement.
4. Open **Test sessions** to export CSV. The source selector filters the session list. In **Settings**, adjust sensitivity or delete all data for the current source. Deletion excludes copies you downloaded. Recording freezes sensitivity and source selection.
5. The test board was a **classic ESP32-D0WD-V3 with 4 MB flash** running CDPR 1.0.3 on COM4. Follow the [receiver setup guide](firmware/esp32-csi/README.md) and [room test protocol](documentation/validation.md). After resetting a flashed board, release the serial port by selecting Simulator and run **Set up CDPR Wi-Fi.cmd** for COM4. Select your receiver's port at 921600 baud in the dashboard.

Keep the laptop and board on the same private LAN. When COM4 is active the laptop sends small UDP packets to the board through the router to generate steady Wi-Fi measurements. Selecting Simulator or stopping the service ends this traffic. A short gap over half a second pauses calibration until the signal window refills. A gap over two seconds or a receiver sequence restart resets calibration.

## How it works

PySerial reads the selected port. A simulator uses the same CSV format. The parser accepts the 25-field, 128-value ESP32 and ESP32-S3 router format. Two potentially invalid complex bins are consistently excluded. The charts show mean magnitude in arbitrary units and the other 62 bins on a relative colour scale. Gaps can leave blank heatmap columns.

NumPy normalizes each frame by mean magnitude, then computes median absolute deviation over a one-second window. The empty-room baseline supplies a robust threshold and noise reference. The detector checks the last five seconds for repeated drops in raw amplitude. During unstable reception, a candidate needs stronger or longer evidence. A brief dip no longer clears an active alert, and a sustained return to quiet rearms the detector. A large noise increase or weak signal-to-noise ratio flags possible interference. A new window must fill before detection resumes. The intensity percentage is a capped score relative to the sensitivity-adjusted baseline. It does not represent a probability. No SciPy installation is required.

See [detector checks](documentation/detector.md) for the decision rules, saved-session comparisons and live test procedure.

A missing baseline or short data gap produces **Uncertain**. After two seconds without valid packets the source shows **Disconnected**. The port is retried on serial errors. A new channel interrupts a recording and selects its own baseline. Restarting the app returns to simulation. Reselect the same port to reuse its channel baseline. Recalibrate if the board, router, port assignment or room layout changes.

## Data handling

The FastAPI process binds only to loopback. Local tabs share one source and recording. React, Plotly, icons and fonts are bundled. Runtime needs no cloud service, microphone, camera or browser permissions. Use only in a room you control with everyone's consent. The local service has no account system. Other programs running on this computer may access it.

- SQLite lives at `%USERPROFILE%\AppData\Local\CDPR\monitor.sqlite3` on Windows, outside this OneDrive project. Set `CDPR_DATA_DIR` before launch to override it.
- Raw serial lines, credentials and MAC addresses are discarded. The graph buffer stays in memory. The latest 100 state changes are displayed. Real events older than seven days are pruned on the next real event for that port. Simulator activity is transient.
- Labelled tests and baselines persist until deleted. A test saves up to about five measurement rows per second, including bin magnitudes, detector state, sensitivity and the largest packet gap since the previous saved sample. Unix timestamps use seconds. The device counter uses microseconds and can wrap. CSV exports are local files. Keep them outside synced folders if needed.
- Closing a tab leaves the service and tests running. Stop recording explicitly. A service interruption marks unfinished tests as interrupted.

## Rebuild or verify

On a fresh Windows setup with Python 3.13 and Node.js, run from this directory in PowerShell. The first install needs internet access.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
npm.cmd --prefix frontend ci --ignore-scripts
npm.cmd --prefix frontend run build
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m tests.browser_check
```

The browser check uses installed Chrome, creates a temporary database, and writes screenshots under `tmp`. For a runtime-only Python install use `requirements.txt`. Source changes in `frontend` need a new build. Run a single server per database.
