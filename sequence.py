import time
import threading
import tkinter as tk
import spidev
import RPi.GPIO as GPIO
import motor

# ==============================================================================
# 1. TIMING, SPEED & PORTION TUNING (EDIT THESE TO CALIBRATE YOUR MACHINE)
# ==============================================================================
PERSON_DETECT_CM = 60.0       # Greet customer when closer than this (cm)
GREETING_RESET_SEC = 5.0      # Seconds after drink finishes before returning to standby

MARS_TEA_SECONDS = 4.0        # Mars tea pump duration (sec)
NEPTUNE_TEA_SECONDS = 4.0     # Neptune tea pump duration (sec)
MAX_SUGAR_SECONDS = 3.0       # Sugar pump duration when Sugar dial is at 100%

# --- Turntable Rotations (in revolutions, e.g. 0.25 = 90°, 0.5 = 180°, -0.25 = reverse) ---
TURNTABLE_RPM = 30
REV_TO_ICE_STATION = 0.25     # Station 1 (Tea/Sugar) -> Station 2 (Ice)
REV_TO_BOBA_STATION = 0.25    # Station 2 (Ice)       -> Station 3 (Boba)
REV_TO_PICKUP_HOME = 0.50     # Station 3 (Boba)      -> Home / Pickup

# --- Dispenser Rotations (in revolutions) ---
ICE_RPM = 20
MAX_ICE_REV = 2.0             # Max revolutions when Ice dial is at 100%
BOBA_CONSTANT_REV = 1.0       # Fixed revolutions for right dispenser (Boba)

STATION_PAUSE = 0.3           # Pause between rotation and dispensing (sec)


# ==============================================================================
# 2. PIN DEFINITIONS (BCM GPIO NUMBERS)
# ==============================================================================
GPIO.setmode(GPIO.BCM)
GPIO.setwarnings(False)

# Stepper Motors (Using your working motor.py pin order: [SLP, 27, 22, 6, 5])
SLP_ICE = 16        # Physical Pin 36
SLP_TURNTABLE = 12  # Physical Pin 32
SLP_BOBA = 26       # Physical Pin 37

ice_motor = motor.stepper_motor([SLP_ICE, 27, 22, 6, 5])
turntable_motor = motor.stepper_motor([SLP_TURNTABLE, 27, 22, 6, 5])
boba_motor = motor.stepper_motor([SLP_BOBA, 27, 22, 6, 5])

# Ensure all 3 drivers start asleep
for slp in [SLP_ICE, SLP_TURNTABLE, SLP_BOBA]:
    GPIO.setup(slp, GPIO.OUT, initial=GPIO.LOW)

# Drink Indicator LEDs
LED_MARS = 23       # Physical Pin 16
LED_NEPTUNE = 24    # Physical Pin 18

# Water Pump MOSFET Gates
PUMP_MARS = 19      # Physical Pin 35
PUMP_NEPTUNE = 20   # Physical Pin 38
PUMP_SUGAR = 21     # Physical Pin 40

# HC-SR04 Ultrasonic Proximity Sensor
TRIG_PIN = 25       # Physical Pin 22
ECHO_PIN = 17       # Physical Pin 11

# MCP3008 ADC Channels
CH_SUGAR = 0        # Potentiometer 1: Liquid Sugar
CH_ICE = 1          # Potentiometer 2: Ice Dispenser


# ==============================================================================
# 3. HARDWARE INITIALIZATION
# ==============================================================================
for pin in [LED_MARS, LED_NEPTUNE, PUMP_MARS, PUMP_NEPTUNE, PUMP_SUGAR, TRIG_PIN]:
    GPIO.setup(pin, GPIO.OUT, initial=GPIO.LOW)

GPIO.setup(ECHO_PIN, GPIO.IN)

spi = spidev.SpiDev()
spi.open(0, 0)
spi.max_speed_hz = 1350000


# ==============================================================================
# 4. HARDWARE HELPER FUNCTIONS
# ==============================================================================
def read_adc(channel):
    if channel < 0 or channel > 7:
        return 0
    adc = spi.xfer2([1, (8 + channel) << 4, 0])
    return ((adc[1] & 3) << 8) + adc[2]


def measure_distance_cm():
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

    return round((pulse_end - pulse_start) * 17150, 1)


