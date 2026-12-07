import time
import RPi.GPIO as GPIO

# ==========================================
# PIN SETUP (PHYSICAL BOARD PIN NUMBERS)
# ==========================================
GPIO.setmode(GPIO.BOARD)
GPIO.setwarnings(False)

# Shared Coil Control Bus (Physical Pins)
AIN1 = 13  # BCM GPIO 27
AIN2 = 15  # BCM GPIO 22
BIN1 = 18  # BCM GPIO 24
BIN2 = 16  # BCM GPIO 23

COIL_PINS = [AIN1, AIN2, BIN1, BIN2]

# Individual Driver SLP (Enable) Pins (Physical Pins)
SLP_PINS = {
    "Stepper 1 (Phys Pin 36)": 36,  # BCM GPIO 16
    "Stepper 2 (Phys Pin 37)": 37,  # BCM GPIO 26
    "Stepper 3 (Phys Pin 11)": 11,  # BCM GPIO 17
}

# Full-step sequence for bipolar coils (A+, A-, B+, B-)
FULL_STEP_SEQ = [
    (1, 0, 1, 0),
    (0, 1, 1, 0),
    (0, 1, 0, 1),
    (1, 0, 0, 1),
]

# Initialize all pins LOW (all drivers asleep)
for pin in COIL_PINS:
    GPIO.setup(pin, GPIO.OUT, initial=GPIO.LOW)

for slp_pin in SLP_PINS.values():
    GPIO.setup(slp_pin, GPIO.OUT, initial=GPIO.LOW)


def spin_one_motor(name, active_slp, steps=100, delay=0.01):
    """Wakes ONLY active_slp, spins the motor forward then backward, then sleeps."""
    print(f"\n--- Testing {name} ---")

    # Ensure ALL drivers are asleep first so only one spins
    for pin in SLP_PINS.values():
        GPIO.output(pin, GPIO.LOW)

    # Wake up the target driver
    GPIO.output(active_slp, GPIO.HIGH)
    time.sleep(0.005)

    print("  Spinning forward...")
    for i in range(steps):
        state = FULL_STEP_SEQ[i % 4]
        for pin, val in zip(COIL_PINS, state):
            GPIO.output(pin, GPIO.HIGH if val else GPIO.LOW)
        time.sleep(delay)

    time.sleep(0.5)

    print("  Spinning backward...")
    for i in range(steps):
        state = FULL_STEP_SEQ[(steps - 1 - i) % 4]
        for pin, val in zip(COIL_PINS, state):
            GPIO.output(pin, GPIO.HIGH if val else GPIO.LOW)
        time.sleep(delay)

    # De-energize coils and put driver back to sleep
    for pin in COIL_PINS:
        GPIO.output(pin, GPIO.LOW)
    GPIO.output(active_slp, GPIO.LOW)
    print(f"--- Finished {name} ---")


try:
    print("Starting 3-Stepper Hardware Test (Press Ctrl+C to stop)...")
    for name, slp_pin in SLP_PINS.items():
        spin_one_motor(name, slp_pin, steps=100, delay=0.01)
        time.sleep(1.0)

    print("\nAll 3 stepper tests complete!")

except KeyboardInterrupt:
    print("\nTest stopped by user.")
finally:
    GPIO.cleanup()