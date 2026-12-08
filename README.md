# Space Tea 

Space Tea is a staff-free, automated cosmic bubble tea stand built on a **Raspberry Pi 5** (`GPIO.BCM`). 
When a customer approaches, an ultrasonic sensor triggers a welcome greeting on the **OLED GUI**, analog potentiometer dials customize sugar and ice levels, and a multi-station 
turntable coordinates pumps, stepper dispensers, status LEDs, and a stirring/sealing servo arm to assemble a **Mars** or **Neptune** drink.

---

# 1. Team & Engineering Roles

* **Liam** — Built the multi-station rotating turntable and the articulating servo arm that stirs and seals the drink before pickup.
* **Tim** Modeled and 3D-printed the main frame, ice/pearl dispenser apparatus, screen holder, and protective housing for the LEDs and distance sensor; wired and plumbed the three MOSFET-controlled water pumps.
* **Erica** Wired and programmed the HC-SR04 proximity sensor, Mars/Neptune status LEDs, OLED display + GUI, MCP3008 analog dial interface, and the shared-bus DRV8833 stepper motor control system.

---

## 2. Hardware Overview

* **Controller:** Raspberry Pi 5 (Raspberry Pi OS, Python 3)
* **User Interface:** OLED Display running a graphical user interface (GUI) + Red (Mars) and Blue (Neptune) LEDs (`220Ω` series resistors)
* **Customer Sensors:**
  * **HC-SR04** Ultrasonic Distance Sensor (`1kΩ` + `2kΩ` voltage divider on `ECHO`)
  * **MCP3008** 10-bit ADC (hardware SPI0) + 2× `10kΩ` Potentiometers (Sugar & Ice dials)
* **Motion & Actuators:**
  * 5× Bipolar Stepper Motors + 5× **DRV8833** Dual H-Bridge Drivers (Turntable, Left Ice Dispenser, Right Pearl Dispenser)
  * 1× Servo Motor (Stirring & Sealing Arm)
  * 3× DC Water Pumps + 3× N-Channel MOSFETs 
* **Power Architecture:**
  * Raspberry Pi 3.3V for logic/MCP3008/potentiometers and 5V for the HC-SR04 sensor
  * External 9V battery pack for the DRV8833 stepper drivers and three DC water pumps
  * Shared **Common Ground** rail connecting the Raspberry Pi, driver boards, MOSFET sources, and external battery negative terminals

---

## 3. Complete Wiring Pinout (`GPIO.BCM`)
Shown in complete circuit diagram 

> **Safety Check:** Never connect external motor or pump battery positive wires to the Raspberry Pi.
> Always verify that `ECHO` passes through the `1kΩ`/`2kΩ` resistor divider so `GPIO 17` receives `~3.3V` rather than `5V`.

---

## 4. Software Installation & Setup

1. **Enable Hardware SPI (for the MCP3008 ADC):**
   ```bash
   sudo raspi-config

Gemini was used to generate test files and the main code sequence, but debugging was done manually in conjunction with gemini.