def spin_motor(target_motor, slp_pin, revs, steptype="half", rpm=30):
    """Spins one shared-bus stepper using motor.py and puts its SLP pin back to LOW."""
    if revs == 0:
        return
    for pin in [SLP_ICE, SLP_TURNTABLE, SLP_BOBA]:
        GPIO.output(pin, GPIO.LOW)
    target_motor.turn(revs, steptype=steptype, units="rev", rpm=rpm)
    GPIO.output(slp_pin, GPIO.LOW)


def run_pump(pump_pin, duration_sec):
    if duration_sec <= 0:
        return
    GPIO.output(pump_pin, GPIO.HIGH)
    time.sleep(duration_sec)
    GPIO.output(pump_pin, GPIO.LOW)


# ==============================================================================
# 5. TOUCHSCREEN POP-UP GUI APPLICATION
# ==============================================================================
class SpaceTeaApp:
    def __init__(self, root):
        self.root = root
        self.root.title("SPACE TEA — Automated Drink Station")
        self.root.geometry("800x480")
        self.root.configure(bg="#0B0E17")

        self.is_making = False
        self.customer_present = False

        self.header_label = tk.Label(
            root,
            text="SPACE TEA",
            font=("Helvetica", 28, "bold"),
            fg="#38BDF8",
            bg="#0B0E17"
        )
        self.header_label.pack(pady=(12, 2))

        self.greeting_label = tk.Label(
            root,
            text="Step closer or tap a drink below to begin!",
            font=("Helvetica", 15),
            fg="#E2E8F0",
            bg="#0B0E17"
        )
        self.greeting_label.pack(pady=(0, 12))

        dial_frame = tk.Frame(root, bg="#161B2E", bd=2, relief="ridge")
        dial_frame.pack(fill="x", padx=30, pady=6)

        self.sugar_label = tk.Label(
            dial_frame,
            text="Sugar Dial: 0%",
            font=("Helvetica", 14, "bold"),
            fg="#FBBF24",
            bg="#161B2E"
        )
        self.sugar_label.pack(side="left", expand=True, pady=10)

        self.ice_label = tk.Label(
            dial_frame,
            text="Ice Dial: 0%",
            font=("Helvetica", 14, "bold"),
            fg="#67E8F9",
            bg="#161B2E"
        )
        self.ice_label.pack(side="right", expand=True, pady=10)

        btn_frame = tk.Frame(root, bg="#0B0E17")
        btn_frame.pack(expand=True, fill="both", padx=30, pady=12)

        self.mars_btn = tk.Button(
            btn_frame,
            text="MARS TEA\n(Red Blend)",
            font=("Helvetica", 20, "bold"),
            fg="white",
            bg="#DC2626",
            activebackground="#991B1B",
            activeforeground="white",
            bd=0,
            command=lambda: self.start_order("MARS")
        )
        self.mars_btn.pack(side="left", expand=True, fill="both", padx=(0, 12))

        self.neptune_btn = tk.Button(
            btn_frame,
            text="NEPTUNE TEA\n(Blue Blend)",
            font=("Helvetica", 20, "bold"),
            fg="white",
            bg="#2563EB",
            activebackground="#1E40AF",
            activeforeground="white",
            bd=0,
            command=lambda: self.start_order("NEPTUNE")
        )
        self.neptune_btn.pack(side="right", expand=True, fill="both", padx=(12, 0))

        self.status_label = tk.Label(
            root,
            text="Status: Ready | Sensor: Scanning...",
            font=("Helvetica", 12),
            fg="#94A3B8",
            bg="#0B0E17"
        )
        self.status_label.pack(pady=(4, 12))

        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.poll_sensors()

    def set_status(self, text):
        self.root.after(0, lambda: self.status_label.config(text=text))

    def set_greeting(self, text, color="#E2E8F0"):
        self.root.after(0, lambda: self.greeting_label.config(text=text, fg=color))

    def set_buttons_state(self, state):
        def _update():
            self.mars_btn.config(state=state)
            self.neptune_btn.config(state=state)
        self.root.after(0, _update)

    def poll_sensors(self):
        if not self.is_making:
            raw_sugar = read_adc(CH_SUGAR)
            raw_ice = read_adc(CH_ICE)
            sugar_pct = int((raw_sugar / 1023.0) * 100)
            ice_pct = int((raw_ice / 1023.0) * 100)
            self.sugar_label.config(text=f"Sugar Dial: {sugar_pct}%")
            self.ice_label.config(text=f"Ice Dial: {ice_pct}%")

            dist = measure_distance_cm()
            if dist <= PERSON_DETECT_CM:
                if not self.customer_present:
                    self.customer_present = True
                    self.set_greeting(
                        "Welcome to Space Tea! Place cup on Station 1, set dials & tap a drink!",
                        "#4ADE80"
                    )
                self.status_label.config(text=f"Status: Ready | Sensor: Customer detected ({dist} cm)")
            else:
                if self.customer_present:
                    self.customer_present = False
                    self.set_greeting("Step closer or tap a drink below to begin!", "#E2E8F0")
                dist_txt = "No echo (check Pins 22/11)" if dist >= 999.0 else f"{dist} cm"
                self.status_label.config(text=f"Status: Standby | Sensor: {dist_txt}")

        self.root.after(250, self.poll_sensors)

    def start_order(self, drink_name):
        if self.is_making:
            return
        self.is_making = True
        self.set_buttons_state("disabled")
        threading.Thread(target=self.make_drink_worker, args=(drink_name,), daemon=True).start()

    def make_drink_worker(self, drink_name):
        try:
            if drink_name == "MARS":
                GPIO.output(LED_MARS, GPIO.HIGH)
                GPIO.output(LED_NEPTUNE, GPIO.LOW)
                tea_pump = PUMP_MARS
                tea_seconds = MARS_TEA_SECONDS
                self.set_greeting("Preparing MARS Tea...", "#F87171")
            else:
                GPIO.output(LED_MARS, GPIO.LOW)
                GPIO.output(LED_NEPTUNE, GPIO.HIGH)
                tea_pump = PUMP_NEPTUNE
                tea_seconds = NEPTUNE_TEA_SECONDS
                self.set_greeting("Preparing NEPTUNE Tea...", "#60A5FA")

            sugar_seconds = round((read_adc(CH_SUGAR) / 1023.0) * MAX_SUGAR_SECONDS, 2)
            ice_revs = round((read_adc(CH_ICE) / 1023.0) * MAX_ICE_REV, 2)

            # Step 1: Tea & Sugar
            self.set_status(f"Step 1/5: Pouring {drink_name} tea ({tea_seconds}s)...")
            run_pump(tea_pump, tea_seconds)

            self.set_status(f"Step 2/5: Pouring sugar syrup ({sugar_seconds}s)...")
            run_pump(PUMP_SUGAR, sugar_seconds)

            # Step 2: Turntable -> Ice Station
            self.set_status("Step 3/5: Rotating to Ice Station & dispensing ice...")
            spin_motor(turntable_motor, SLP_TURNTABLE, REV_TO_ICE_STATION, steptype="half", rpm=TURNTABLE_RPM)
            time.sleep(STATION_PAUSE)
            spin_motor(ice_motor, SLP_ICE, ice_revs, steptype="half", rpm=ICE_RPM)
            time.sleep(STATION_PAUSE)

            # Step 3: Turntable -> Boba Station
            self.set_status("Step 4/5: Rotating to Boba Station & dispensing boba...")
            spin_motor(turntable_motor, SLP_TURNTABLE, REV_TO_BOBA_STATION, steptype="half", rpm=TURNTABLE_RPM)
            time.sleep(STATION_PAUSE)
            spin_motor(boba_motor, SLP_BOBA, BOBA_CONSTANT_REV, steptype="full", rpm=20)
            time.sleep(STATION_PAUSE)

            # Step 4: Return to Pickup
            self.set_status("Step 5/5: Rotating to Pickup Station...")
            spin_motor(turntable_motor, SLP_TURNTABLE, REV_TO_PICKUP_HOME, steptype="half", rpm=TURNTABLE_RPM)

            GPIO.output(LED_MARS, GPIO.LOW)
            GPIO.output(LED_NEPTUNE, GPIO.LOW)
            self.set_greeting(f"{drink_name} Tea is Ready for Pickup!", "#4ADE80")
            self.set_status("Order complete! Resetting for next customer...")
            time.sleep(GREETING_RESET_SEC)

        finally:
            GPIO.output(LED_MARS, GPIO.LOW)
            GPIO.output(LED_NEPTUNE, GPIO.LOW)
            for slp in [SLP_ICE, SLP_TURNTABLE, SLP_BOBA]:
                GPIO.output(slp, GPIO.LOW)
            self.customer_present = False
            self.is_making = False
            self.set_greeting("Step closer or tap a drink below to begin!", "#E2E8F0")
            self.set_buttons_state("normal")

    def on_close(self):
        spi.close()
        GPIO.cleanup()
        self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    app = SpaceTeaApp(root)
    root.mainloop()
