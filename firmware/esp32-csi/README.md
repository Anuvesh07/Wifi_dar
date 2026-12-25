# CDPR Wi-Fi sensing firmware 1.0.3

**Target** — classic ESP32, 4 MB SPI flash, DIO at 40 MHz. The connected receiver on COM4 was identified twice as an ESP32-D0WD-V3 revision 3.1 through a CP2102 bridge. Do not use this image on an ESP32-S3.

## Start a sensing session

The release ZIP includes the Windows setup helper and standalone checker. Extract it and run `python -m pip install -r requirements.txt` from the extracted folder with Python 3.13 if dependencies are missing. Use that folder for the helper and checker commands below. The dashboard, room trial document and rebuild tools are in the full project only.

1. Keep the board connected to its USB-to-UART cable. Use a 2.4 GHz personal Wi-Fi network you control. Keep the laptop and ESP32 on the same private LAN with direct client communication enabled. Obtain consent from everyone taking part.
2. If the dashboard is already reading COM4, switch it to **Simulator** first. Only one program can hold the port. Close any other serial monitor.
3. Open **Set up CDPR Wi-Fi.cmd** from the CDPR project folder. For a different Windows port, run `python -m backend.setup_wifi --port COM7` from the project root with the actual port. The helper waits for the CDPR banner before prompting. Type the network name and masked passphrase in the local terminal. Only use this with your own verified board. The banner is a compatibility check, not cryptographic authentication.
4. Wait for a valid CSI reading. The helper releases the port. Open **Start CDPR.cmd** if needed. At [the local dashboard](http://127.0.0.1:8765/), choose **Simulated data**, select **COM4**, set **921600** and click **Apply source**. Verify that packet count increases and the source is COM4.
5. Place the board and router on opposite sides of the area and leave both fixed. Calibrate for five empty minutes. A new link should report **Uncertain** until a baseline is saved. Use the [room trial protocol](../../documentation/validation.md) to evaluate motion accuracy. No motion does not establish an empty room.

Wi-Fi settings are held in volatile memory and are cleared by reset or power loss. The USB transfer is hex-encoded and unencrypted. No network name or password is embedded in the build or written to the CDPR database. Repeat setup after a reset. There is no need to reflash for a new network.

## Laptop-assisted sensing

Gateway replies alone gave too few usable CSI frames on the tested router. The dashboard automatically sends a fixed 512-byte UDP test packet about 30 times per second to the board on port 50099. The receiver measures the real wireless signal as the router forwards those packets. This needs no internet service. The helper obtains the target from the active CDPR USB connection and requires a private address on a directly connected IPv4 subnet. It excludes the local machine and network and broadcast addresses, and uses a TTL of one. It stops on source change, link loss, loss of status messages or service shutdown. Closing just the browser tab leaves the backend running. Switch to Simulator or stop the service to stop the laptop traffic. Unplug the board to stop its gateway pings too.

Mode 0 is the tested default. If the packet rate drops, check that both devices are still on the same LAN and that the network allows client-to-client communication. Use the current CDPR client with psutil installed. Older clients only listen for frames and may show long gaps.

## Receiver behavior and diagnostics

This implementation follows the router-ping method in Espressif’s [csi_recv_router](https://github.com/espressif/esp-csi/tree/master/examples/get-started/csi_recv_router) and [ESP32 CSI documentation](https://docs.espressif.com/projects/esp-idf/en/release-v5.5/esp32/api-guides/wifi.html#wi-fi-channel-state-information). It uses ESP-IDF v5.5.7 directly. The station requests one gateway reply every 50 ms, with a 100 ms timeout. The 20 requests/s setting is a target. Frame rate depends on gateway replies, other access point traffic and the serial link.

Wi-Fi aggregation is disabled for individual CSI measurements. Every two seconds the receiver sends CDPR_STATS with cumulative gateway replies, ping timeouts, matching link frames, short CSI buffers, receive errors and queue drops. The diagnostic tool reports differences between the first and last complete status messages. The dashboard ignores these diagnostic rows.

CDPR_LINK counts all callbacks, station-addressed frames and frames matching the connected BSSID. The radio uses station mode by default. It accepts only unicast measurements addressed to this station, keeps the leading 128-byte LLTF measurement, queues a copy of CSI and selected metadata and returns immediately. A separate task serializes the 25-column CSV. A constant placeholder replaces the source MAC. The app never forwards payloads. UART0 operates at 921600 baud, 8N1 once the application starts. The initial ROM boot text uses the default console speed. The first four CSI bytes can be invalid. The dashboard consistently excludes those two bins.

| Observation | Action |
| --- | --- |
| CDPR_READY_V1 repeats | Enter network settings using the local helper. |
| CDPR_BAD_CONFIG | Check the 1–32 byte SSID and 8–63 byte personal passphrase. |
| CDPR_JOIN_FAILED | Confirm 2.4 GHz availability, WPA2 personal compatibility and the password. Retry local setup. |
| CDPR_CONNECTED but no valid CSI | Verify gateway ping responses, UART speed, cable and power. |
| CDPR_LINK_LOST | The receiver retries association. If it returns to the setup banner, rerun setup. |
| Port busy | Release COM4 in the dashboard, serial monitor or setup tool. |

For a standalone live check, release COM4 in the dashboard and run `python -m backend.check_receiver --assist --port COM4 --seconds 30` from the project root. It records aggregate counts in the terminal only. Its smoke check requires at least eight valid packets per second on average, no lost sequence numbers, queue drops, parse errors or counter restarts and gaps below half a second. Full room acceptance requires separate physical tests.

## Rebuild and verify

On this laptop the private SDK, build environment, tool downloads and output folder are under `%LOCALAPPDATA%\CDPR\esp`. Run these commands from the CDPR root in PowerShell.

```powershell
python .\firmware\esp32-csi\build.py
python .\firmware\esp32-csi\package_build.py "$env:LOCALAPPDATA\CDPR\esp\build-esp32" .\output\cdpr-esp32-1.0.3.zip
python -m pytest -q
```

On another machine, use an [ESP-IDF environment](https://docs.espressif.com/projects/esp-idf/en/release-v5.5/esp32/get-started/) at v5.5.7. From this directory select `idf.py set-target esp32` and run `idf.py build`. A locally generated sdkconfig takes precedence over defaults. Confirm the classic ESP32 target, CSI enabled, 4 MB DIO flash and Wi-Fi NVS disabled.

## Image layout

The ZIP contains three separate images and a SHA-256 manifest. New packages include the project license, third-party notices and supporting license files. The manifest covers these files too. Use each file at its own address. The application image alone is insufficient for initial installation.

| Region | Address | File |
| --- | --- | --- |
| Bootloader | 0x1000 | bootloader/bootloader.bin |
| Partition table | 0x8000 | partition_table/partition-table.bin |
| Factory application | 0x10000 | cdpr_csi.bin |

Flashing replaces firmware. Keep any verified full flash backup and its SHA-256 sidecar private, outside the project. Check the chip and board security configuration before any future installation. The original backup is specific to this board. For recovery only, a verified 4 MB raw image starts at offset 0x0. Never install a backup from a different board.



## Optional receiver profiles

Use the checker with `--profile N` while the dashboard is disconnected from COM4. Mode 0 is the power-on default with 512-byte pings and full training field acquisition. Mode 1 tries 1-byte pings and LLTF only. Mode 3 tries 802.11b/g and mode 4 allows HT40. Modes 2 and 5 enable the ESP-IDF promiscuous receive setting for data frames at HT20 or HT40 respectively. Use those only on your own network. The firmware registers no raw packet handler. It discards CSI unless the destination matches the board, and does not export packet payloads or network identifiers in CSI records.

A profile switch reconnects Wi-Fi with in-memory settings. The board reports the current profile every two seconds. Resetting restores mode 0. A local USB request for CDPR_SELF returns the board's IPv4 address for targeted troubleshooting. The dashboard, Wi-Fi helper and assisted checker use this local address in memory for the link test.
