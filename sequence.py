import time
import spidev
import RPi.GPIO as GPIO

# ==========================================
# 1. PIN DEFINITIONS (PHYSICAL BOARD PINS)
# ==========================================
GPIO.setmode(GPIO.BOARD)
GPIO.setwarnings(False)

# Shared DRV8833 Stepper Coil Bus
AIN1 = 13  # BCM 27
AIN2 = 15  # BCM 22
BIN1 = 18  # BCM 24
BIN2 = 16  # BCM 23
COIL_PINS = [AIN1, AIN2, BIN1, BIN2]

# Individual DRV8833 SLP (Enable) Pins
SLP_TURNTABLE = 37  # BCM 26
SLP_ICE = 36        # BCM 16
SLP_PEARL = 11      # BCM 17
ALL_SLP_PINS = [SLP_TURNTABLE, SLP_ICE, SLP_PEARL]

# Drink Indicator LEDs (Moved to Pins 32 & 33 to avoid stepper conflict)
LED_MARS = 32     # BCM 12
LED_NEPTUNE = 33  # BCM 13

# Water Pump MOSFET Gates
PUMP_MARS = 7     # BCM 4
PUMP_NEPTUNE = 29 # BCM 5
PUMP_SUGAR = 31   # BCM 6

# HC-SR04 Ultrasonic Cup Sensor (ECHO moved to Pin 35 to avoid SLP conflict)
TRIG_PIN = 22     # BCM 25
ECHO_PIN = 35     # BCM 19

# Menu Buttons (Wire each button between its pin and GND)
BTN_MARS = 38     # BCM 20
BTN_NEPTUNE = 40  # BCM 21

# MCP3008 ADC Channels
CH_SUGAR = 0
CH_ICE = 1
CH_PEARL = 2

# ==========================================
# 2. HARDWARE INITIALIZATION
# ==========================================
for pin in COIL_PINS + ALL_SLP_PINS + [LED_MARS, LED_NEPTUNE, PUMP_MARS, PUMP_NEPTUNE, PUMP_SUGAR, TRIG_PIN]:
    GPIO.setup(pin, GPIO.OUT, initial=GPIO.LOW)

GPIO.setup(ECHO_PIN, GPIO.IN)
GPIO.setup(BTN_MARS, GPIO.IN, pull_up_down=GPIO.PUD_UP)
GPIO.setup(BTN_NEPTUNE, GPIO.IN, pull_up_down=GPIO.PUD_UP)

# Initialize SPI for MCP3008 Potentiometers
spi = spidev.SpiDev()
spi.open(0, 0)
spi.max_speed_hz = 1350000

FULL_STEP_SEQ = [
    (1, 0, 1, 0),
    (0, 1, 1, 0),
    (0, 1, 0, 1),
    (1, 0, 0, 1),
]


# ==========================================
# 3. HELPER FUNCTIONS
# ==========================================
def read_adc(channel):
    """Reads 10-bit value (0-1023) from MCP3008 channel 0-7."""
    if channel < 0 or channel > 7:
        return 0
    adc = spi.xfer2([1, (8 + channel) << 4, 0])
    return ((adc[1] & 3) << 8) + adc[2]


def measure_distance_cm():
    """Returns distance in cm from the HC-SR04 sensor."""
    GPIO.output(TRIG_PIN, GPIO.HIGH)
    time.sleep(0.00001)
    GPIO.output(TRIG_PIN, GPIO.LOW)

    timeout = time.time() + 0.04
    pulse_start = time.time()
    while GPIO.input(ECHO_PIN) == 0:
        pulse_start = time.time()
        if pulse_start > timeout:
            return 999.0

    timeout = time.time() + 0.04
    pulse_end = time.time()
    while GPIO.input(ECHO_PIN) == 1:
        pulse_end = time.time()
        if pulse_end > timeout:
            return 999.0

    pulse_duration = pulse_end - pulse_start
    return round(pulse_duration * 17150, 1)


def move_stepper(slp_pin, steps, delay=0.008):
    """
    Wakes ONLY `slp_pin` so the other two shared-bus steppers stay idle,
    moves `steps` (positive = forward, negative = reverse), and sleeps again.
    """
    if steps == 0:
        return

    # 1. Put all drivers to sleep first
    for pin in ALL_SLP_PINS:
        GPIO.output(pin, GPIO.LOW)

    # 2. Wake target driver
    GPIO.output(slp_pin, GPIO.HIGH)
    time.sleep(0.005)

    direction = 1 if steps > 0 else -1
    total_steps = abs(int(steps))

    for i in range(total_steps):
        idx = (i * direction) % 4
        state = FULL_STEP_SEQ[idx]
        for pin, val in zip(COIL_PINS, state):
            GPIO.output(pin, GPIO.HIGH if val else GPIO.LOW)
        time.sleep(delay)

    # 3. De-energize coils and sleep driver
    for pin in COIL_PINS:
        GPIO.output(pin, GPIO.LOW)
    GPIO.output(slp_pin, GPIO.LOW)


