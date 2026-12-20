# Microquack build notes

Paths starting with `stl/` are relative to this hardware folder. Run Python commands from the repository root.

Microquack is the V5 design: an STS3215 Microduck with a back battery, inner knee plates and the Pi in the head.

V5 keeps the Microduck layout and adds the STS3215 changes. The back of the torso is only the battery casing, as on the Microduck. It is set up for the parts of a working Open Duck Mini v2: its BNO055, its UBEC, and its servos running straight from the 2S pack ([what carries over](#parts-from-your-open-duck-mini-v2)). The website loads `frontend/models/microquack.glb` (21.1 MB). Every printed part is shown with its cleaned mesh and smooth shading.

## New and changed parts
| Part | Files | Notes |
|---|---|---|
| Battery casing + foot | `stl/battery_casing`, `battery_foot` (2 × 18650, 2S1P) | Slot-in 18650 pack (38.8 × 21.8 × 71 mm cavity). Charger bay above the pack with a USB-C port on the back face (centre y = 162.4 mm). 16 mm button in the screw-on foot. Two M3 screws hold the foot. Four posts on the front face for the Adafruit BNO055 (2472) from Open Duck: 21.59 × 15.24 mm hole pattern, M2.5 × 5 self-tapping screws in Ø2.1 pilots 4.4 mm deep. The plate's original lower PCB rail is cut away to make room for the board. Other IMU boards, such as the BNO055 STEMMA QT (4646) or a BNO085, need different posts. |
| Inner knee plates L/R | `knee_plate_left/right` | They sit on the STS3215 label plateaus, using the far pair of horn-side PA2.0 holes. Use 4 × KA2×4 countersunk self-tapping screws per plate; do not go longer than 4 mm. ±90° knee sweep clearance: 1.29 mm. |
| Head electronics carrier | `head_carrier` | The V4 Pi carrier, raised 2.6 mm. At its V4 height the head-yaw servo and its carrier touched it at about 5° of head roll. Now it is contact-free to 9° and ≥15° (the walk uses 4.7°). It also has a rear extension for the Waveshare Bus Servo Adapter (A): 4 × M2.5 × 6 self-tapping screws, 37 × 28 mm pattern. |
| Head roof | `top_head_shell` | The four support posts are 2.6 mm shorter. Use M2 through bolts: start with M2×22 rear and M2×28 front. The bolt tip must not stick out below the nut pocket. |

## Parts from your Open Duck Mini v2
V5 uses your Open Duck parts wherever they fit. Each joint keeps its Open Duck motor ID (right leg 10–14, left leg 20–24, neck and head 30–33), so the runtime's motor map works without re-flashing the servos.

| Open Duck part | In V5 |
|---|---|
| 14 × STS3215 (7.4 V) | Same IDs. Measure new joint offsets with `find_soft_offsets.py`, because the horns sit in new parts. |
| Pi Zero 2 W + SD card | In the head. Solder the GPIO wires: Dupont plugs don't fit under the roof. |
| Waveshare Bus Servo Adapter (A) | In the head, behind the Pi. Move its jumper caps from B (USB) to A (UART). |
| BNO055 (Adafruit 2472) | On the casing's front face. It needs a new `axis_remap` ([runtime changes](#open-duck-runtime-changes)). |
| 2 × Molicel P30B | Spot-welded with nickel strip into a bare 2S1P pack, matched in charge first. The Open Duck holder doesn't fit the casing. |
| 2S BMS | On top of the cells, if it fits about 38 × 21 mm and 4 mm tall including parts. |
| USB-C charger | Only if it is the 2S (8.4 V) version and fits the bay: up to 30 mm wide, about 22 mm deep, nothing on top taller than its USB-C socket, and the socket lined up with the centred hole. Otherwise order the 2S variant of the [listing](https://www.aliexpress.us/item/3256804573533843.html). |
| HENGE UBEC | Flat on the torso deck, set to 5 V. It feeds the Pi on its own pair up the neck and replaces both of V5's regulators. |
| PLA, TPU, cable sleeve | TPU for the soles, `jaw_soft` and `soft_mouth_top`. The sleeve goes on the neck harness. |

Not used: the cell holder, the barrel jacks, both USB cables (keep one for bench work), the foot switches (V5's feet have no pockets for them), the 9 g antenna servos, the M3 heat-set inserts, the 20 × 32 × 7 bearings and the small power switch. From the expression package, the MAX98357A amplifier and the speaker can use the head's optional audio space, which hasn't been checked against real parts.

New parts to buy:
- **Bearings:** 2 × 25×32×4 (hip yaw), 1 × 16×22×4 (head roll), 3 × 10×15×3 (ankles and head side).
- **Steel parts:** 4 inner caps (1 mm) and 2 keeper shims (0.10 mm), from `stl/steel/`.
- **16 mm button** ([your listing](https://www.aliexpress.us/item/3256807005516210.html)) and a **power-switch module** for it that switches the + side, rated at least 10 A at 8.4 V.
- **Fuse:** an inline mini-blade holder with a 10 A fuse.
- **Servo hub:** a small perfboard with three 3-pin servo sockets.
- **Wire:** 18 AWG silicone for power, 22 AWG for the two neck pairs, 26 AWG for the IMU.
- **Screws:** the ones this guide lists for the knee plates, adapter, IMU, roof, ankle caps and foot.

Measure before printing: your BMS, charger and UBEC against the spaces above, and the BNO055's hole spacing if it isn't an Adafruit board.

## Electronics in the 3D view
Modeled boards (solid in the viewer):
- **Pi Zero 2 W**: on the V4 Pi stand-offs in the head, USB edge facing back toward the adapter. Solder low-profile leads to the GPIO pins: the roof is only 8–12 mm above the header, too low for Dupont housings. 5 V comes from the UBEC in the torso on its own pair.
- **Bus Servo Adapter (A)**: behind the Pi on the carrier extension. Jumper caps on **A** (UART); on Open Duck they sit on B (USB). The DC jack, screw terminal and USB-C face the robot's left, jack toward the front. The roof is 1.4 mm above the screw terminal and about 2 mm above the TX/RX/GND header, so wire both before closing the head. If yours is a clone, check its holes against the 37 × 28 mm pattern before printing.
- **BNO055** (Adafruit 2472): on the casing's front face, inside the torso, upright, long edge left–right, pin row (VIN, 3Vo, GND, SDA, SCL, RST) at the top. Solder the four wires to VIN, GND, SDA and SCL: there is no room in front for Dupont plugs, so cut any header pins short. Its axes are set in software ([runtime changes](#open-duck-runtime-changes)).
- **Pack, BMS, charger and button**: in the casing. The BMS and charger sizes are placeholders. Measure yours: the BMS gets about 38 × 21 mm and 4 mm on top of the cells, and the charger bay is 31 mm wide, 6.4 mm tall and about 22 mm deep.

Allowance boxes (translucent in the viewer) for parts you still have to choose or measure. Each one clears every printed part and servo by at least 1 mm in the rest pose:

| Part | Where | Max size |
|---|---|---|
| Main fuse (inline mini blade) | torso centre, behind the hip-yaw frame, where the pack leads come through the casing front plate (opening at y 124–128) | 16 × 9 × 7 mm |
| Power-switch module | above the fuse, in front of the IMU | 20 × 16 × 7 mm |
| Servo bus hub (perfboard, three 3-pin servo sockets) | between the two hip-yaw servos | 18 × 18 × 8 mm |
| UBEC (yours from Open Duck; HENGE 8A listings give 39 × 21 × 6 mm) | flat on the torso deck, under the top opening (ventilated) | 40 × 24 × 8 mm |

## Optional head audio

V5 lists a speaker and MAX98357A in the [bill of materials](data/bom.json).
The [placement data](data/placement.json) reserves two boxes in the back of the head.
There is no speaker or amplifier mesh, dedicated mount or microphone in this build.
At the original box centres the speaker intersects `part__head_case_clamp_cap` and the
amplifier intersects `part__top_head_shell`. The smaller parts below also intersect at those centres.

For speech, reuse the Open Duck amp if it fits. Try an [Adafruit 3923](https://www.adafruit.com/product/3923)
oval 8 Ω, 1 W speaker. The following layout uses the dimensions of an
[Adafruit 3006 MAX98357A](https://www.adafruit.com/product/3006) without a header or screw terminal.
Current boards ship with the terminal soldered on. Measure the populated board including solder
joints and leads before using these positions. A board with the terminal still fitted needs a new fit check.

All numbers are millimetres in the GLB's rest pose. X points forward, Y up and Z to the duck's right.

| Part | Size X × Y × Z | Suggested centre (X, Y, Z) | Nearest original mesh |
|---|---|---|---|
| 3923 | 20 × 5 × 30 | (−14, 302, 0) | Upper shell, 2.31 mm |
| 3006, low profile | 19.4 × 3 × 17.8 | (−13, 308, 0) | Head carrier, 1.80 mm |

1. Disconnect the battery. Dry-fit the speaker horizontally behind the carrier with its long edge across the head. Support the rim on a removable thin gasket. Keep the diaphragm clear and give its front face an open sound path toward the rear of the shell. Test with the shell closed before deciding on a grille.
2. Place the amp above it on an insulated support. The nominal gap between the boxes is 2 mm. Route the leads alongside them, allow for strain relief and check the shell, clamp and neck travel before fastening. Tape, brackets, wire bends and moving clearances are outside the box test.
3. Use the regulated 5 V supply at the Pi for VIN and a common GND. Wire GPIO18 to BCLK, GPIO19 to LRCLK and GPIO21 to DIN. The two speaker leads go only to the two amplifier outputs. Both outputs are driven. Keep them isolated from ground and the servo supply. See the [Pi wiring guide](https://learn.adafruit.com/adafruit-max98357-i2s-class-d-mono-amp/raspberry-pi-wiring).
4. Configure I²S playback, mute the output and start with a quiet speech clip. Limit playback to the speaker's 1 W rating. The amplifier can deliver 1.8 W into 8 Ω at 5 V and 10% distortion. Check for rattling and Pi supply drops under load, then weigh the added parts before retesting fall recovery. For desktop speech commands use the computer's microphone.

To repeat the geometry check from the repository root, install `trimesh>=4.6` and `python-fcl`, then run
`python hardware/check_audio.py`. To try a different board, enter its measured dimensions in `PARTS`.
The script reads the original GLB and prints intersections and nearest clearances.

## Wiring diagram
[![Wiring diagram](wiring_diagram.svg)](wiring_diagram.svg)

[`wiring_diagram.svg`](wiring_diagram.svg) shows every wire from the terminal where it starts to the terminal where it ends, in the style of your Open Duck drawing. J+ and J− take the place of your WAGO blocks: one splice each, beside the switch module, soldered and heat-shrunk, because V5 reserves no space for WAGOs. It is a schematic. Where each part sits and how the wires run through the robot is in the website's Wiring tab. Its **Show in 3D** checkboxes (Servos, Shells, Frame & other parts) hide the rest of the robot, so only the electronics, the allowance boxes and the wires remain.

## Power: 2S straight to the servos, as on Open Duck
**Decision: 2S.** If your Open Duck charger isn't a 2S board, order the **2S version** of the USB-C charger listing. The 4S board charges to 16.8 V and must not be used on this pack.

**Servo voltage.** Feetech's own page for the STS3215 C001 gives a 6–7.4 V operating range and a 2 A stall current at 6 V. A full 2S pack is 8.4 V, above that figure, but your Open Duck already runs these servos straight from 2S. V5 now does the same and has no servo regulator:

```
2S1P pack (2 x P30B) -> 2S BMS -> fuse -> power-switch module (16 mm button) -> switched 2S (6.0-8.4 V)
  |- bus hub (torso) -> neck chain 30-33, right leg 10-14, left leg 20-24
  |- UBEC on the torso deck, set to 5 V -> its own pair up the neck -> Pi pins 2 (5 V) and 6 (GND)
  '- thin pair up the neck -> adapter screw terminal (its logic only)
Pi UART: pins 8 TXD, 10 RXD, 14 GND -> adapter TX/RX/GND header -> port 1 -> ID 33 -> 32 -> 31 -> 30 -> hub
Pi I2C: pins 1 (3.3 V to VIN), 3, 5, 9 -> neck harness -> BNO055 on the casing front
```

- **Remove the V+ wire from the cable between adapter port 1 and servo 33.** The adapter passes its input straight to its ports, so they sit at pack voltage; the servos get their power from the hub.
- All servo current comes from the hub. None goes through the adapter (Waveshare rates it 5 A) or through the thin neck pairs.
- **UBEC:** set its jumper to 5 V and measure the output before you connect it to the Pi's 5 V pin; 6 V there can damage the Pi. Listings give a 7 V minimum input, so the Pi may shut off near empty, as on your Open Duck.
- **To stay within Feetech's range**, a 7.0 V servo regulator (6.0–8.4 V in, at least 10 A, low dropout) can go between the switch and the hub. V5 no longer reserves a space for one: the UBEC now uses the deck space.
- **Button:** its contacts are rated 3 A. They switch only the power-switch module's control input, never the servo current. Use a push-on/push-off (soft-latching) module for a momentary button, or a MOSFET switch module for a latching one, rated at least 10 A at 8.4 V. The module must switch the + side: every ground in this wiring goes straight to P−, so a module that switches − would leave the robot on. The LED (rated 5 V) runs from the switched rail through a series resistor; start with 330 Ω.
- **Wire sizes:** 18 AWG silicone for the pack, fuse, switch and hub, and the UBEC input; 22 AWG for the two neck pairs; 26 AWG for the I2C wires, with SDA and SCL each twisted with a ground.
- **Fuse:** rate it at or below both the BMS continuous rating and the wire rating, for example 10 A.
- Charge with the robot off. A hard power-off doesn't shut Linux down, so shut the Pi down first.

## Pi setup for the bus adapter and IMU
Your Open Duck's SD card already has the runtime and the I2C setup. On it:
1. `sudo raspi-config` → Interface Options → Serial Port: no login shell, serial port hardware on.
2. In `config.txt` (`/boot/firmware/config.txt` on current Raspberry Pi OS) add `dtoverlay=miniuart-bt` and reboot. This puts the full UART on GPIO14/15 as `/dev/serial0`, which the servos' 1 Mbit/s factory baud rate needs. Bluetooth moves to the mini UART, so your Xbox controller keeps working. Don't use `disable-bt`: it turns Bluetooth off. Raspberry Pi says the mini UART suits only low-bandwidth Bluetooth devices. A gamepad should be fine, but this is untested.
3. Waveshare's wiring page says to connect TX–TX and RX–RX with the jumpers on A. If the servos don't answer, swap the two wires.
4. Waveshare doesn't state the header's logic level. Before you connect the header to the Pi, power the adapter on its own and measure its TX and RX pins to GND. Both must read 3.3 V or less; the Pi's GPIO pins are not 5 V tolerant.
5. BNO055 over I2C: keep the settings that work on your Open Duck (address 0x28). The run through the neck is about 35 cm, so check for read errors before using it for balance. If you see some, try a lower `dtparam=i2c_arm_baudrate`.

## Open Duck runtime changes
V5 runs Open Duck's runtime ([v2 branch](https://github.com/apirrone/Open_Duck_Mini_Runtime/tree/v2)) with these changes:

1. **Serial port.** The runtime opens `/dev/ttyACM0`, the adapter over USB. Change it to `/dev/serial0`:
   - the defaults in `rustypot_position_hwi.py` (most scripts use it) and `v2_rl_walk_mujoco.py`;
   - the hard-coded port in `check_voltage.py` and `configure_all_motors.py`;
   - `configure_motor.py` takes `--port /dev/serial0` instead.

   From the runtime folder, this changes them all:
   ```sh
   grep -rl /dev/ttyACM0 --include=*.py . | xargs sed -i 's#/dev/ttyACM0#/dev/serial0#g'
   ```
2. **IMU axes.** The BNO055 now stands upright on the casing front, so neither remap in `raw_imu.py` fits. Open Duck's policy reads the gyro and accelerometer straight after the chip's remap, in the frame of the simulation's `imu` site: x forward, y left, z up.
   - Copy `runtime/find_imu_remap.py` to the Pi, stop the walking runtime and run it. It takes three still poses (upright, on its back, on its right side), tests how the chip reads its remap registers, and prints the `axis_remap` lines.
   - Put them in the `else` branch of `raw_imu.py`, and set `imu_upside_down` to false in `duck_config.json` (false is also the default when the key is missing).
   - Check the result with `python find_imu_remap.py --show …` and the tuple it printed. Upright, z reads about +9.8; on its back, x; on its right side, y.
   - The script's maths passes `--selftest` (all 24 mounts and four possible register readings, with tilt and noise), but it hasn't run on a real BNO055.
3. **IMU calibration.** Run `raw_imu.py`'s calibration again after setting the remap. It writes `imu_calib_data.pkl`.
4. **Foot contacts.** The walking policy reads the foot switches (GPIO 22 and 27) as inputs. V5's feet have no switches, so those inputs always say the feet are off the ground. The pre-built image also picks its startup mode from the feet; start modes over SSH instead.
5. **Policy and simulation.** Open Duck's trained policy and standing pose (`init_pos`) are fitted to Open Duck's body, so Microquack needs its own.
   - The MuJoCo model for training is in `sim/` (see the README). Its masses, servo parameters and some joint ranges are estimates: weigh the sub-assemblies, identify one servo, and measure the ranges, then edit `sim/glb_to_mjcf.py` and regenerate.
   - Its `imu` site sits on the BNO055 chip, unrotated: `pos="-0.032 0 0.020"` in the trunk body. That is about (−32, 140, 0) mm in the assembly frame; the trunk origin is at y 120.
   - When you train, drop the foot-contact inputs or add switches to the feet.
6. **`duck_config.json`:** turn the `expression_features` off (the speaker and camera on if you fit them) and enter the `joints_offsets` you measured.

## Print files
`stl/` holds the 42 files to print, each as STL and 3MF. That makes 43 pieces, because the ankle keeper base is printed twice. The files are laid flat. Their orientation is a suggestion, except for the shins, which use the checked broad-side-down orientation. Check supports in your slicer. `stl/manifest.json` lists every file to print or cut, with its material, count and size; the website's Parts tab reads it.

All 43 pieces are also laid out on seven plates in one Bambu Studio project, `stl/print_plate/microquack_plates.3mf`. It starts on a P2S 0.4 nozzle, 0.20mm Standard, Textured PEI. Filament 1 is PLA Basic and filament 2 is TPU 95A HF, which only plate 7 uses. Plate 1 has no supports; the other plates have tree supports switched on per part. Change the printer in Bambu Studio and the plates follow. `python hardware/make_bambu_plates.py` rebuilds the project through Bambu Studio's command line; `--slice` also slices every plate as a check.

| Plate | Parts | Supports | Time | Filament |
|---|---|---|---|---|
| 1 Flat parts | `head_carrier`, `face_part`, both knee plates, `noenoeil`, both hip-yaw bearing keepers, `jaw_servo_retainer`, both neck bridges, 2 × `ankle_keeper_base` | none | 1 h 36 | 45 g PLA |
| 2 Head roof + neck | `top_head_shell`, `head_yaw_roll_carrier`, `neck_pitch_fork`, `head_case_clamp_cap`, `m12_lens_holder` | tree | 7 h 26 | 142 g PLA |
| 3 Head base + jaw | `bottom_head_shell`, `jaw`, `motor_support` | tree | 6 h 24 | 139 g PLA |
| 4 Torso + battery | both shells, `trunk_base`, `battery_casing`, `battery_foot` | tree | 5 h 16 | 119 g PLA |
| 5 Hips + thighs | trunk bearing frames, yaw-roll links, hip links, upper legs (left and right) | tree | 3 h 15 | 72 g PLA |
| 6 Feet + ankles + shins | feet, ankles, shins (left and right) | tree | 5 h 16 | 113 g PLA |
| 7 TPU | both soles, `jaw_soft`, `soft_mouth_top` | tree, except the mouth | 2 h 07 | 58 g TPU |

Times and weights are Bambu Studio's estimates for the P2S: about 31 hours, 630 g of PLA and 58 g of TPU in all.

- Every file is watertight, a single body, and has 0 non-manifold edges.
- Faces: 1.75 M → 0.86 M. Slivers: 109 k → 40 k. Zero-area faces: 15,241 → 143.
- Volume changed by at most 0.011 %.
- Print `jaw_soft`, `soft_mouth_top` and the soles in TPU.

Three choices for the printed set:
- **Steel, not printed.** The source assembly makes the two ankle and the two hip-yaw bearing inner caps from 1 mm steel. Their DXF profiles, STEP files and a cut list are in `stl/steel/` (two of each).
- **Ankle outer keepers.** The one-piece keeper has a 0.55 mm lip, below the 0.8 mm minimum for a 0.4 mm nozzle. Print `ankle_keeper_base` twice and put one 0.10 mm steel shim (`stl/steel/ankle_keeper_shim_0p10mm.dxf`) under each. That gives the original 1.70 mm stack. A 0.10 mm shim is thinner than most sheet cutters handle, so order it from a shim maker.
- **Shins: the R3.1 version.** Its four pilot holes sit on a 3.1 mm radius and leave a 1 mm web. The R3.4 original left 0.70 mm and failed the wall check. Use the R3.1 shins only with the R3.1 steel ankle caps. PA1.6×4 screws give 3 mm of thread; PA1.6×5 leaves only 0.05 mm before the screw bottoms out.

The 3D model still shows the one-piece keepers and the caps; selecting them gives these files.

## Checks and what is not verified
These were checked during design; the check scripts are not part of this repo:
- The website's electrical data: every modeled board exists in the model, no allowance box overlaps a board, and each of the 14 servos sits on exactly one bus segment. No regulator is left, the switch feeds the hub directly, the UBEC feeds Pi pins 2 and 6, and the UART route uses `miniuart-bt`.
- The wiring diagram: each of the site's 40 wiring routes has at least one wire in it, and it names no route the site doesn't have. Its one extra wire is the switch module's ground.
- BNO055 fit, checked on the meshes:
  - the board touches only its four posts and stays at least 1.3 mm from the casing elsewhere;
  - its chip, crystal, regulator and pads clear everything by more than 1 mm;
  - the pilots are 4.4 mm deep;
  - the UBEC box clears every printed part and servo by more than 1 mm.

In this repo:
- `python runtime/find_imu_remap.py --selftest`: 480 simulated runs give the right remap (24 mounts, four register readings, up to 20° of tilt, noise), and wrong poses are refused.
- `python hardware/make_bambu_plates.py --slice` slices all seven plates.
Not verified:
- The switch module, fuse holder and hub still have to be chosen, and your BMS, charger and UBEC measured. Their boxes are maximum sizes.
- Cable paths through the neck and hips are schematic.
- The remap script hasn't run on a real BNO055.
- `miniuart-bt` hasn't been tried with your controller.
- There is no current, heat or battery-life test.

## Sources
- Feetech STS3215 C001 operating range and stall current: [Feetech wiki](https://ftservo.github.io/ftservo-wiki/products/models/st-3215-c001/main/).
- Waveshare Bus Servo Adapter (A): [product docs](https://docs.waveshare.com/Bus_Servo_Adapter_A), [FAQ](https://docs.waveshare.com/Bus_Servo_Adapter_A/FAQ) (5–8.4 V input, 2S, 5 A, no regulator, 1 Mbit/s factory baud), [wiring example](https://docs.waveshare.com/Bus_Servo_Adapter_A/Product-Wiring-Example) (jumper A for UART, TX–TX and RX–RX).
- [Adafruit BNO055 guide](https://learn.adafruit.com/adafruit-bno055-absolute-orientation-sensor) and [board files](https://github.com/adafruit/Adafruit-BNO055-Breakout-PCB) (outline and hole patterns for the casing posts); [Raspberry Pi Zero 2 W](https://www.raspberrypi.com/products/raspberry-pi-zero-2-w/).
- Open Duck Mini v2: [BOM](https://docs.google.com/spreadsheets/d/1gq4iWWHEJVgAA_eemkTEsshXqrYlFxXAPwO515KpCJc/edit?usp=sharing), [runtime, v2 branch](https://github.com/apirrone/Open_Duck_Mini_Runtime/tree/v2) (`raw_imu.py`, `duck_config.py`, `v2_rl_walk_mujoco.py`), [simulation model](https://github.com/apirrone/Open_Duck_Playground) (its `imu` site sits unrotated in the base body: x forward, y left, z up).
- `miniuart-bt`: [Raspberry Pi overlay notes](https://github.com/raspberrypi/firmware/blob/master/boot/overlays/README).
- HENGE 8A UBEC listings (39 × 21 × 6 mm, 7–25.5 V in, 5 V/6 V jumper): [UpgradeRC](https://upgraderc.com/products/5v-6a-or-6v-6a-2-6s-lipo-6-16-cell-ni-mh-ubec-bec-jmt), [Qwinout](https://qwinout.com/products/henge-8a-ubec-output-5v-6v-6a-8a-max-12a-inport-7v-25-5v-2-6s-lipo-6-16-cell-ni-mh-input-switch-model-bec-for-rc-drone).
- Your listings: [charger](https://www.aliexpress.us/item/3256804573533843.html) (order the 2S variant), [16 mm button](https://www.aliexpress.us/item/3256807005516210.html).
- Website data: `hardware/data/placement.json` and `hardware/data/electronics.json` hold the board positions and wiring routes the site draws.
