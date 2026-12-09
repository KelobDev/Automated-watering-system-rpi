# Automated Plant Watering System (Raspberry Pi HAT)

Autonomous plant monitoring and watering system powered by a **Raspberry Pi 4B** and a **custom-designed HAT PCB**. The system continuously tracks soil moisture, ambient temperature, and water reservoir levels to safely automate irrigation while protecting soil probes against galvanic corrosion.

![Project Banner](docs/hero-image.jpg)

---

## Key Features
- **Custom Raspberry Pi HAT:** Dedicated PCB designed in KiCad integrating analog signal conditioning, hardware comparators, sensor headers, and relay control without messy breadboard wiring.
- **Anti-Corrosion Pulsed Sensing:** Uses a PNP high-side switch (`BC556`) to power the soil probe only for brief millisecond pulses during measurements, preventing electrolysis and electrode degradation.
- **Dual-Path Dryness Detection:** Combines high-precision 16-bit software readings (`ADS1115`) with an independent hardware comparator (`LM311P` + LED alert) as a fail-safe backup.
- **Safe Irrigation & Hysteresis Control:** Triggers watering below a `30%` moisture threshold with a `50%` hysteresis reset, a `24-hour` watering cooldown to prevent overwatering, and a float-switch interlock to protect the pump from dry-running.
- **Real-Time UI & Data Logging:** Displays live temperature, soil moisture, and tank status on a `128x32` I2C OLED screen while logging timestamped telemetry to `.csv` and `.txt` files.

---

## Hardware & Custom HAT Architecture

The custom HAT bridges the Raspberry Pi 40-pin GPIO header with analog sensing circuitry and 5V actuators:

- **Controller:** Raspberry Pi 4B
- **Soil Moisture Sensing & Conditioning:**
  - Custom resistive soil probe connected in a voltage divider configuration (`2x 56 kΩ`) with a passive RC low-pass filter (`100 nF`) to suppress ground noise.
  - **High-Side Switch:** `BC556` PNP transistor controlled via GPIO (`D25`) for pulsed probe excitation.
  - **Analog-to-Digital Converter:** 16-bit `ADS1115` (`I2C`) for high-resolution moisture acquisition.
  - **Hardware Comparator:** `LM311P` open-collector comparator with a `500 kΩ` potentiometer (`RV1`) driving a hardware dry-soil warning LED.
- **Environmental & Tank Sensors:**
  - `DHT11` digital ambient temperature sensor (`GPIO 4`).
  - Float water-level switch (`GPIO 23`) with dual status LEDs (`OK` / `Low Water`).
- **Actuators & Display:**
  - `5V DC` submersible water pump driven via an isolated relay module (`GPIO 17`).
  - `0.91"` OLED display (`SSD1306`, `128x32`, `I2C`).

![Custom HAT Schematic & 3D Render](docs/hat-3d-render.png)

---

## Software Stack & Firmware Logic
- **Language:** Python 3
- **Libraries:** `adafruit-circuitpython-ads1x15`, `adafruit-circuitpython-ssd1306`, `adafruit-circuitpython-dht`, `adafruit-blinka` (`board`, `busio`, `digitalio`)
- **Deployment:** Configured to run continuously as a background `systemd` service on Raspberry Pi OS.

### Signal Processing & Fault Tolerance
- **Trimmed Mean Filtering (`GetStableData`):** Powers the probe for `100 ms` to stabilize the RC filter, captures `10` consecutive ADC samples at `50 ms` intervals, discards the `2` lowest and `2` highest outliers, and averages the remaining `6` samples.
- **Sensor Fault Resilience:** Wrapped `DHT11` reads in exception handling (`try-except`) so transient single-wire communication drops retain the last valid temperature reading without interrupting soil monitoring.

---

## Field Validation & Test Results
The system was validated during a continuous **71.5-hour real-world test** (`4,230` logged records at 1-minute intervals):
- Successfully captured moisture absorption, gradual evapotranspiration, and diurnal ambient temperature cycles (`13.8°C` night low to `21.6°C` daytime high).
- Verified instant `OK` → `ALERT` state transitions when soil dried out or mechanical contact decreased due to topsoil shrinkage.

![Field Test Results](docs/moisture-chart.png)

---

## Repository Structure

    ├── firmware/       # Python control scripts (ogrodnik.py) and systemd service config
    ├── hardware/       # KiCad schematic, PCB layout files, BOM, and Gerbers
    └── docs/           # Project photos, 3D PCB renders, and field test charts

---

## Getting Started

### Prerequisites
- Raspberry Pi 4B running Raspberry Pi OS (with `I2C` enabled via `raspi-config`)
- Custom HAT mounted on the 40-pin GPIO header
- `5V DC` (`3A`) power supply

### Installation

    # Clone the repository
    git clone https://github.com/KelobDev/Automated-watering-system-rpi.git
    cd Automated-watering-system-rpi

    # Install required Python dependencies
    pip install adafruit-circuitpython-ads1x15 adafruit-circuitpython-ssd1306 adafruit-circuitpython-dht adafruit-blinka

    # Run the controller script
    python3 firmware/ogrodnik.py