def run_pump(pump_pin, duration_sec):
    """Runs a water pump for `duration_sec` seconds."""
    if duration_sec <= 0:
        return
    GPIO.output(pump_pin, GPIO.HIGH)
    time.sleep(duration_sec)
    GPIO.output(pump_pin, GPIO.LOW)


# ==========================================
# 4. MAIN DRINK ASSEMBLY SEQUENCE
# ==========================================
def make_drink(drink_name):
    print(f"\n=== Starting {drink_name} Order ===")

    # Light up the selected drink's LED
    if drink_name == "MARS":
        GPIO.output(LED_MARS, GPIO.HIGH)
        GPIO.output(LED_NEPTUNE, GPIO.LOW)
        tea_pump = PUMP_MARS
    else:
        GPIO.output(LED_MARS, GPIO.LOW)
        GPIO.output(LED_NEPTUNE, GPIO.HIGH)
        tea_pump = PUMP_NEPTUNE

    # Read custom dial levels from MCP3008 (0 to 1023)
    raw_sugar = read_adc(CH_SUGAR)
    raw_ice = read_adc(CH_ICE)
    raw_pearl = read_adc(CH_PEARL)

    sugar_seconds = round((raw_sugar / 1023.0) * 3.0, 2)   # 0 to 3.0 sec
    ice_steps = int((raw_ice / 1023.0) * 400)              # 0 to 400 steps
    pearl_steps = int((raw_pearl / 1023.0) * 400)          # 0 to 400 steps

    print(f"Custom Settings -> Sugar: {sugar_seconds}s | Ice: {ice_steps} steps | Pearls: {pearl_steps} steps")

    # Step 1: Wait for cup at Station 1 (within 10 cm)
    print("Waiting for cup at Station 1...")
    while measure_distance_cm() > 10.0:
        time.sleep(0.2)
    print("Cup detected! Starting assembly...")
    time.sleep(0.5)

    # Step 2: Dispense Tea Base + Sugar at Station 1
    print(f"Dispensing {drink_name} tea base...")
    run_pump(tea_pump, 4.0)
    print("Dispensing sugar syrup...")
    run_pump(PUMP_SUGAR, sugar_seconds)

    # Step 3: Rotate Turntable to Station 2 (Ice)
    print("Rotating turntable to Ice Station...")
    move_stepper(SLP_TURNTABLE, 50)  # Adjust step count (e.g. 50 = 90° on 200-step NEMA)
    time.sleep(0.3)

    # Step 4: Dispense Ice
    print("Dispensing ice...")
    move_stepper(SLP_ICE, ice_steps)
    time.sleep(0.3)

    # Step 5: Rotate Turntable to Station 3 (Pearls)
    print("Rotating turntable to Pearl Station...")
    move_stepper(SLP_TURNTABLE, 50)
    time.sleep(0.3)

    # Step 6: Dispense Pearls
    print("Dispensing pearls...")
    move_stepper(SLP_PEARL, pearl_steps)
    time.sleep(0.3)

    # Step 7: Rotate Turntable to Pickup / Home
    print("Rotating turntable to Pickup Station...")
    move_stepper(SLP_TURNTABLE, 100)  # Completes 360° back to start

    # Turn off drink LED
    GPIO.output(LED_MARS, GPIO.LOW)
    GPIO.output(LED_NEPTUNE, GPIO.LOW)
    print(f"=== {drink_name} Ready! ===\n")


# ==========================================
# 5. MAIN MENU LOOP
# ==========================================
try:
    print("Space Tea System Ready! Press Mars (Pin 38) or Neptune (Pin 40) button to order.")
    while True:
        if GPIO.input(BTN_MARS) == GPIO.LOW:
            make_drink("MARS")
            time.sleep(1.0)
        elif GPIO.input(BTN_NEPTUNE) == GPIO.LOW:
            make_drink("NEPTUNE")
            time.sleep(1.0)
        time.sleep(0.05)

except KeyboardInterrupt:
    print("\nShutting down Space Tea...")
finally:
    spi.close()
    GPIO.cleanup()
