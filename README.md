# Cloud-Connected Smart Agriculture System with Automated Irrigation and Water Safety Management

An ESP32-based IoT prototype for monitoring soil moisture, ambient temperature, humidity and colour sensor readings, controlling irrigation automatically or manually, and demonstrating machine-learning-based crop recommendations through a local web dashboard. Firebase Realtime Database and Telegram provide optional cloud monitoring and pump-state notifications.

**Project scope:** This implementation monitors agricultural conditions and controls irrigation. It does not directly measure water safety, chemical contamination, soil nutrients, pH, water flow or tank level. The crop recommendation model is an experimental demonstration trained on synthetic data, not a validated agricultural decision-support system.

## Key Features

- Real-time soil moisture, temperature, humidity and RGB frequency monitoring.
- Automatic irrigation based on valid dry-soil readings.
- Manual pump ON/OFF controls, independent of soil moisture.
- Continuous pump operation without a fixed run timer or cooldown.
- Local ESP32 dashboard and responsive Python Flask dashboard.
- Live sensor charts, selectable monitoring windows and browser-session CSV export.
- ADC saturation diagnostics and optional verified digital dry/wet fallback.
- Decision Tree crop recommendations with reduced-input models when some sensors are unavailable.
- Firebase Realtime Database integration for the latest device readings.
- Telegram notifications on pump ON/OFF transitions.

## System Architecture

```mermaid
flowchart TD
    A[Soil moisture sensor] --> D[ESP32]
    B[DHT11] --> D
    C[TCS3200 colour sensor] --> D
    D --> E[Relay and water pump]
    D --> F[ESP32 local dashboard]
    D --> G[Firebase Realtime Database]
    D --> H[Telegram bot]
    D --> I[Python Flask dashboard]
    J[Synthetic CSV dataset] --> K[Decision Tree models]
    K --> I
    I -->|Manual and automatic mode commands| D
```

The ESP32 performs irrigation control independently of the Python application. The Flask application reads the ESP32's local HTTP API; it does not retrieve sensor readings from Firebase or execute ML-based pump control.

## Hardware Requirements

| Component | Purpose |
|---|---|
| ESP32 DevKit (30-pin) | Main IoT controller |
| Soil moisture sensor with AO and DO outputs | Soil moisture and dry/wet detection |
| DHT11 | Ambient temperature and humidity |
| TCS3200 / GY-31 colour sensor | RGB frequency measurement |
| 2-channel relay module | Water pump switching; only IN1 is used |
| DC water pump and tube | Irrigation |
| Appropriate DC power supplies | ESP32, relay and pump power |
| Jumper wires | Sensor connections |
| Suitable flyback diode | Protection across the DC pump |

Use a relay module compatible with ESP32 3.3V control signals. Match the water pump's power supply to its actual rated voltage and current.

## Pin Connections

The final tested soil-sensor wiring uses GPIO 35 and GPIO 32. Earlier firmware versions used GPIO 34 and GPIO 25. Ensure that the constants in the sketch match the actual final wiring before uploading.

### Soil Moisture Sensor

| Sensor pin | ESP32 pin |
|---|---|
| VCC | 3V3 |
| GND | GND |
| AO | GPIO 35 |
| DO | GPIO 32 |

### DHT11

| Sensor pin | ESP32 pin |
|---|---|
| VCC | 3V3 |
| DATA | GPIO 4 |
| GND | GND |

A bare DHT11 may require a suitable data pull-up resistor.

### TCS3200 Colour Sensor

| Sensor pin | ESP32 pin |
|---|---|
| VCC | 3V3, if supported by the module |
| GND | GND |
| S0 | GPIO 18 |
| S1 | GPIO 19 |
| S2 | GPIO 21 |
| S3 | GPIO 22 |
| OUT | GPIO 27 |
| OE, if present | GND |
| LED, if present | 3V3 only for a verified active-high LED-control input |

Check the markings on the specific colour sensor module. Duplicate power pins do not require duplicate power connections. Do not connect unidentified pins or a 5V signal directly to an ESP32 GPIO.

### Relay Module and Water Pump

