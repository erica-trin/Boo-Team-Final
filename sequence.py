import threading
import time
import tkinter as tk
import lgpio
from gpiozero import LED, OutputDevice
from motor import stepper_motor, servo
from ADC3008_SPI import read_adc


# HC-SR04 SENSOR (lgpio)
TRIG_PIN = 25  # Physical Pin 22
ECHO_PIN = 17  # Physical Pin 11 (from 1k/2k divider)

chip = lgpio.gpiochip_open(0)
lgpio.gpio_claim_output(chip, TRIG_PIN)
lgpio.gpio_claim_input(chip, ECHO_PIN)

# 2. WORKING DRINK LEDs (MOSFET Gates)
jupiter_led = LED(22)   # Physical Pin 15
mars_led = LED(23)      # Physical Pin 16
neptune_led = LED(24)   # Physical Pin 18

# 3. STATION 1: LIQUID PUMPS
jupiter_pump = OutputDevice(2, active_high=False, initial_value=False)  # Physical Pin 3
mars_pump = OutputDevice(3, active_high=False, initial_value=False)     # Physical Pin 5
neptune_pump = OutputDevice(4, active_high=False, initial_value=False)  # Physical Pin 7

# 4. STATION 2 & 4: TURNTABLE, SUGAR, STIR, SEAL
stepper_turntable = stepper_motor([12, 16, 20, 21, 26])

sugar_pump = OutputDevice(6, active_high=False, initial_value=False)
stir_motor = OutputDevice(5, active_high=False, initial_value=False)  # Moved off GPIO 11 (SPI SCLK)
seal_servo = servo(13)


# 5. STATION 3: ICE & PEARL STEPPER DISPENSERS
ICE_STEP, ICE_DIR = 18, 19       # Physical Pins 12, 35
PEARL_STEP, PEARL_DIR = 14, 15   # Physical Pins 8, 10

ice_step = OutputDevice(ICE_STEP)
ice_dir = OutputDevice(ICE_DIR)

pearl_step = OutputDevice(PEARL_STEP)
pearl_dir = OutputDevice(PEARL_DIR)


# 6. GUI 
root = tk.Tk()
root.title("Space Tea")
root.geometry("480x800")

person_detected = False
latest_distance_cm = 999.0
is_dispensing = False
running = True

def run_stepper(step_pin, dir_pin, steps, step_delay=0.0015, forward=True):
    """Spins a STEP/DIR stepper motor for the requested number of steps."""
    if forward:
        dir_pin.on()
    else:
        dir_pin.off()

    for _ in range(steps):
        if not running:
            break
        step_pin.on()
        time.sleep(step_delay)
        step_pin.off()
        time.sleep(step_delay)

def read_hcsr04_cm():
    lgpio.gpio_write(chip, TRIG_PIN, 0)
    time.sleep(0.000002)
    lgpio.gpio_write(chip, TRIG_PIN, 1)
    time.sleep(0.00001)
    lgpio.gpio_write(chip, TRIG_PIN, 0)

    timeout = time.time() + 0.04
    while lgpio.gpio_read(chip, ECHO_PIN) == 0:
        if time.time() > timeout:
            return 999.0

    pulse_start = time.time()
    timeout = time.time() + 0.04
    while lgpio.gpio_read(chip, ECHO_PIN) == 1:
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
    btn_jupiter.config(state=state)
    btn_mars.config(state=state)
    btn_neptune.config(state=state)

def update_ui():
    global person_detected
    if not running:
        return

    if not is_dispensing:
        if latest_distance_cm < 35:
            person_detected = True
            label.config(text=f"Person Detected ({latest_distance_cm:.0f} cm)!\nSelect Your Drink:", fg="green")
        else:
            if person_detected:
                person_detected = False
                label.config(text="Please step closer to the sensor", fg="red")

    root.after(150, update_ui)

