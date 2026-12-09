\# ColdGuard — Tamper-Evident Cold-Chain IoT Monitoring



\*\*ColdGuard\*\* is an end-to-end IoT monitoring system for pharmaceutical distributors and cold-chain carriers transporting temperature-sensitive cargo (vaccines, insulin, biologics) that must remain strictly between \*\*2 °C and 8 °C\*\* under EU Good Distribution Practice (GDP) rules.



It combines continuous environmental sensing, automated `IF–FOR–THEN` alerting with false-alarm suppression, low-power reporting trade-offs, and a \*\*SHA-256 hash chain\*\* to detect post-hoc data tampering.



\---



\## 1. Hardware



\### Top-Level Architecture Diagram



```mermaid

flowchart LR

&#x20;   subgraph Node\["Sparrow IoT Node (Inside Thermal Container)"]

&#x20;       MCU\["Wireless SoC<br/>(WiFi / BLE / Zigbee / Thread)"]

&#x20;       ENV\["Temp / Humidity /<br/>Pressure / Gas Sensors"]

&#x20;       OPT\["Ambient Light Sensor (lux)"]

&#x20;       IMU\["Accelerometer (g)<br/>Shock \& Fall Events"]

&#x20;       MIC\["Sound Level Sensor (dB)<br/>Local-only, no audio stored"]

&#x20;       UI\["OLED Screen + RGB LED +<br/>Event Marker Button"]

&#x20;       BAT\["LiPo Battery<br/>(1000 mAh)"]



&#x20;       ENV -- "I2C" --> MCU

&#x20;       OPT -- "I2C" --> MCU

&#x20;       IMU -- "I2C / INT" --> MCU

&#x20;       MIC -- "ADC / I2S" --> MCU

&#x20;       MCU -- "GPIO / I2C" --> UI

&#x20;       BAT -- "3.3V Regulated" --> MCU

&#x20;   end



&#x20;   subgraph Edge\["Local Network \& Platform (Raspberry Pi)"]

&#x20;       WIFI\["Local WiFi AP<br/>(SparrowLab)"]

&#x20;       MQTT\["MQTT Broker<br/>(sparrow/ID/telemetry)"]

&#x20;       APP\["Rule Engine +<br/>SHA-256 Hash Chain +<br/>Web Dashboard"]

&#x20;       WIFI --> MQTT --> APP

&#x20;   end



&#x20;   MCU -- "MQTT Telemetry (5s-15m)<br/>+ Instant Events (<1s)" --> WIFI

```



!\[Top-Level Hardware Schematic](docs/schematics/top\_level\_schematic.png)



\### Bill of Materials (BOM)



\#### A. Lab Prototype BOM

| # | Component | Qty | Role / Function | Approx. Unit Cost (€) |

| :-: | :--- | :-: | :--- | :-: |

| 1 | \*\*Sparrow Sensor Node\*\* (WiFi/BLE/Zigbee/Thread MCU, Temp/RH/Pressure/Gas/Light/IMU/Mic, OLED, RGB LED, Button) | 1 | Sensing, local LED status, MQTT publishing | 45.00 |

| 2 | \*\*LiPo Battery Pack (3.7 V, 1000 mAh)\*\* | 1 | Portable power inside thermal container | 5.00 |

| 3 | \*\*Raspberry Pi (Local Server \& WiFi AP)\*\* | 1 | Hosts `SparrowLab` WiFi, MQTT broker, rule engine, hash chain, dashboard | 60.00 |

| 4 | \*\*MicroSD Card (32 GB)\*\* | 1 | OS, telemetry storage, CSV logging | 8.00 |

| 5 | \*\*USB-C 5V/3A Power Supply\*\* | 1 | Powers local Raspberry Pi server | 10.00 |

| 6 | \*\*Insulated Test Enclosure\*\* | 1 | Simulates dark sealed vaccine box | 12.00 |

| | \*\*Total Prototype Cost\*\* | | | \*\*€140.00\*\* |



\#### B. Production Target BOM (Per Field Container Node)

| # | Component | Qty | Role / Function | Approx. Unit Cost (€) |

| :-: | :--- | :-: | :--- | :-: |

| 1 | \*\*NB-IoT / LTE-M Cellular MCU Module\*\* | 1 | Nationwide transit connectivity with deep-sleep support | 18.00 |

| 2 | \*\*Calibrated Temp/RH Sensor (±0.2 °C)\*\* | 1 | EU GDP legal compliance accuracy | 6.00 |

| 3 | \*\*Ambient Light + 3-Axis Accelerometer\*\* | 1 | Instant lid-open and shock/drop interrupts | 4.00 |

| 4 | \*\*Hardware Secure Element Chip\*\* | 1 | Digitally signs readings on-device | 2.50 |

