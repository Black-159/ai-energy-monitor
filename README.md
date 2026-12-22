# AI Energy Monitor

[![Tests](https://github.com/Black-159/ai-energy-monitor/actions/workflows/tests.yml/badge.svg)](https://github.com/Black-159/ai-energy-monitor/actions/workflows/tests.yml)

**[Türkçe README](README.tr.md)**

An end-to-end IoT system that measures a 12 V DC fan's voltage, current and power, stores the readings, shows them on a live dashboard, and sends a Telegram alert when the fan is braked or stopped.

![Fan current in mA during three brakes and two full stops, with the alarm band and alarm points](docs/fan-experiment.png)

*Recorded run, 8 December 2026: fan current in mA over time. Green is the normal band, orange marks three brakes and two full stops, and red dots show when the rule confirmed an alarm.*

**Stack:** ESP32 · INA219 · MQTT · Python · FastAPI · PostgreSQL (Supabase) · scikit-learn · Chart.js · GitHub Actions

## Highlights

- **Full chain:** from the measurement circuit and ESP32 firmware to the API, database, dashboard and alerts.
- **Two detectors compared on the same data:** a calibrated current-band rule and an Isolation Forest model.
- **Keeps readings through network failures:** they are queued on disk and re-sent in order, and UUIDs prevent duplicates.
- **Tested in CI:** Python tests, a dashboard test, and SQL migrations run against PostgreSQL 16.

## Results

Both detectors were evaluated on 19 labelled events (12 brakes, 7 full stops) and 3,378 normal readings from two sessions with the real fan.

| Detector | Events detected | False alarms | Longest delay |
|---|---|---|---|
| Current-band rule (89.1–122.1 mA, outside for at least 0.75 s) | 18 / 19 | 0 | 5.6 s |
| Isolation Forest | 19 / 19 | 3 | 3.6 s |

**The rule sends the alerts; the model only runs on the dashboard.** The model catches light brakes earlier because it looks at the deviation from the fan's last two minutes, but it also raises false alarms. The one event the rule missed was a light brake that peaked at 121.7 mA, just under the limit.

These are prototype results from a single fan. The model's features were chosen after looking at the first session, so that session is not a fully independent test.

Details: [rule validation](docs/dc_fan_anomaly_report.md) · [model comparison](docs/dc_fan_ml_report.md) (in Turkish)

## What I learned from the hardware

- **Stopping this fan raises its current.** It goes up to about 200 mA instead of dropping, so a "low current means stopped" rule would have failed.
- **A small supply change can look like a fault.** The first model used absolute values and gave 13 false alarms in 31 minutes, because the supply was 11.84 V on one day and 11.77 V on another. Using deviations from recent behaviour cut this to 1–2.
- **A second log saved an experiment.** The subscriber crashed during the first session. The missing readings were recovered from the ESP32 serial log, and all 1,357 readings that were in the database matched it.

## Architecture

```mermaid
flowchart TD
    Fan["12 V fan → INA219 → ESP32"] -->|"MQTT, 1 reading/s"| Broker["MQTT broker"]
    Broker --> Subscriber["Python subscriber + SQLite queue"]
    Subscriber -->|"HTTP POST"| API["FastAPI"]
    API <--> DB["Supabase / PostgreSQL"]
    API --> Panel["Web dashboard (Chart.js)"]
    API --> Worker["Telegram worker"]
    Worker --> Telegram["Telegram"]
```

1. The **ESP32** samples the INA219 every 100 ms and publishes the average of 10 samples each second, with a UUID and a UTC timestamp.
2. The **subscriber** writes each reading to a SQLite queue first, then sends it to the API and retries on network errors, 5xx and 429 responses.
3. **FastAPI** validates readings with Pydantic and ignores a UUID it has already stored.
4. The **Telegram worker** reports when an alarm starts and ends, and when readings stop for 15 seconds and come back.

More: [architecture notes](docs/MIMARI.md) (in Turkish)

## Hardware

| Part | Role |
|---|---|
| ESP32 development board | Reads the sensor, Wi-Fi, MQTT |
| INA219 | Voltage, current and power over I²C |
| 12 V 0.15 A fan | Measured load |
| 12 V 1 A adapter | Fan supply |

| INA219 pin | Connects to |
|---|---|
| VCC / GND | ESP32 3V3 / GND |
| SDA / SCL | ESP32 GPIO 21 / GPIO 22 |
| VIN+ | Adapter +12 V |
| VIN− | Fan + |

Fan −, adapter GND and ESP32 GND share a common ground. Firmware: [`firmware/ina219_mqtt`](firmware/ina219_mqtt/ina219_mqtt.ino).

## Quick start

Developed on Windows with PowerShell and Python 3.13.

```powershell
git clone https://github.com/Black-159/ai-energy-monitor.git
cd ai-energy-monitor
python -m venv .venv
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
Copy-Item .\mqtt\mqtt.env.example .\mqtt\mqtt.env
```

1. Fill in `.env` and `mqtt/mqtt.env`. The [Turkish README](README.tr.md#2-ayar-dosyalarını-oluşturun) lists every value for the fan profile.
2. Run the SQL files in `database/` in numerical order in the Supabase SQL editor.
3. Copy `arduino_secrets.example.h` to `arduino_secrets.h`, add your Wi-Fi details and MQTT topic, and flash the ESP32 from Arduino IDE.
4. Run `.\start.ps1`. The dashboard opens at `http://127.0.0.1:8000/` and the API docs at `/docs`.

**No hardware?** Build a single-file replay of the recorded experiment, which opens offline in a browser:

```powershell
& .\.venv\Scripts\python.exe -m analysis.fan_demo
Start-Process .\runtime\DC-Fan-Sunum.html
```

## Tests

```powershell
& .\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
node .\tests\dashboard_smoke.cjs
```

The tests need no Supabase account, MQTT broker or hardware.

## Limits

- The rule and the model were validated on one fan in two sessions.
- The API has no authentication, so it should not be exposed to the internet.
- The public MQTT broker is for testing only. Real use needs a private broker with TLS and authentication.
- The repository also holds an earlier 230 V AC study. It uses **simulated data only**; no mains voltage was measured.

## Author

**Ali Alperen Çakır**, Electrical-Electronics Engineering, Çukurova University · [LinkedIn](https://linkedin.com/in/alialperencakir159)

## License

[MIT](LICENSE)
