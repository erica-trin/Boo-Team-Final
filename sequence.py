import time
import spidev
import RPi.GPIO as GPIO

# ==============================================================================
# 1. TIMING, SPEED & PORTION TUNING (EDIT THESE NUMBERS TO ADJUST YOUR MACHINE)
# ==============================================================================

# --- Customer Proximity Sensor (HC-SR04) ---
PERSON_DETECT_CM = 60.0      # Greet customer when someone is closer than this (cm)
GREETING_RESET_SEC = 5.0     # Seconds after an order finishes before returning to standby

# --- Water Pump Pour Times (Seconds) ---
MARS_TEA_SECONDS = 4.0       # How long the Mars tea pump runs
NEPTUNE_TEA_SECONDS = 4.0    # How long the Neptune tea pump runs
MAX_SUGAR_SECONDS = 3.0      # Sugar pump time when Sugar potentiometer (CH0) is at 100%

# --- Stepper Motor Speeds (Seconds between steps: HIGHER = SLOWER & MORE TORQUE) ---
TURNTABLE_STEP_DELAY = 0.015 # Increase to 0.02 - 0.03 if turntable skips or buzzes
ICE_STEP_DELAY = 0.015       # Increase to 0.02 - 0.03 if ice auger needs more torque
BOBA_STEP_DELAY = 0.015      # Increase to 0.02 - 0.03 if boba wheel needs more torque

# --- Turntable Rotation Distances (Number of steps between stations) ---
# (For a 200-step NEMA motor: 50 steps = 90°, 100 steps = 180°, 200 steps = 360°)
STEPS_TO_ICE_STATION = 50    # Station 1 (Tea/Sugar) -> Station 2 (Ice)
STEPS_TO_BOBA_STATION = 50   # Station 2 (Ice)       -> Station 3 (Boba)
STEPS_TO_PICKUP_HOME = 100   # Station 3 (Boba)      -> Home / Pickup

# --- Dispenser Portions ---
MAX_ICE_STEPS = 400          # Left dispenser (Ice): max steps when Ice pot (CH1) is at 100%
BOBA_CONSTANT_STEPS = 200    # Right dispenser (Boba): fixed constant steps per drink

# --- Pause Between Stations (Seconds) ---
STATION_PAUSE = 0.3          # Brief pause after rotating before dispensing


# ==============================================================================
# 2. PIN DEFINITIONS (BCM GPIO NUMBERS)
# ==============================================================================
GPIO.setmode(GPIO.BCM)
GPIO.setwarnings(False)

# Shared DRV8833 Stepper Coil Bus
AIN1 = 27  # Physical Pin 13
AIN2 = 22  # Physical Pin 15
BIN1 = 5   # Physical Pin 29
BIN2 = 6   # Physical Pin 31
COIL_PINS = [AIN1, AIN2, BIN1, BIN2]

# Individual DRV8833 SLP (Enable) Pins
SLP_TURNTABLE = 12  # Physical Pin 32
SLP_ICE = 16        # Physical Pin 36 (Left dispenser - controlled by pot)
SLP_BOBA = 26       # Physical Pin 37 (Right dispenser - constant)
ALL_SLP_PINS = [SLP_TURNTABLE, SLP_ICE, SLP_BOBA]

# Drink Indicator LEDs
LED_MARS = 23       # Physical Pin 16
LED_NEPTUNE = 24    # Physical Pin 18

# Water Pump MOSFET Gates
PUMP_MARS = 19      # Physical Pin 35
PUMP_NEPTUNE = 20   # Physical Pin 38
PUMP_SUGAR = 21     # Physical Pin 40

# HC-SR04 Ultrasonic Proximity Sensor (Swap 25 & 17 if TRIG/ECHO are reversed)
TRIG_PIN = 25       # Physical Pin 22
ECHO_PIN = 17       # Physical Pin 11

# MCP3008 ADC Channels (Only 2 Potentiometers Used)
CH_SUGAR = 0        # Potentiometer 1: Liquid Sugar Pump
CH_ICE = 1          # Potentiometer 2: Left Dispenser (Ice)


# ==============================================================================
# 3. HARDWARE INITIALIZATION
# ==============================================================================
OUTPUT_PINS = COIL_PINS + ALL_SLP_PINS + [
    LED_MARS, LED_NEPTUNE,
    PUMP_MARS, PUMP_NEPTUNE, PUMP_SUGAR,
    TRIG_PIN
]

for pin in OUTPUT_PINS:
    GPIO.setup(pin, GPIO.OUT, initial=GPIO.LOW)

GPIO.setup(ECHO_PIN, GPIO.IN)

# Initialize SPI0 for MCP3008 Potentiometers
spi = spidev.SpiDev()
spi.open(0, 0)
spi.max_speed_hz = 1350000

FULL_STEP_SEQ = [
    (1, 0, 1, 0),
    (0, 1, 1, 0),
    (0, 1, 0, 1),
    (1, 0, 0, 1),
]