| 5 | \*\*Primary Lithium Battery (3.6 V, 2400 mAh)\*\* | 1 | 12+ month life at 15-min deep-sleep interval | 6.50 |

| 6 | \*\*IP65 Tamper-Evident Enclosure + Mount\*\* | 1 | Mounts node to inner wall away from ice packs | 8.00 |

| | \*\*Target Unit Hardware Cost\*\* | | | \*\*€45.00\*\* |



\---



\## 2. Software



\### Code Organization

| Path | Responsibility |

| :--- | :--- |

| `src/dashboard.py` | Local Flask web dashboard supporting live Sparrow MQTT telemetry and offline simulator mode, HTML5 Canvas charts, `IF–FOR–THEN` rule evaluation, SHA-256 block sealing, and CSV export. |

| `src/mqtt\_rule\_engine.py` | Standalone MQTT subscriber (`sparrow/+/telemetry`) evaluating stateful `IF–FOR–THEN` hold timers to suppress false alarms. |

| `src/hash\_chain\_verifier.py` | CLI utility that builds a linked SHA-256 block chain from `data/sparrow\_export.csv` and verifies integrity against tampering. |

| `firmware/telemetry\_schema.json` | JSON payload specification for periodic telemetry and instant hardware events. |

| `data/sparrow\_export.csv` | Exported 120-row experiment dataset used for validation and plotting. |



\### Running Locally

```bash

python -m venv .venv

.\\.venv\\Scripts\\python.exe -m pip install -r src/requirements.txt



\# Launch live dashboard (offline simulator mode)

.\\.venv\\Scripts\\python.exe src/dashboard.py



\# Or connect to SparrowLab Raspberry Pi MQTT broker

.\\.venv\\Scripts\\python.exe src/dashboard.py --mqtt --broker 192.168.4.1



\# Verify exported CSV integrity via CLI

.\\.venv\\Scripts\\python.exe src/hash\_chain\_verifier.py data/sparrow\_export.csv

```



\---



\## 3. Testing and Results



| Test ID | Objective Verified | Observed Result | Status |

| :---: | :--- | :--- | :---: |

| \*\*T1\*\* | \*\*Lid-Open \& Thermal Lag Detection\*\* | Baseline held at `5.0 °C`, `46.0% RH`, `<3 lux`. Upon lid opening (`14:00:47Z`), light spiked immediately to `320.0 lux` (peak `325.8 lux`), humidity jumped `+36.0%` to `82.0% RH` in `17 s`, and temperature rose `+9.0 °C` (crossing `8 °C` at `+11 s`, peaking at `14.0 °C` at `+31 s`). | PASS |

| \*\*T2\*\* | \*\*False-Alarm Suppression (`FOR` Timer)\*\* | `Lid Left Open` fired \*\*YELLOW\*\* after sustained light breach; `Warm Excursion` fired \*\*RED\*\* after sustained `>8 °C` breach; both cleared automatically back to \*\*GREEN\*\* after lid closure. | PASS |

| \*\*T3\*\* | \*\*Low-Power Interval vs. Instant Events\*\* | Switching telemetry interval to low-power mode preserved immediate `<1 s` delivery of the `fall` shock event (`14:01:44Z`, orange marker). | PASS |

| \*\*T4\*\* | \*\*Battery Life \& TCO Modeling\*\* | NB-IoT deep sleep at 15-min interval yields \~6-month life on 1000 mAh (2 depot swaps/yr × €15 × 50 containers = \*\*€1,500/customer/year\*\*). | PASS |

| \*\*T5\*\* | \*\*Tamper Detection (SHA-256 Chain)\*\* | Modifying a single reading in \*\*Block 0\*\* broke the hash chain immediately (`ALERT: Tampered reading inside Block 0`). | PASS |



\### Evidence Charts



\*\*Lid-Open, Recovery \& Drop Event Test:\*\*

!\[Lid-Open Experiment Chart](docs/charts/experiment\_lid\_open.png)



\*\*SHA-256 Tamper Detection Test:\*\*

!\[Hash Chain Tamper Alert](docs/charts/hash\_chain\_tamper.png)



\---



\## 4. Filmed Demo

\* \*\*Demo Video:\*\* \[Watch the 90-second ColdGuard Demo](PASTE\_YOUR\_YOUTUBE\_UNLISTED\_LINK\_HERE)

\* \*\*Covered in video:\*\* Live dashboard baseline, lid-open breach \& LED color transitions (`GREEN → YELLOW → RED → GREEN`), low-power drop event, and SHA-256 tamper detection on Block 0.



\---



\## Team

\* \[Your Name]

\* \[Teammate 2 Name]

\* \[Teammate 3 Name]