| Relay control pin | ESP32 connection |
|---|---|
| VCC | Rated relay supply (5V for a 5V module) |
| GND | ESP32 control-side GND |
| IN1 | GPIO 26 |
| IN2 | Not connected |

| Relay contact | Connection |
|---|---|
| COM | Pump power-supply positive |
| NO | Pump positive |
| NC | Not connected |
| Pump negative | Pump power-supply negative |

The firmware assumes an active-LOW relay. Verify this with the pump disconnected. For a DC pump, use an appropriately rated flyback diode across its terminals, with the cathode connected to positive.

## Technologies Used

| Layer | Technology |
|---|---|
| Embedded firmware | ESP32, Arduino C/C++ |
| Sensor interface | GPIO, ADC, DHT11, pulse-frequency measurement |
| Local communication | Wi-Fi, HTTP, JSON |
| Cloud | Firebase Realtime Database and Firebase Authentication |
| Notifications | Telegram Bot API |
| Backend | Python, Flask, Requests |
| Machine learning | Scikit-learn DecisionTreeClassifier |
| Frontend | HTML, CSS, JavaScript and Canvas |
| Dataset | CSV |

## Project Structure

The expected layout, based on the existing firmware and Python application, is:

```text
SmartAgriculture/
├── SmartAgriculture/
│   ├── SmartAgriculture.ino
│   └── roots.h
├── app.py
├── demo_data.csv
├── requirements.txt
├── firebase.rules.json
├── README.md
└── .gitignore
```

Keep `roots.h` beside the Arduino sketch. It must contain the trusted CA certificate strings used by the firmware. Keep `demo_data.csv` beside `app.py`.

## Software Requirements

- Arduino IDE with the ESP32 board package installed.
- Python 3.10 (used in the project setup).
- A Wi-Fi network accessible by the ESP32 and the dashboard computer, or the ESP32's own hotspot.
- Arduino libraries: DHT sensor library by Adafruit, Adafruit Unified Sensor and ArduinoJson 7.
- Python dependencies listed in `requirements.txt`:
  - Flask
  - Requests
  - scikit-learn
- Optional: Firebase project and Telegram bot for remote integrations.

## Installation and Setup

### 1. ESP32 Firmware

1. Open `SmartAgriculture/SmartAgriculture.ino` in Arduino IDE.
2. Install the required board package and libraries from Boards Manager and Library Manager.
3. Select **ESP32 Dev Module** and the appropriate COM port.
4. Confirm that the sketch contains the final soil sensor pin configuration:

   ```cpp
   constexpr int SOIL_AO=35, SOIL_DO=32, DHT_PIN=4;
   ```

5. Configure the Wi-Fi credentials, control key and optional cloud credentials.
6. Keep the pump power disconnected during initial sensor and relay testing.
7. Compile and upload the sketch.
8. Open Serial Monitor at **115200 baud** and note the displayed dashboard IP address.

### 2. Soil Moisture Calibration

The example constants in the firmware are not universally accurate. Take stable raw measurements from the actual probe in dry and wet soil, then update the sketch:

```cpp
constexpr int DRY = 3200; // Replace with measured dry ADC value
constexpr int WET = 1300; // Replace with measured wet ADC value
```

The firmware maps the raw readings to a relative 0–100% moisture scale. Use two distinct, representative calibration values; the resulting percentage is not a laboratory volumetric water-content measurement.

An ADC value near 4095 is flagged as saturation. Do not override invalid sensor readings to force automatic pumping.

The optional digital fallback is disabled by default:

```cpp
constexpr bool ALLOW_DIGITAL_FALLBACK = false;
constexpr int DO_DRY_LEVEL = HIGH;
```

Enable fallback only after verifying that the digital output reliably distinguishes dry and wet soil. Reverse the dry-level setting if the actual sensor uses the opposite polarity. Digital fallback provides a condition, not a measured moisture percentage.

### 3. Python Dashboard

Open the outer project folder in a terminal. The following commands are for Windows PowerShell:

