import time
import RPi.GPIO as GPIO

# BCM pin numbers (matches your MOSFET wiring)
MARS_PUMP = 3     # Physical Pin 5
NEPTUNE_PUMP = 4  # Physical Pin 7
SUGAR_PUMP = 6    # Physical Pin 31

GPIO.setmode(GPIO.BCM)
GPIO.setwarnings(False)

pumps = [
    ("Mars Pump (GPIO 3)", MARS_PUMP),
    ("Neptune Pump (GPIO 4)", NEPTUNE_PUMP),
    ("Sugar Pump (GPIO 6)", SUGAR_PUMP),
]

for _, pin in pumps:
    GPIO.setup(pin, GPIO.OUT, initial=GPIO.LOW)

print("Make sure all 3 submersible pumps are underwater! Testing...")

try:
    for name, pin in pumps:
        print(f"Turning ON {name} for 2.0 seconds...")
        GPIO.output(pin, GPIO.HIGH)
        time.sleep(2.0)
        GPIO.output(pin, GPIO.LOW)
        print(f"{name} OFF.\n")
        time.sleep(1.0)

    print("Pump test complete!")

except KeyboardInterrupt:
    print("\nStopped by user.")
finally:
    for _, pin in pumps:
        GPIO.output(pin, GPIO.LOW)
    GPIO.cleanup()