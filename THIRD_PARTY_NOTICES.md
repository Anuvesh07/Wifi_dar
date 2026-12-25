# Third-party notices for WiFi_DAR

The [Apache License 2.0](LICENSE) covers original WiFi_DAR (CDPR) code. Third-party software, fonts and icons retain their own licenses. This inventory covers the pinned project dependencies and selected components of the tested firmware build.

## Dashboard

The dashboard bundles JavaScript and two local fonts. The [dashboard license file](documentation/licenses/dashboard.txt) includes the copyright and permission notices supplied with the packages, including both SIL Open Font License texts. Keep those notices, the GSAP terms and the embedded license comments with redistributed builds.

| Component | Version | Terms |
| --- | --- | --- |
| React and React DOM | 18.3.1 | MIT |
| Scheduler | 0.23.2 | MIT |
| Plotly.js Cartesian (`plotly.js-cartesian-dist-min`) | 3.1.0 | MIT. The distribution includes additional library notices. |
| Lucide React | 0.468.0 | ISC, with Feather portions under MIT |
| Geist (`@fontsource-variable/geist`) | 6.0.0 | SIL Open Font License 1.1 |
| IBM Plex Mono (`@fontsource/ibm-plex-mono`) | 5.2.6 | SIL Open Font License 1.1. Reserved font name “Plex”. |
| GSAP, including ScrollTrigger | 3.15.1 | [GSAP Standard License](https://gsap.com/standard-license/) |
| `@gsap/react` | 2.1.2 | [GSAP Standard License](https://gsap.com/standard-license/), subject to the package notice |
| loose-envify and js-tokens | 1.4.0 and 4.0.0 | MIT |
| esbuild and its platform package | 0.25.10 | MIT, build tool |

GSAP and its React integration are copyright GreenSock. Their license includes restrictions on competing visual animation tools. The project's Apache grant does not extend to GSAP.

## Python packages

The monitor installs these dependencies separately. Each version links to its release page. Retain the license files from the exact distributions you ship, especially for binary wheels that bundle native libraries.

| Package | License | Use |
| --- | --- | --- |
| [FastAPI 0.115.6](https://pypi.org/project/fastapi/0.115.6/) | MIT | Local API |
| [Uvicorn 0.32.1](https://pypi.org/project/uvicorn/0.32.1/) | BSD-3-Clause | Local server |
| [websockets 15.0.1](https://pypi.org/project/websockets/15.0.1/) | BSD-3-Clause | Live updates |
| [pySerial 3.5](https://pypi.org/project/pyserial/3.5/) | [BSD-3-Clause](https://github.com/pyserial/pyserial/blob/v3.5/LICENSE.txt) | Serial connection |
| [NumPy 2.4.2](https://pypi.org/project/numpy/2.4.2/) | BSD-3-Clause plus bundled component licenses | Signal processing |
| [psutil 7.2.2](https://pypi.org/project/psutil/7.2.2/) | BSD-3-Clause | Network interfaces |
| [HTTPX 0.28.1](https://pypi.org/project/httpx/0.28.1/) | BSD-3-Clause | API tests |
| [pytest 9.1.1](https://pypi.org/project/pytest/9.1.1/) | MIT | Test runner |
| [Playwright 1.58.0](https://pypi.org/project/playwright/1.58.0/) | Apache-2.0 | Browser tests |

## ESP32 receiver

The CDPR 1.0.3 receiver uses [ESP-IDF v5.5.7](https://github.com/espressif/esp-idf/tree/v5.5.7). Espressif Systems licenses its original SDK code under [Apache-2.0](https://github.com/espressif/esp-idf/blob/v5.5.7/LICENSE). The receiver follows the router-ping approach in Espressif’s [ESP-CSI example](https://github.com/espressif/esp-csi/tree/master/examples/get-started/csi_recv_router). The receiver builds directly against ESP-IDF.

The [firmware notices](documentation/licenses/esp-idf.txt) include FreeRTOS, lwIP, wpa_supplicant and Newlib notices from the tested SDK. Mbed TLS is used under its Apache-2.0 option. See [Espressif’s component inventory](https://github.com/espressif/esp-idf/blob/v5.5.7/docs/en/COPYRIGHT.rst) for other components and applicable file-level terms.

## Updating a distribution

Check the dependency manifests, generated bundles and firmware configuration whenever versions change. A particular wheel, browser, SDK component or toolchain may carry additional terms. Preserve applicable upstream notices and include the license files for the components actually distributed.