```powershell
py -3.10 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Set the ESP32 address printed in Serial Monitor and the same private control key used in the Arduino sketch:

```powershell
$env:ESP_URL="http://192.168.4.1"
$env:CONTROL_KEY="YOUR_PRIVATE_CONTROL_KEY"
python app.py
```

The example address is the ESP32 hotspot address. If the ESP32 and laptop are connected to another Wi-Fi network, replace it with the actual ESP32 LAN address.

Open the Python dashboard at:

```text
http://localhost:5000
```

The dashboard automatically trains the models when `app.py` starts. To stop Flask, press `Ctrl+C`.

The ESP32 hotspot is named `AgriExpo`; its password is configured in the sketch. Change the example password before use.

## Configuration

### ESP32 Firmware Configuration

| Variable | Purpose |
|---|---|
| `SSID` | Wi-Fi network name |
| `PASS` | Wi-Fi password |
| `DB` | Firebase Realtime Database URL, without a trailing slash |
| `API_KEY` | Firebase Web API key |
| `EMAIL` | Dedicated Firebase Authentication device account |
| `PASSWORD` | Firebase device account password |
| `BOT` | Telegram bot token |
| `CHAT` | Telegram chat ID |
| `CONTROL_KEY` | Shared secret for pump-control requests |
| `AP_PASSWORD` | ESP32 hotspot password |
| `GOOGLE_CA` | Trusted Google/Firebase CA certificate bundle in `roots.h` |
| `TELEGRAM_CA` | Trusted Telegram CA certificate bundle in `roots.h` |
| `DRY`, `WET` | Calibrated raw soil ADC values |
| `DRY_THRESHOLD` | Automatic irrigation threshold, default 30% |
| `WET_THRESHOLD` | Wet-soil display threshold, default 55% |

### Python Environment Variables

| Variable | Default | Description |
|---|---|---|
| `ESP_URL` | `http://192.168.4.1` | Base address of ESP32 HTTP server |
| `CONTROL_KEY` | Empty | Must match the firmware key to authorize control |

## Usage

### Automatic Irrigation

| Soil condition | Default rule | Pump action |
|---|---|---|
| Dry | Moisture below 30% | ON continuously while the dry indication is valid |
| Moderate | Moisture from 30% to below 55% | OFF |
| Wet | Moisture at or above 55% | OFF |
| Invalid or stale reading | No reliable dry indication | OFF, unless a verified digital fallback supplies a dry indication |

The wet threshold is a display classification; irrigation stops when the moisture is no longer below the dry threshold.

### Manual Irrigation

1. Select **Manual mode** in the dashboard.
2. Press **Pump ON** to activate the relay.
3. Press **Pump OFF** to stop the pump.

Manual mode does not automatically start or stop the pump based on soil moisture. Pump OFF also selects Manual mode, preventing an immediate automatic restart. Selecting automatic mode restores sensor-based control.

**Safety:** Manual operation bypasses soil sensor faults and has no fixed timeout. A network failure can prevent a remote OFF command. Supervise irrigation and keep a physical pump power-disconnect option available. Disconnect pump power when making wiring changes.

### Local API Endpoints

| Service | Method | Endpoint | Purpose |
|---|---|---|---|
| ESP32 | GET | `/` | Device dashboard |
| ESP32 | GET | `/data` | Sensor and controller JSON |
| ESP32 | POST | `/control?mode=on` | Control command with `X-Control-Key` header |
| Flask | GET | `/` | Full monitoring and ML dashboard |
| Flask | GET | `/api` | Live data and experimental crop prediction |
| Flask | POST | `/control` | JSON control command forwarded to ESP32 |

Valid control commands are `auto`, `manual`, `on` and `off`. Select Manual mode before issuing an ON command.

To inspect the live ESP32 data from PowerShell:

```powershell
Invoke-RestMethod "http://192.168.4.1/data"
```

To inspect the Python prediction API while Flask is running:

```powershell
Invoke-RestMethod "http://localhost:5000/api"
```

## Machine Learning

The application trains four Decision Tree classifiers using the existing synthetic dataset. The original project dataset contains 800 generated examples and four illustrative crop classes: maize, rice, millet and groundnut.

The dataset requires these CSV columns:

```csv
moisture,temperature,humidity,red_ratio,green_ratio,crop
```

| Model | Input features |
|---|---|
| Full | Moisture, temperature, humidity, red ratio, green ratio |
| Climate + colour | Temperature, humidity, red ratio, green ratio |
| Soil + climate | Moisture, temperature, humidity |
| Climate only | Temperature, humidity |