def boba_pipeline(chosen_drink):
    global is_dispensing
    is_dispensing = True
    root.after(0, lambda: set_buttons_state("disabled"))

    jupiter_led.off()
    mars_led.off()
    neptune_led.off()

    try:
        # Station 1: Liquid Pump + Drink Indicator LED
        root.after(0, lambda: label.config(text=f"Station 1: pouring {chosen_drink}...", fg="blue"))
        if "Jupiter" in chosen_drink:
            jupiter_led.on()
            jupiter_pump.on()
            time.sleep(3)
            jupiter_pump.off()
            jupiter_led.off()
        elif "Mars" in chosen_drink:
            mars_led.on()
            mars_pump.on()
            time.sleep(3)
            mars_pump.off()
            mars_led.off()
        elif "Neptune" in chosen_drink:
            neptune_led.on()
            neptune_pump.on()
            time.sleep(3)
            neptune_pump.off()
            neptune_led.off()

        # Station 2: Custom Sugar & Index
        root.after(0, lambda: label.config(text="Station 2: adding custom sugar amount...", fg="purple"))
        raw_sugar = read_adc(0)
        sugar_runtime = (raw_sugar / 1023.0) * 4.0
        sugar_pump.on()
        time.sleep(sugar_runtime)
        sugar_pump.off()
        stepper_turntable.turn(90, units='deg', steptype='full', rpm=30)

        # Station 3: Stepper-Powered Ice & Pearl Dispensers
        root.after(0, lambda: label.config(text="Station 3: dispensing ice and pearls...", fg="teal"))
        raw_ice = read_adc(1)
        # Scale potentiometer (0-1023) to 0-600 stepper steps for ice auger/gate
        ice_steps = int((raw_ice / 1023.0) * 600)
        if ice_steps > 0:
            run_stepper(ice_step, ice_dir, steps=ice_steps, forward=True)

        # Fixed 400 steps (~2 full rotations on a 200-step motor) for pearls
        run_stepper(pearl_step, pearl_dir, steps=400, forward=True)

        stepper_turntable.turn(90, units='deg', steptype='full', rpm=30)

        # Station 4: Stir & Seal
        root.after(0, lambda: label.config(text="Station 4: stirring & sealing...", fg="orange"))
        stir_motor.on()
        time.sleep(3)
        stir_motor.off()

        seal_servo.start()
        time.sleep(2)
        seal_servo.stop()

        root.after(0, lambda: label.config(text="Order ready! Good luck with your mission!", fg="green"))
        time.sleep(3)

    finally:
        for dev in (jupiter_led, mars_led, neptune_led, jupiter_pump, mars_pump, neptune_pump, sugar_pump, stir_motor):
            dev.off()
        is_dispensing = False
        root.after(0, lambda: set_buttons_state("normal"))

def start_drink(drink_name):
    if not is_dispensing:
        threading.Thread(target=boba_pipeline, args=(drink_name,), daemon=True).start()

def on_closing():
    global running
    running = False
    time.sleep(0.25)
    lgpio.gpiochip_close(chip)
    for dev in (jupiter_led, mars_led, neptune_led,
                jupiter_pump, mars_pump, neptune_pump,
                ice_step, ice_dir, pearl_step, pearl_dir,
                sugar_pump, stir_motor):
        dev.close()
    root.destroy()

root.protocol("WM_DELETE_WINDOW", on_closing)

label = tk.Label(root, text="Waiting for person...", font=("Arial", 18), fg="red", justify="center")
label.pack(pady=40)

btn_jupiter = tk.Button(root, text="Jupiter (Mango)", font=("Arial", 14),
                        command=lambda: start_drink("Jupiter (Mango)"), height=2, width=20, bg="#ffaa55")
btn_jupiter.pack(pady=15)

btn_mars = tk.Button(root, text="Mars (Strawberry)", font=("Arial", 14),
                     command=lambda: start_drink("Mars (Strawberry)"), height=2, width=20, bg="#ff5555")
btn_mars.pack(pady=15)

btn_neptune = tk.Button(root, text="Neptune (Blueberry)", font=("Arial", 14),
                        command=lambda: start_drink("Neptune (Blueberry)"), height=2, width=20, bg="#55aaff")
btn_neptune.pack(pady=15)

root.update_idletasks()
threading.Thread(target=sensor_worker, daemon=True).start()
root.after(200, update_ui)
root.mainloop()
