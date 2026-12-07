import threading
import time
import tkinter as tk
import RPi.GPIO as GPIO

# ==========================================
# 1. RPi.GPIO PIN SETUP (BCM NUMBERING)
# ==========================================
GPIO.setmode(GPIO.BCM)
GPIO.setwarnings(False)

# HC-SR04 Ultrasonic Distance Sensor
TRIG_PIN = 25     # Physical Pin 22
ECHO_PIN = 17     # Physical Pin 11 (through 1k / 2k voltage divider)

# Drink Indicator LEDs (MOSFET Gates)
MARS_LED = 23     # Physical Pin 16 (Red LED)
NEPTUNE_LED = 24  # Physical Pin 18 (Blue LED)

GPIO.setup(TRIG_PIN, GPIO.OUT, initial=GPIO.LOW)
GPIO.setup(ECHO_PIN, GPIO.IN)
GPIO.setup(MARS_LED, GPIO.OUT, initial=GPIO.LOW)
GPIO.setup(NEPTUNE_LED, GPIO.OUT, initial=GPIO.LOW)

# ==========================================
# 2. GUI & SENSOR STATE
# ==========================================
root = tk.Tk()
root.title("Space Tea - Menu, Sensor & LED Test")
root.geometry("480x800")

person_detected = False
latest_distance_cm = 999.0
is_testing_led = False
running = True


def read_hcsr04_cm():
    """Triggers the HC-SR04 and returns distance in centimeters."""
    GPIO.output(TRIG_PIN, GPIO.LOW)
    time.sleep(0.000002)
    GPIO.output(TRIG_PIN, GPIO.HIGH)
    time.sleep(0.00001)
    GPIO.output(TRIG_PIN, GPIO.LOW)

    timeout = time.time() + 0.04
    while GPIO.input(ECHO_PIN) == 0:
        if time.time() > timeout:
            return 999.0

    pulse_start = time.time()
    timeout = time.time() + 0.04
    while GPIO.input(ECHO_PIN) == 1:
        if time.time() > timeout:
            return 999.0

    pulse_end = time.time()
    return (pulse_end - pulse_start) * 17150


def sensor_worker():
    global latest_distance_cm
    while running:
        latest_distance_cm = read_hcsr04_cm()
        time.sleep(0.2)


def set_buttons_state(state):
    btn_mars.config(state=state)
    btn_neptune.config(state=state)


def update_ui():
    global person_detected
    if not running:
        return

    if not is_testing_led:
        if latest_distance_cm < 35.0:
            person_detected = True
            label.config(
                text=f"Person Detected ({latest_distance_cm:.0f} cm)!\nSelect Your Drink:",
                fg="green",
            )
        else:
            if person_detected:
                person_detected = False
                label.config(text="Please step closer to the sensor", fg="red")
            else:
                label.config(
                    text=f"Waiting for person... ({latest_distance_cm:.0f} cm)",
                    fg="red",
                )

    root.after(150, update_ui)


def test_drink_led(chosen_drink):
    global is_testing_led
    is_testing_led = True
    root.after(0, lambda: set_buttons_state("disabled"))

    GPIO.output(MARS_LED, GPIO.LOW)
    GPIO.output(NEPTUNE_LED, GPIO.LOW)

    try:
        if "Mars" in chosen_drink:
            root.after(0, lambda: label.config(text="Mars Selected!\nRed LED ON (GPIO 23)", fg="#cc0000"))
            GPIO.output(MARS_LED, GPIO.HIGH)
            time.sleep(2.5)
            GPIO.output(MARS_LED, GPIO.LOW)
        elif "Neptune" in chosen_drink:
            root.after(0, lambda: label.config(text="Neptune Selected!\nBlue LED ON (GPIO 24)", fg="#0066cc"))
            GPIO.output(NEPTUNE_LED, GPIO.HIGH)
            time.sleep(2.5)
            GPIO.output(NEPTUNE_LED, GPIO.LOW)
    finally:
        GPIO.output(MARS_LED, GPIO.LOW)
        GPIO.output(NEPTUNE_LED, GPIO.LOW)
        is_testing_led = False
        root.after(0, lambda: set_buttons_state("normal"))


def start_drink(drink_name):
    if not is_testing_led:
        threading.Thread(target=test_drink_led, args=(drink_name,), daemon=True).start()


def on_closing():
    global running
    running = False
    time.sleep(0.25)
    GPIO.output(MARS_LED, GPIO.LOW)
    GPIO.output(NEPTUNE_LED, GPIO.LOW)
    GPIO.cleanup()
    root.destroy()


root.protocol("WM_DELETE_WINDOW", on_closing)

label = tk.Label(root, text="Waiting for person...", font=("Arial", 18), fg="red", justify="center")
label.pack(pady=50)

btn_mars = tk.Button(
    root,
    text="Mars (Strawberry)",
    font=("Arial", 16),
    command=lambda: start_drink("Mars (Strawberry)"),
    height=3,
    width=20,
    bg="#ff5555",
)
btn_mars.pack(pady=25)

btn_neptune = tk.Button(
    root,
    text="Neptune (Blueberry)",
    font=("Arial", 16),
    command=lambda: start_drink("Neptune (Blueberry)"),
    height=3,
    width=20,
    bg="#55aaff",
)
btn_neptune.pack(pady=25)

root.update_idletasks()
threading.Thread(target=sensor_worker, daemon=True).start()
root.after(200, update_ui)
root.mainloop()