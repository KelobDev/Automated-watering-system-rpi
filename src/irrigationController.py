import os
import time
from datetime import datetime

import board
import busio
import digitalio
import adafruit_ads1x15.ads1115 as ADS
from adafruit_ads1x15.analog_in import AnalogIn
import adafruit_ssd1306
import adafruit_dht

# Script base directory (independent of system username)
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CSV_LOG_PATH = os.path.join(BASE_DIR, "moisture_measurements.csv")
TXT_LOG_PATH = os.path.join(BASE_DIR, "irrigation_logs.txt")

# --- PIN CONFIGURATION ---
# Water pump (relay)
relay = digitalio.DigitalInOut(board.D17)
relay.direction = digitalio.Direction.OUTPUT
relay.value = False

# Soil probe power control (BC556 PNP high-side switch - active LOW)
probe_power = digitalio.DigitalInOut(board.D25)
probe_power.direction = digitalio.Direction.OUTPUT
probe_power.value = True

# Float water-level sensor
water_level_sensor = digitalio.DigitalInOut(board.D23)
water_level_sensor.direction = digitalio.Direction.INPUT
water_level_sensor.pull = digitalio.Pull.UP

# Water reservoir status LEDs
led_water_ok = digitalio.DigitalInOut(board.D27)
led_water_ok.direction = digitalio.Direction.OUTPUT
led_water_ok.value = False

led_water_low = digitalio.DigitalInOut(board.D22)
led_water_low.direction = digitalio.Direction.OUTPUT
led_water_low.value = False

# DHT11 ambient temperature sensor
dht_device = adafruit_dht.DHT11(board.D4, use_pulseio=False)

# --- I2C CONFIGURATION ---
i2c = busio.I2C(board.SCL, board.SDA)

# ADS1115 16-bit ADC
ads = ADS.ADS1115(i2c)
ads.gain = 1
adc_channel = AnalogIn(ads, 0)

# SSD1306 OLED display
oled = adafruit_ssd1306.SSD1306_I2C(128, 32, i2c)

# --- CALIBRATION & TIMING CONSTANTS ---
DRY_ADC = 1200.0
WET_ADC = 25000.0
WATERING_THRESHOLD = 30.0       # Moisture threshold to trigger watering [%]
HYSTERESIS_THRESHOLD = 50.0     # Moisture threshold to clear alert state [%]
WATERING_DURATION = 10          # Pump activation duration [s]
WATERING_COOLDOWN = 86400       # Minimum interval between waterings: 24h [s]

LOG_INTERVAL = 3600             # Telemetry file logging interval: 1h [s]
NORMAL_CHECK_INTERVAL = 60      # Sampling interval in normal state [s]
ALERT_CHECK_INTERVAL = 2        # Sampling interval in alert state [s]
TEMP_CHECK_INTERVAL = 60        # DHT11 temperature polling interval [s]

# --- STATE VARIABLES ---
alert_active = False
last_temp = 22.5
raw_adc = 0
soil_moisture = 0.0

last_log_save = 0.0
last_ground_check = 0.0
last_temp_check = 0.0
last_watering_time = 0.0
check_interval = ALERT_CHECK_INTERVAL


def get_stable_data():
    """Pulsed moisture measurement with trimmed mean filtering to prevent galvanic corrosion."""
    probe_power.value = False   # Enable probe excitation
    time.sleep(0.1)             # Allow RC low-pass filter to settle

    samples = []
    for _ in range(10):
        samples.append(adc_channel.value)
        time.sleep(0.05)

    probe_power.value = True    # Disable probe excitation

    samples.sort()
    trimmed_samples = samples[2:8]
    return int(sum(trimmed_samples) / len(trimmed_samples))


def calculate_humidity(raw_data):
    """Convert raw ADC reading to soil moisture percentage (0-100%)."""
    percent = ((DRY_ADC - raw_data) / (DRY_ADC - WET_ADC)) * 100.0
    return max(0.0, min(100.0, percent))