The application selects a model using available, valid inputs. If moisture is unavailable, a reduced-input model is used instead of generating a fake sensor value. Temperature and humidity are required for every model. RGB ratios are calculated from measured colour frequencies.

The ML model provides an experimental crop suggestion; it does not control irrigation. No field-validated accuracy or agronomic suitability claim is made.

## Firebase Integration (Optional)

1. Create a Firebase project and Realtime Database.
2. Enable Email/Password authentication.
3. Create a dedicated device account and copy its UID.
4. Configure the database URL, Web API key and device credentials in the sketch.
5. Replace the device UID placeholder in `firebase.rules.json`, if supplied, and publish the rules. Use restrictive authentication rules rather than public read/write access.
6. Provide the verified Google/Firebase trusted root certificates in `roots.h`.

The ESP32 writes the latest readings to:

```text
/agriculture/current
```

The firmware uploads the current snapshot approximately every five seconds when authentication, internet connectivity and uploads are successful. It does not maintain historical cloud logs or upload the Python crop prediction.

## Telegram Integration (Optional)

1. Create a bot using BotFather.
2. Obtain the bot token and start a chat with the bot.
3. Obtain the corresponding chat ID.
4. Enter the token and chat ID in the firmware.
5. Provide the appropriate verified Telegram root certificate bundle in `roots.h`.

The firmware sends notifications only when the relay changes state between ON and OFF. Transition events are queued in memory; notifications can be delayed or missed if the connection is unavailable or the device restarts.

Firebase and Telegram require internet connectivity, valid certificates and a synchronized device clock.

## Demo and Screenshots

- Dashboard screenshot: **[Add screenshot of the working monitoring dashboard]**
- Manual/automatic irrigation demonstration: **[Add project demo video link]**
- Firebase and Telegram demonstration: **[Add screenshots with credentials removed]**

## Testing

Test each subsystem before connecting the pump:

- Confirm that dry and wet soil produce distinct ADC readings and that the calibration makes sense.
- Confirm DHT11 temperature and humidity readings.
- Verify that TCS3200 red, green and blue frequencies respond to colour changes.
- Test relay operation with the pump power disconnected.
- Check that Manual mode does not start the pump automatically and that ON/OFF controls work.
- Verify automatic irrigation with valid dry and non-dry readings.
- Verify that invalid or stale soil readings block automatic irrigation unless the verified digital fallback is active.
- Test the ESP32 `/data` endpoint, Flask `/api` endpoint and crop recommendation.
- Check Firebase updates and Telegram pump-transition alerts if those services are configured.

The Arduino firmware must be compiled for the actual ESP32 board package and tested on hardware. A relay ON state does not independently confirm physical water flow.

## Deployment and Security

This project is intended for a supervised local-network demonstration. The Flask application is bound to loopback (`127.0.0.1:5000`) and uses Flask's development server. It is not a production remote-control service.

Cloud credentials are optional; leave the relevant settings empty if testing locally. Keep actual credentials out of GitHub:

- Replace Wi-Fi passwords, Firebase account credentials, Telegram tokens and control keys with placeholders before committing.
- Keep trusted CA certificates current; do not disable HTTPS verification.
- Use restrictive Firebase rules.
- Exclude the Python virtual environment, cached files, private configuration files and exported sensor data as appropriate.
- Rotate or revoke any secrets previously exposed in chat, screenshots or repository history.

A suggested `.gitignore` for local development is:

```gitignore
.venv/
venv/
__pycache__/
*.pyc
.env
secrets.h
agriculture_readings.csv
```

A `.gitignore` file cannot remove credentials already embedded in a tracked Arduino sketch or previously committed to Git history. Inspect the actual files before publishing.

## Contributing

Contributions are welcome through issues and pull requests. Describe the hardware or software change, include reproduction steps and test results, and do not include private credentials or unverified accuracy claims.

## License

**[Add the chosen license and LICENSE file before publication.]**

## Contact and Support

For questions, bug reports or feature suggestions, use the repository's GitHub Issues page.

**Maintainer:** [Add maintainer name or GitHub profile]