# ==============================================================================
# 4. HELPER FUNCTIONS
# ==============================================================================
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


def wait_for_customer():
    """Waits until a person walks within PERSON_DETECT_CM, then greets them."""
    print("\n[Standby] Waiting for an astronaut to approach...")
    while True:
        dist = measure_distance_cm()
        if dist <= PERSON_DETECT_CM:
            print("\n==============================================")
            print("  WELCOME TO SPACE TEA!")
            print("  Please make sure cup is placed on the turntable")
            print("  and choose your cosmic blend below!")
            print("==============================================")
            return
        time.sleep(0.2)


def move_stepper(slp_pin, steps, delay=0.015):
    """
    Wakes ONLY `slp_pin` so the other two shared-bus steppers stay idle,
    moves `steps` (positive = forward, negative = reverse), and sleeps again.
    """
    if steps == 0:
        return

    for pin in ALL_SLP_PINS:
        GPIO.output(pin, GPIO.LOW)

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


# ==============================================================================
# 5. MAIN DRINK ASSEMBLY SEQUENCE
# ==============================================================================
def make_drink(drink_name):
    print(f"\n=== Preparing {drink_name} Tea ===")

    if drink_name == "MARS":
        GPIO.output(LED_MARS, GPIO.HIGH)
        GPIO.output(LED_NEPTUNE, GPIO.LOW)
        tea_pump = PUMP_MARS
        tea_seconds = MARS_TEA_SECONDS
    else:
        GPIO.output(LED_MARS, GPIO.LOW)
        GPIO.output(LED_NEPTUNE, GPIO.HIGH)
        tea_pump = PUMP_NEPTUNE
        tea_seconds = NEPTUNE_TEA_SECONDS

    # Read the 2 potentiometers (Sugar on CH0, Ice on CH1); Boba stays constant
    raw_sugar = read_adc(CH_SUGAR)
    raw_ice = read_adc(CH_ICE)

    sugar_seconds = round((raw_sugar / 1023.0) * MAX_SUGAR_SECONDS, 2)
    ice_steps = int((raw_ice / 1023.0) * MAX_ICE_STEPS)
    boba_steps = BOBA_CONSTANT_STEPS

    print(f"Settings -> Sugar (Pot): {sugar_seconds}s | Ice (Pot): {ice_steps} steps | Boba (Fixed): {boba_steps} steps")

    # Step 1: Dispense Tea Base + Sugar at Station 1
    print(f"Dispensing {drink_name} tea ({tea_seconds}s)...")
    run_pump(tea_pump, tea_seconds)
    print(f"Dispensing sugar ({sugar_seconds}s)...")
    run_pump(PUMP_SUGAR, sugar_seconds)

    # Step 2: Rotate Turntable to Left Dispenser (Ice)
    print("Rotating turntable to Ice Station...")
    move_stepper(SLP_TURNTABLE, STEPS_TO_ICE_STATION, delay=TURNTABLE_STEP_DELAY)
    time.sleep(STATION_PAUSE)

    # Step 3: Dispense Ice (Potentiometer-controlled)
    print("Dispensing ice...")
    move_stepper(SLP_ICE, ice_steps, delay=ICE_STEP_DELAY)
    time.sleep(STATION_PAUSE)

    # Step 4: Rotate Turntable to Right Dispenser (Boba)
    print("Rotating turntable to Boba Station...")
    move_stepper(SLP_TURNTABLE, STEPS_TO_BOBA_STATION, delay=TURNTABLE_STEP_DELAY)
    time.sleep(STATION_PAUSE)

    # Step 5: Dispense Boba (Constant amount)
    print("Dispensing boba...")
    move_stepper(SLP_BOBA, boba_steps, delay=BOBA_STEP_DELAY)
    time.sleep(STATION_PAUSE)

    # Step 6: Rotate Turntable to Pickup / Home
    print("Rotating turntable to Pickup Station...")
    move_stepper(SLP_TURNTABLE, STEPS_TO_PICKUP_HOME, delay=TURNTABLE_STEP_DELAY)

    GPIO.output(LED_MARS, GPIO.LOW)
    GPIO.output(LED_NEPTUNE, GPIO.LOW)
    print(f"=== {drink_name} Tea Ready for Pickup! ===\n")


# ==============================================================================
# 6. MENU TRIGGER LOOP
# ==============================================================================
try:
    while True:
        wait_for_customer()
        choice = input("Select Drink — Type '1' for MARS, '2' for NEPTUNE, or 'q' to quit: ").strip().lower()
        if choice == "1":
            make_drink("MARS")
            time.sleep(GREETING_RESET_SEC)
        elif choice == "2":
            make_drink("NEPTUNE")
            time.sleep(GREETING_RESET_SEC)
        elif choice == "q":
            break

except KeyboardInterrupt:
    print("\nShutting down Space Tea...")
finally:
    spi.close()
    GPIO.cleanup()