def update_oled(temperature, humidity, water_ok):
    """Refresh live telemetry on the 128x32 OLED display."""
    oled.fill(0)
    oled.text(f"Temp: {temperature:.1f}C", 0, 0, 1)
    oled.text(f"Soil: {humidity:.1f}%", 0, 10, 1)
    tank_status = "OK" if water_ok else "EMPTY!"
    oled.text(f"Tank: {tank_status}", 0, 20, 1)
    oled.show()


def trigger_watering(seconds=WATERING_DURATION):
    """Safely activate the water pump with dry-run protection."""
    global last_watering_time

    if not water_level_sensor.value:
        print(f"[{datetime.now().strftime('%H:%M:%S')}] [INTERLOCK] Water reservoir is empty!")
        return False

    print(f"[{datetime.now().strftime('%H:%M:%S')}] Starting irrigation for {seconds} s...")
    try:
        relay.value = True
        time.sleep(seconds)
    finally:
        relay.value = False

    last_watering_time = time.time()
    print(f"[{datetime.now().strftime('%H:%M:%S')}] Irrigation cycle completed.")
    return True


def save_telemetry(raw_val, percent_humidity, temperature, is_alert):
    """Append current sensor readings to CSV and TXT log files."""
    timestamp_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    status_str = "ALERT" if is_alert else "OK"

    file_exists = os.path.isfile(CSV_LOG_PATH)
    line_csv = f"{timestamp_str},{raw_val},{percent_humidity:.1f},{temperature:.1f},{status_str}\n"
    with open(CSV_LOG_PATH, "a", encoding="utf-8") as csv_file:
        if not file_exists:
            csv_file.write("Timestamp,Raw_ADC,Moisture_Percent,Temperature_C,Status\n")
        csv_file.write(line_csv)

    line_txt = (
        f"[{timestamp_str}] Raw ADC: {raw_val} | "
        f"Moisture: {percent_humidity:.1f}% | Temp: {temperature:.1f}°C | Status: {status_str}\n"
    )
    with open(TXT_LOG_PATH, "a", encoding="utf-8") as txt_file:
        txt_file.write(line_txt)


print("Automated irrigation system initialized.")

# --- MAIN CONTROL LOOP ---
try:
    while True:
        now = time.time()

        # Monitor reservoir water level and update status LEDs
        water_available = bool(water_level_sensor.value)
        led_water_ok.value = water_available
        led_water_low.value = not water_available

        # Measure soil moisture and execute pump control logic
        if now - last_ground_check >= check_interval:
            raw_adc = get_stable_data()
            soil_moisture = calculate_humidity(raw_adc)
            print(
                f"[{datetime.now().strftime('%H:%M:%S')}] "
                f"Soil: {soil_moisture:.1f}% | ADC: {raw_adc} | Temp: {last_temp:.1f}°C"
            )

            if soil_moisture < WATERING_THRESHOLD:
                check_interval = ALERT_CHECK_INTERVAL
                if not alert_active:
                    print("[ALERT] Dry soil detected (<30%)!")
                    alert_active = True

                # Water immediately upon dryness detection (respecting 24h cooldown)
                if now - last_watering_time >= WATERING_COOLDOWN:
                    trigger_watering(WATERING_DURATION)
            else:
                check_interval = NORMAL_CHECK_INTERVAL
                if soil_moisture > HYSTERESIS_THRESHOLD and alert_active:
                    alert_active = False

            last_ground_check = now

        # Read ambient temperature with fault resilience for DHT11 dropouts
        if now - last_temp_check >= TEMP_CHECK_INTERVAL:
            try:
                temp_reading = dht_device.temperature
                if temp_reading is not None and -40.0 < temp_reading < 80.0:
                    last_temp = temp_reading
            except Exception:
                pass
            last_temp_check = now

        # Refresh OLED screen
        update_oled(last_temp, soil_moisture, water_available)

        # Periodically log telemetry to disk
        if now - last_log_save >= LOG_INTERVAL:
            save_telemetry(raw_adc, soil_moisture, last_temp, alert_active)
            last_log_save = now

        time.sleep(0.1)

except KeyboardInterrupt:
    print("\nShutting down controller (KeyboardInterrupt)...")

finally:
    relay.value = False
    probe_power.value = True
    led_water_ok.value = False
    led_water_low.value = False
    try:
        dht_device.exit()
    except Exception:
        pass
