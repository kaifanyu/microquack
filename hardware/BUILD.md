# Microquack build notes

Paths starting with `stl/` are relative to this hardware folder. Run Python commands from the repository root.

This is **E5**: the V5 Microduck layout with STS3215 servos and the Pi in the head, with the battery and wiring of a working Open Duck Mini v2. Its 2 × 18650 holder sits in the duck's back, three WAGO connectors join the wires and one slide switch turns everything on and off.

**E5 is still being improved and nothing has been printed yet.** The holder, BMS, charger and switch are drawn from estimated sizes. Measure yours against the [table](#measure-before-printing) first.

- [Parts](#parts-from-your-open-duck-mini-v2) · [Measure before printing](#measure-before-printing) · [Back module](#back-module) · [IMU mounting](#imu-mounting)
- [Wiring](#wiring) · [Assembly order](#assembly-order) · [Jaw servo](#jaw-servo) · [Head audio](#head-audio)
- [Pi setup](#pi-setup-for-the-bus-adapter-and-imu) · [Runtime changes](#open-duck-runtime-changes) · [Print files](#print-files) · [What is checked](#checks-and-what-is-not-verified)

The website shows this version in 3D: slide to pull it apart, click a part to inspect it alone. The model is `frontend/models/microquack-e5.glb`.

## Parts from your Open Duck Mini v2
Each joint keeps its Open Duck motor ID (right leg 10–14, left leg 20–24, neck and head 30–33), so the runtime's motor map works without re-flashing the servos.

| Open Duck part | In Microquack |
|---|---|
| 14 × STS3215 (7.4 V) | Same IDs. Measure new joint offsets with `find_soft_offsets.py`, because the horns sit in new parts. |
| Pi Zero 2 W + SD card | In the head. Solder the GPIO wires: Dupont plugs don't fit under the roof. |
| Waveshare Bus Servo Adapter (A) | In the head, behind the Pi. Move its jumper caps from B (USB) to A (UART). |
| BNO055 (Adafruit 2472) | On the casing's front face. It needs a new `axis_remap` ([runtime changes](#open-duck-runtime-changes)). |
| 2 × 18650 holder with two Molicel P30B | In the back casing. It slides in from below. |
| 2S BMS | On a printed cradle under the torso deck, in front of the IMU. |
| 2S USB-C charger | In the bay above the holder, port in the duck's back. It must be the 2S (8.4 V) version; the 4S one charges to 16.8 V. |
| Slide switch | In the casing, above the USB-C port. |
| WAGO connectors | In the battery foot: 2 × 221-413 (three slots) and 1 × 221-415 (five slots). |
| HENGE UBEC, set to 5 V | On a printed tray on the torso deck. It feeds the Pi, the jaw servo and the amplifier. |
| MAX98357A amplifier (Adafruit 3006) | In the head, on the speaker bracket. |
| PLA, TPU, cable sleeve | TPU for the soles, `jaw_soft` and `soft_mouth_top`. The sleeve goes on the neck harness. |

Not used: the barrel jacks, both USB cables (keep one for bench work), the foot switches (these feet have no pockets for them), the 9 g antenna servos, the M3 heat-set inserts and the 20 × 32 × 7 bearings.
New parts to buy:
- **Bearings:** 2 × 25×32×4 (hip yaw, 6705ZZ size) and 3 × 10×15×3 (both ankles and the jaw's right side). Check that the small ones are **3 mm** wide: the common 6700ZZ is 4 mm and doesn't fit. The 16×22×4 bearing on older lists isn't used: no E5 part has a seat for it.
- **Steel parts:** 4 inner caps (1 mm) and 2 keeper shims (0.10 mm), from `stl/steel/`.
- **Jaw servo:** 1 × [TowerPro SG92R](https://www.towerpro.com.tw/product/sg92r-7/) with its four-arm horn and horn screw.
- **Speaker:** 1 × [Adafruit 3923](https://www.adafruit.com/product/3923), 8 Ω, 1 W, with 0.5 mm foam, 2 × KA2×6 round-head self-tapping screws and a cable tie up to 3 mm wide.
- **Wire:** 18 AWG silicone for battery power, 22 AWG for the charger, the UBEC and its 5 V pair, 26 AWG for the IMU.
- **Camera:** 1 × Raspberry Pi Camera Module 2, a 200 mm camera ribbon (22 to 15 pins), 4 × M2.5×8 countersunk self-tapping screws, 2 × M2×6 screws and nuts.
- **Screws:** the website's parts list has the ones this design adds. The [assembly order](#assembly-order) gives the count at every joint.

## Measure before printing

| Part | Drawn as | It fits if yours is |
|---|---|---|
| 18650 holder | 77.5 × 41 × 21 mm | up to 78.2 × 42.4 × 21.8 mm |
| 2S BMS | 38 × 21 × 4 mm | about 38 × 21 mm. Some are about 40.6 mm long and won't fit this cradle. |
| USB-C charger | 22 × 20 mm board | up to 30 mm wide, about 22 mm deep, nothing taller than its USB-C socket. Some are about 38 mm long and won't fit this bay. |
| Slide switch | 17.3 mm long plate, 10.6 mm deep | the same size, with a slider that reaches through the slot |
| UBEC | 35 × 20 × 5.8 mm (HENGE 4 A, from shop listings) | 19.5 to 20.5 mm wide and up to 40 mm long. Point the jumper pins to the back: the front ones would hit the neck servo. The ferrite ring on the output wires doesn't go in the tray; tie it down clear of the neck. |
| BNO055 | Adafruit 2472, holes 21.6 × 15.24 mm | the Adafruit board. The STEMMA QT version (4646) and the BNO085 need different posts. |
| Speaker | 30 × 20 × 5 mm, corners about 6 mm (estimated) | the Adafruit 3923. For another one, change `SPK` in `experimental/E5/speaker.py`. |
| Amplifier | 19.4 × 17.8 mm board, 10 mm screw terminal (estimated) | the Adafruit 3006. |
| Servo plug at the ankle (IDs 14 and 24) | 8.9 × 3.9 mm | no more than 5 mm above the servo's face, wire bend included. At 8 mm it rubs on the ankle's rim once the ankle turns past about 5°. |
| Jaw shaft and its bearing | shaft 9.5 mm, bearing 10 × 15 × 3 mm | the printed shaft slides into the bore by hand. Sand it lightly if it is tight. |

Print `experimental/E5/fit_gauge.stl` first and slide your holder into it. To change a size, edit `experimental/E5/build_e5.py` and follow [its README](experimental/E5/README.md).

## Back module
The battery casing, foot, holder, charger, switch, WAGOs and IMU come together on the bench as one module. Four PA2×6 screws through the torso deck hold it.

| Printed part | What it does |
|---|---|
| `battery_casing` | Holds the holder, the charger (slides in from the front) and the switch (drops in from the top). The IMU posts are on its front face. |
| `battery_foot` | Closes the casing from below with two M3×10 screws and holds the three WAGOs. |
| `bms_cradle` | Holds the BMS under the deck, in front of the IMU. |
| `ubec_tray` | Holds the UBEC on the deck. Two PA2×8 screws go through the tray and the deck into the BMS cradle. |
| `trunk_base`, `left_shell`, `right_shell` | Screw holes for the module, and an opening for the port and switch. |

To change the cells, undo the foot's two screws, lower the foot and slide the holder out. The shells and legs stay on.

## IMU mounting
There is **no separate support plate**. The BNO055 screws straight onto four posts that are part of `battery_casing`'s front face:

- four M2.5×5 self-tapping screws, driven from the front;
- posts 5 mm across, with Ø2.1 pilots 4.4 mm deep. About 3.4 mm of each screw grips the plastic;
- the board stands upright, long edge left–right, pin row (VIN, 3Vo, GND, SDA, SCL, RST) at the top.

**Fit the IMU and solder its four wires before the module goes onto the torso.** After that the hip servos and the BMS cradle are in the way of the screwdriver. To reach it later, take the back module off. There is no room for Dupont plugs, so cut any header pins short. Tighten gently: these are screws in printed plastic. The casing is rigid and bolted to the torso, so the IMU moves with the body.

## Wiring
[![Wiring diagram](wiring_diagram.svg)](wiring_diagram.svg)

Read **Power flow** for the positive supply and **Returns** for ground, the cell tap and the charger. **Pi pinout** and **Servo bus** show the signals. The drawing uses a nominal 7.2 V pack and example loads. In Workbench → Wiring, change the voltage and loads to recalculate. Readings are estimates with the switch on and USB-C unplugged. The power side follows your working Open Duck drawing.

| From | To |
|---|---|
| Holder red, 8.4 V full | BMS B+ |
| Holder blue, 4.2 V midpoint when full | BMS BM |
| Holder black, 0 V | BMS B− |
| **WAGO 1, battery +** (221-413) | charger BAT, BMS P+, switch centre pin |
| **WAGO 2, switched +** (221-413) | switch outer pin, servo adapter +, UBEC IN+ |
| **WAGO 3, common −** (221-415) | BMS P−, charger GND, servo adapter −, UBEC IN−; one slot free |
| UBEC 5 V and GND | splice in the head: Pi pins 2 and 6, jaw servo red and brown, amplifier VIN and GND |

The switch's third pin stays free. With the switch off, only the BMS and the charger stay connected, so it turns the whole duck off and you can still charge.

**Servo cables.** The original Open Duck sketch omits the cables. The E5 drawing shows a proposed split. The adapter has two servo ports, wired in parallel:
- port 1 → 33 → 32 → 31 → 30 → right leg 10 → 11 → 12 → 13 → 14;
- port 2 → its own cable down the neck → left leg 20 → 21 → 22 → 23 → 24.

Use normal 3-wire cables with V+, GND and DATA all connected.

The two windows in each upper leg expose both sockets of IDs 12 and 13 on the right and 22 and 23 on the left. Route the short link between the windows on the smooth outer face. The trunk base has relief for IDs 10 and 20. Wiring → 3D wiring shows the proposed sockets. A and B label the two positions on each case in the model. Check pin orientation on the actual hardware.

The 3 mm cable model still contacts the torso during sitting and rising on P2 → 20 and 30 → 10. Check the fit, slack and strain relief by hand before powered motion. The smooth face has no built-in cable retention.

**[Pi Zero 2 W header](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html#gpio).** Look at the component side with HDMI to the left and GPIO to the right. The square pad at the top left of the header is physical pin 1. Odd pins are on the left and even pins on the right. GPIO names use BCM numbering.

| Connection | Physical pins on the Pi | Other end, in order |
|---|---|---|
| Regulated power | 2 (5 V), 6 (GND) | Head splice T+, T− |
| [BNO055](https://learn.adafruit.com/adafruit-bno055-absolute-orientation-sensor/python-circuitpython) | 1 (3.3 V), 3 (GPIO2), 5 (GPIO3), 9 (GND) | VIN, SDA, SCL, GND |
| Waveshare Bus Servo Adapter (A) | 8 (GPIO14 TXD), 10 (GPIO15 RXD), 14 (GND) | TX, RX, GND with jumpers on A |
| SG92R jaw | 33 (GPIO13) | Orange PWM wire |
| MAX98357A amplifier | 12 (GPIO18), 35 (GPIO19), 40 (GPIO21) | BCLK, LRC, DIN. Its 5 V and ground come from the head splice. |

The camera uses the separate CSI connector and a 200 mm ribbon, folded as described under [camera](#camera). Lay it in before the amplifier wires A01, A02 and A03. The two speaker wires connect to the amplifier outputs.

**Cut lengths.** First trial lengths, with slack to slide the holder out. Cut one, try it, then cut the rest.

| Wire | mm | Wire | mm |
|---|---|---|---|
| Holder + and − → BMS | 80 | WAGO 2 → servo adapter + | 385 |
| Holder middle → BMS | 140 | WAGO 3 → servo adapter − | 370 |
| BMS P+ → WAGO 1 | 95 | WAGO 2 → UBEC IN+ | 145 |
| BMS P− → WAGO 3 | 85 | WAGO 3 → UBEC IN− | 135 |
| Charger BAT → WAGO 1 | 160 | UBEC 5 V / GND → head splice | 175 / 180 |
| Charger GND → WAGO 3 | 135 | Splice → Pi pin 2 / pin 6 | 105 / 100 |
| WAGO 1 → switch, switch → WAGO 2 | 165 each | Splice → jaw servo | 20 |
| Pi pin 12 / 35 / 40 → amplifier | 150 / 160 / 165 | Splice → amplifier VIN, GND | 95 each |
| Amplifier + → speaker | 35 | Amplifier − → speaker | 30 |

The amplifier and speaker lengths come from drawn paths, not from a checked model.

Before the cells go in:
- **Switch rating.** All servo, Pi, jaw and amplifier current goes through the slide switch. Small slide switches like the one drawn are often rated about 0.5 A, while one STS3215 can draw 2 A when it stalls. Check yours; if it gets warm, use a bigger one.
- **No fuse.** As in your drawing, the BMS is the only protection against a short. Insulate every solder joint and tug every wire in its WAGO.
- **Adapter limit.** Waveshare's schematic marks the servo ports 6 A max. All 14 servos share that.
- **Servo voltage.** Feetech lists 6–7.4 V for the STS3215 C001. Full cells give 8.4 V, as on your Open Duck.
- **UBEC.** The HENGE 4 A has a 5 / 6 / 7.4 V jumper. Set it to 5 V and measure 5.0–5.25 V before you solder it to the Pi. Listings give a 7 V minimum input, so the Pi may shut off near empty.
- **Shutdown.** Shut Linux down before you slide the switch. Charge with the switch off.

## Assembly order
This order was checked on the 3D model: each part has to slide into place past everything already fitted, and a screwdriver has to reach every screw. **Nothing gets trapped if you keep this order.** Wires and the soft parts weren't in the check.

Two rules avoid most trouble:
- **Screws into servo horns are M3×6.** M3×8 comes out of the back of the horn and touches the servo. The right side of the neck is the exception.
- **Horn first, link second.** Fix each horn to its servo with the centre screw, then screw the printed part to the horn. The printed parts cover the centre screw.
- **Find each servo's middle position before you fit its horn.** You can't turn the horn afterwards without taking the joint apart.

### 1. Legs, one at a time
1. Put both servos into the thigh (`upper_leg`) and fix them with 8 × PA2×6 from outside. Fit both horns and their centre screws.
2. Screw on the knee plate: 4 × KA2×4 countersunk. Don't go longer than 4 mm.
3. Fit the horn to the **ankle servo**. Angle the shin into the ankle, then slide the servo in from the front.
4. Fix the shin to the servo with 4 × PA2×6 from the inside of the leg. The ankle's two notches let the screwdriver reach the lower pair. Fix the ankle to the horn with 4 × M3×6.
5. Now add the foot (one M2.6×8 self-tapping screw from above) and the sole. Don't fit the foot earlier: it blocks the ankle servo.
6. Press in the ankle bearing. Add the steel inner cap with 4 × PA1.6×4, then the shim and outer keeper with 2 × PA2×5.
7. Screw the lower leg to the knee horn (4 × M3×6) and the hip link to the hip-pitch horn (4 × M3×6).

### 2. Torso
1. Push both hip-yaw servos up under `trunk_base`, 4 × PA2×6 each from above. Fit the horns and centre screws from below.
2. For each side, put the 25×32×4 bearing into the bearing frame, add the keeper (3 × PA2×5) and lay the steel cap on the bearing. Push the unit up under the deck and fix it with 2 × PA2×6 from above.
3. Bring the yaw-roll link up from below: 4 × M3×6 through the link and cap into the yaw horn.
4. Slide the hip-roll servo into the link from the front, 4 × PA2×6 from behind. Fit its horn and centre screw.

Do all of this before the back module goes on: it covers the screws behind the hip-roll servos, and the UBEC tray covers some of the deck screws.

### 3. Back module, on the bench, without cells
1. Screw the [IMU](#imu-mounting) to the casing. Its four wires must already be soldered.
2. Slide the charger in from the front and drop the switch in from the top, both with their wires soldered.
3. Solder the holder's three wires and the two P wires to the BMS. Leave it hanging.
4. Put the three WAGOs into the foot and connect the [wires](#wiring). Include the long pair for the head and the pair for the UBEC.
5. Slide the empty holder in from below and close the foot: 2 × M3×10 from below.

### 4. Back module onto the torso
1. Push the module onto the deck from behind, 4 × PA2×6 from above. PA2×8 would go through the bottom of the hole.
2. Put the BMS into its cradle and push the cradle up under the deck.
3. Lay the UBEC tray on the deck and drive 2 × PA2×8 through the tray and deck into the cradle. Put the UBEC in with its jumper pins to the back and strap it down.

### 5. Head
1. Put `motor_support` under the head-roll servo, add the clamp cap and tighten the 2 × M3×30 bolts with nuts.
2. Angle the roll horn in and fix its centre screw. Angle the head yaw-roll carrier onto the horn, 4 × M3×6. Both need a **hex key no longer than 40 mm**.
3. Put the head-yaw servo into the carrier, 4 × PA2×6 from above.
4. Fit the [jaw servo](#jaw-servo) and its retainer with 4 × M2×8, then the bottom shell with 4 × M3×10 from above. They cut their own thread in 2.5 mm holes: go slowly and stop when they are snug. **Put the [speaker and amplifier](#head-audio) into the bottom shell first**: the bracket can't go in or come out once the shell is on.
5. Angle the jaw in while the jaw servo has **no horn** on it. In the model it only goes in by pressing against the bottom shell, so try this by hand right after printing, before you fit anything else. Bring the jaw bearing in from below, inside the head, and push it over the jaw's right shaft into its seat until it stops at the shoulder. Lay the 12 mm washer against the end of the shaft, hold the M3 lock nut behind it with long-nose pliers and drive the M3×12 screw in from outside the jaw. Stop when it is snug: the washer presses on the shaft and leaves the bearing about 0.2 mm, so the jaw must still turn freely. Then centre the servo and fit its horn as described under [jaw servo](#jaw-servo).
6. Screw the yaw horn to the neck fork with 4 × M3×6 from below. Push the fork onto the head-yaw servo and fix the centre screw from below.

### 6. Neck
1. Join the two neck servos with the front bridge (4 × PA2×3) and the rear bridge (4 × PA2×5). In the model the servo's front holes are only 1.5 mm deep, so measure them first. Fit the horns and idlers on both servos; each idler takes one PA3×5 pan-head self-tapping screw with a 7 × 0.5 mm M3 washer in its centre.
2. Push the neck up into the fork: 4 × M3×6 on the left, 4 × M3×8 with 0.5 mm washers on the right.
3. Run the head wires up the neck: the adapter pair, the UBEC pair, the four IMU wires and the second servo cable. Leave a loop at each neck joint.
4. Lower the neck and head over the open torso.

### 7. Close it up
1. Fit the left and right shells from the sides. They rub on the hip bearing keepers, so flex them a little. Fix each into the neck (left 4 × M3×6, right 4 × M3×8 with 0.5 mm washers) and into the deck (2 × PA2×8).
2. Slide the legs onto the hip-roll horns, 4 × M3×6 each from the front.
3. Press the four M2 nuts into the underside of the head carrier plate and fit the plate. Fix the Pi and the servo adapter on it with 4 × M2.5×6 self-tapping screws each, from above. Connect the head wires: the adapter's screw terminal and UART header can't be reached once the roof is on.
4. Put the [camera](#camera) on the back of the face on the bench, fit the face with it, connect and fold the ribbon, then fit the top shell. The [head roof](#parts-in-the-head-and-legs) bolts go in from above.
5. Open the jaw to 30° and drive 3 × M3×12 from below, through the bottom shell into the top shell: one at the back, two at the front. Below 27° the jaw covers the front two. Fit `soft_mouth_top` after that, because it covers them too.
6. Check all the wiring with a meter. Then open the foot, put the cells in the holder, slide it back and close the foot.

## Parts in the head and legs
- **Pi Zero 2 W:** on the stand-offs of `head_carrier` with 4 × M2.5×6 self-tapping screws, USB edge toward the adapter. The roof is 8–12 mm above the header.
- **Bus Servo Adapter (A):** behind the Pi, 4 × M2.5×6 self-tapping screws on a 37 × 28 mm pattern. The roof is 1.4 mm above the screw terminal and about 2 mm above the TX/RX/GND header. If yours is a clone, check its holes first.
- **Head roof:** M2 bolts from above into nuts in `head_carrier`: 2 × M2×18 at the rear, 2 × M2×22 at the front. The heads sit in flat seats 4.6 mm across. The rear tips stand 0.35 mm below the plate, with 3 mm free under them.
- **Head roll:** the carrier is contact-free to 9°. The walk uses 4.7°.
- **Knee plates:** ±90° knee sweep clearance is 1.29 mm.

## Camera

A Raspberry Pi Camera Module 2 sits on `camera_bracket`, on the four posts behind the face. It replaces the M12 lens holder, which fits no Raspberry Pi camera. The eye ring's opening is wider than before, so it doesn't cover the corners of the picture.

1. Press 2 M2 nuts into the hexagon pockets in the front of the bracket.
2. Fix the bracket to the back of the face with 4 × M2.5×8 countersunk self-tapping screws. The posts have 2.2 mm holes, about 7 mm deep.
3. Hold the camera upside down, ribbon connector up. Tuck its lower edge under the hook, then drive 2 × M2×6 from behind.
4. The ribbon is 200 mm, 22 pins at the Pi and 15 at the camera. Use a camera cable, not a display (DSI) cable. The contacts face the circuit board at both ends, and the fold below only suits a ribbon with both sets of contacts on the same side.
5. Fold it: up from the camera in an S bend (about 30 mm); over the Pi's header and one 45° fold toward the duck's left; back underneath at the Pi's left edge; then down round the right edge into the Pi's connector. Hold it with a small piece of tape and don't crease it: the tightest bend has a radius of about 1.2 mm.
6. Turn the picture 180° in software.

## Jaw servo

A TowerPro SG92R opens and closes the beak. It is a 9 g hobby servo, separate from the 14 bus servos: the Pi sends it pulses directly and the UBEC powers it.

1. Put the servo in `motor_support` on the head's left side, shaft facing out and the shaft end of the case toward the back of the head. The ears rest on the support.
2. Screw `jaw_servo_retainer` over the ears with 4 × M2 × 8 pan or button-head screws. The model leaves 2.0 mm for the ears. Measure yours: TowerPro doesn't list their thickness.
3. With the jaw off, power the servo, send the 1.5 ms centre pulse and fit the four-arm horn. Lay the horn in the jaw's pocket, fix it with 2 × PA2 × 5 pan-head self-tapping screws through the slots (longer ones rub on the top shell), then fit the horn screw.
4. Wire it in the head:

| SG92R wire | Goes to |
|---|---|
| Orange, signal | Pi pin 33 (GPIO13) |
| Red, + | the UBEC's 5 V wire, spliced before it reaches Pi pin 2 |
| Brown, − | the UBEC's GND wire, spliced beside it |

- Never connect it to battery + or a servo bus socket: those reach 8.4 V and the SG92R is a 4.8–6 V servo.
- It stalls at about 0.75 A. The splice keeps that current out of the Pi's pins, but both still share one 22 AWG pair. If the Pi resets when the jaw moves, look here first.
- GPIO13 drove the left antenna on Open Duck (50 Hz, 1–2 ms pulses), and Microquack has no antennas. It doesn't clash with the amplifier on GPIO18, 19 and 21. Leave the runtime's `antennas` feature off until you have found the jaw's end stops in small steps: full antenna travel could jam the jaw.
- Both head shells have a recess for the jaw's hinge disc, about 0.5 mm clear from closed to 30° open in the model. Dry-fit the jaw by hand before you power the servo.
- The jaw's right side turns on a 9.5 mm shaft in a 10×15×3 bearing. From outside to inside: M3×12 button-head screw, jaw, bearing, washer 3.2 × 12 × 1 mm, M3 lock nut (4 mm high). Don't use a wider washer: it would rub on the bearing's outer ring. An ordinary large M3 washer is 9 mm wide and falls through the bearing.

## Head audio
The speaker lies flat in the rear left corner of the bottom head shell and fires down through 25 holes, each 2.4 mm wide. The printed `speaker_amp_bracket` holds it down and carries the amplifier on top. It is drawn for the [Adafruit 3923](https://www.adafruit.com/product/3923) speaker and the [Adafruit 3006 MAX98357A](https://www.adafruit.com/product/3006) with its screw terminal. [Measure yours](#measure-before-printing) before you print the shell.

1. On the bench, solder the two speaker wires. Lay a ring of 0.5 mm foam around the holes in the shell. Tip the speaker slightly as you put it on the foam, face down: the wall overhangs its front edge by 1 mm.
2. Fix the bracket over it with 2 × KA2×6. Lay the amplifier on the bracket, terminal up, and hold it with one cable tie.
3. Fit the shell to the head as in [step 5](#5-head).
4. Connect GPIO18 (pin 12) to BCLK, GPIO19 (pin 35) to LRC and GPIO21 (pin 40) to DIN. Join VIN and GND to the UBEC pair in the head, at the same splice as the jaw servo. Never use battery + or a servo bus socket. See the [Pi wiring guide](https://learn.adafruit.com/adafruit-max98357-i2s-class-d-mono-amp/raspberry-pi-wiring).
5. The speaker wires go only to the amplifier's two outputs. Both are driven, so neither may touch ground.
6. Start with a quiet speech clip. Keep playback under the speaker's 1 W: the amplifier can deliver 1.8 W into 8 Ω at 5 V. Listen for rattling, watch the Pi's supply, then weigh the head before you retest fall recovery.

In the model the speaker, bracket and amplifier touch nothing. The smallest gap is 2.3 mm at rest and 2.5 mm with the jaw 30° open. There is no microphone.

## Pi setup for the bus adapter and IMU
Your Open Duck's SD card already has the runtime and the I2C setup. On it:
1. `sudo raspi-config` → Interface Options → Serial Port: no login shell, serial port hardware on.
2. In `config.txt` (`/boot/firmware/config.txt` on current Raspberry Pi OS) add `dtoverlay=miniuart-bt` and reboot. This puts the full UART on GPIO14/15 as `/dev/serial0`, which the servos' 1 Mbit/s factory baud rate needs. Bluetooth moves to the mini UART, so your Xbox controller keeps working. Don't use `disable-bt`: it turns Bluetooth off. Raspberry Pi says the mini UART suits only low-bandwidth Bluetooth devices. A gamepad should be fine, but this is untested.
3. Waveshare's wiring page says to connect TX–TX and RX–RX with the jumpers on A. If the servos don't answer, verify the board revision, jumpers and UART configuration.
4. Waveshare doesn't state the header's logic level. Before you connect the header to the Pi, power the adapter on its own and measure its TX and RX pins to GND. Both must read 3.3 V or less; the Pi's GPIO pins are not 5 V tolerant.
5. BNO055 over I2C: keep the settings that work on your Open Duck (address 0x28). The run through the neck is about 35 cm, so check for read errors before using it for balance. If you see some, try a lower `dtparam=i2c_arm_baudrate`.

## Open Duck runtime changes
Microquack runs Open Duck's runtime ([v2 branch](https://github.com/apirrone/Open_Duck_Mini_Runtime/tree/v2)) with these changes:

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
4. **Foot contacts.** The walking policy reads the foot switches (GPIO 22 and 27) as inputs. Microquack's feet have no switches, so those inputs always say the feet are off the ground. The pre-built image also picks its startup mode from the feet; start modes over SSH instead.
5. **Policy and simulation.** Open Duck's trained policy and standing pose (`init_pos`) are fitted to Open Duck's body, so Microquack needs its own.
   - The MuJoCo model for training is in `sim/` (see the README). Its masses, servo parameters and some joint ranges are estimates: weigh the sub-assemblies, identify one servo, and measure the ranges, then edit `sim/glb_to_mjcf.py` and regenerate.
   - The simulation uses the E5 parts (1.67 kg in all, estimated). After changing a part, rerun `sim/glb_to_mjcf.py`. The trained policies were not retrained for it.
   - Its `imu` site sits on the BNO055 chip, unrotated: `pos="-0.032 0 0.020"` in the trunk body. That is about (−32, 140, 0) mm in the assembly frame; the trunk origin is at y 120.
   - When you train, drop the foot-contact inputs or add switches to the feet.
6. **`duck_config.json`:** turn the `expression_features` off (the camera on if you fit one, and the speaker once it plays) and enter the `joints_offsets` you measured.

## Print files
`stl/` holds the 45 files to print, each as STL and 3MF. That makes 46 pieces, because the ankle keeper base is printed twice. The files are laid flat. Check supports in your slicer. `stl/manifest.json` lists every file to print or cut, with its material, count and size; the website's Parts tab reads it.

**Already printed V5 parts?** E5 changes these, so print them again: `battery_casing`, `battery_foot`, `trunk_base`, `left_shell`, `right_shell`, `ankle_left`, `ankle_right`, `shin_left`, `shin_right`, `upper_leg_left`, `upper_leg_right`, `top_head_shell`, `bottom_head_shell`, `motor_support`, `face_part`, `head_carrier`, `noenoeil` and `jaw`. `bms_cradle`, `ubec_tray`, `speaker_amp_bracket` and `camera_bracket` are new. `m12_lens_holder` is no longer used. The rest is the same.

All 46 pieces are laid out on seven plates in one Bambu Studio project, `stl/print_plate/microquack_plates.3mf`. It starts on a P2S 0.4 nozzle, 0.20mm Standard, Textured PEI. The five curved outside shells (`left_shell`, `right_shell`, `top_head_shell`, `bottom_head_shell`, `jaw`) print in 0.12 mm layers for a smoother skin. Filament 1 is PLA Basic and filament 2 is TPU 95A HF, which only plate 7 uses. Plate 1 has no supports; the other plates have tree supports switched on per part. Change the printer in Bambu Studio and the plates follow. `python hardware/make_bambu_plates.py` rebuilds the project through Bambu Studio's command line; `--slice` also slices every plate as a check.

| Plate | Parts | Supports | Time | Filament |
|---|---|---|---|---|
| 1 Flat parts | `head_carrier`, `face_part`, both knee plates, `noenoeil`, both hip-yaw bearing keepers, `jaw_servo_retainer`, both neck bridges, 2 × `ankle_keeper_base`, `bms_cradle`, `ubec_tray`, `speaker_amp_bracket`, `camera_bracket` | none | 1 h 47 | 50 g PLA |
| 2 Head roof + neck | `top_head_shell`, `head_yaw_roll_carrier`, `neck_pitch_fork`, `head_case_clamp_cap` | tree | 10 h 29 | 146 g PLA |
| 3 Head base + jaw | `bottom_head_shell`, `jaw`, `motor_support` | tree | 8 h 44 | 143 g PLA |
| 4 Torso + battery | both shells, `trunk_base`, `battery_casing`, `battery_foot` | tree | 6 h 23 | 117 g PLA |
| 5 Hips + thighs | trunk bearing frames, yaw-roll links, hip links, upper legs (left and right) | tree | 3 h 16 | 71 g PLA |
| 6 Feet + ankles + shins | feet, ankles, shins (left and right) | tree | 5 h 14 | 112 g PLA |
| 7 TPU | both soles, `jaw_soft`, `soft_mouth_top` | tree, except the mouth | 2 h 08 | 58 g TPU |

Times and weights are Bambu Studio's estimates for the P2S: about 38 hours, 640 g of PLA and 58 g of TPU in all. Every file is watertight and a single body. Print `jaw_soft`, `soft_mouth_top` and the soles in TPU.

### Test prints
Print these before the rest. `stl/test/microquack_test_plates.3mf` has three plates; the website's Test prints page (`tests.html`) lists the 15 tests, with the screw or bearing each needs and what counts as a pass.

| Plate | What | Time | PLA |
|---|---|---|---|
| Test 1 Screws and bearings | hole ladders, jaw pivot, hip bearing, jaw servo | 2 h 13 | 43 g |
| Test 2 Head, shells, battery | camera and eye ring, speaker, shell joints, charger bay, IMU posts, battery ring | 2 h 32 | 45 g |
| Test 3 Real parts to keep | right shin and ankle, neck bridges, torso deck and trays, head carrier, battery foot | 2 h 46 | 63 g |

The numbered pieces are cut out of the official parts, printed the same way up, and only for testing. The unnumbered ones are official parts; keep them if they pass. After an official part changes, run `make_test_prints.py` and `make_test_plates.py --slice` in `experimental/E5/`. The tests don't cover the TPU parts, the knee plates and thighs, the neck fork or the feet.

Three choices for the printed set:
- **Steel, not printed.** The source assembly makes the two ankle and the two hip-yaw bearing inner caps from 1 mm steel. Their DXF profiles, STEP files and a cut list are in `stl/steel/` (two of each).
- **Ankle outer keepers.** The one-piece keeper has a 0.55 mm lip, below the 0.8 mm minimum for a 0.4 mm nozzle. Print `ankle_keeper_base` twice and put one 0.10 mm steel shim (`stl/steel/ankle_keeper_shim_0p10mm.dxf`) under each. That gives the original 1.70 mm stack. A 0.10 mm shim is thinner than most sheet cutters handle, so order it from a shim maker.
- **Shins: the R3.1 version.** Its four pilot holes sit on a 3.1 mm radius and leave a 1 mm web. The R3.4 original left 0.70 mm and failed the wall check. Use the R3.1 shins only with the R3.1 steel ankle caps. PA1.6×4 screws give 3 mm of thread; PA1.6×5 leaves only 0.05 mm before the screw bottoms out.

The 3D model still shows the one-piece keepers and the caps; selecting them gives these files.

## Checks and what is not verified
Checked on the 3D model, in the rest pose:
- `python hardware/experimental/E5/assembly_e5.py` runs the assembly order above. No step is blocked, but the jaw passes only under a loose limit (see below). Results: `experimental/E5/assembly-E5.txt`.
- `python hardware/experimental/E5/check_e5.py` looks for overlaps and wire gaps. The E5 parts add no overlap that E4 didn't have, the holder slides out without touching, and the smallest gap beside a power wire is 0.14 mm. Results: `experimental/E5/check-E5.txt`.
- The check found two V5 mistakes, both fixed in E5. The jaw servo retainer overlapped the rim of `motor_support`, which also hid two of its screws. The ankle servo could not be inserted, and two shin screws had no room for a screwdriver.
- `python runtime/find_imu_remap.py --selftest` gives the right remap in 480 simulated runs.
- `python hardware/make_bambu_plates.py --slice` slices all seven plates.

Not verified:
- **Ankle plugs.** Measure how far the plugs of servos 14 and 24 stand out. Above 5 mm they rub on the ankle's rim while it turns.
- **Jaw pivot.** The new 9.5 mm shaft, its washer and nut fit in the model from closed to 30° open. Not printed yet; the seat's centre is 0.24 mm off the hinge, so check that the jaw turns freely.
- **Fitting the jaw.** With rigid parts it doesn't slide in freely: the check lets it overlap its neighbours on the way. The same was true of the V5 shell, which also overlapped the jaw at rest. Whether the printed jaw flexes enough is unknown.
- **Speaker and amplifier.** Their sizes come from Adafruit's pages; the speaker's corners and the terminal's height are estimates.
- **The neck hits the UBEC tray.** Tipped back about 44° servo 30 touches the tray, at 47° the UBEC and at 67° the trunk base. The Sit policy goes to about 60° on its way down, and getting up after a fall also passes 44°. The simulation doesn't check this contact. Don't run Sit or GetUp on the robot until the UBEC has moved or the policies are retrained.
- **Strength.** The right shell's neck mount is about 18% thinner at the plug groove, and the ankle floor went from 9.1 to 7.2 mm. Neither was calculated.
- **Camera.** The bracket's holes follow the official drawing. The board's thickness and the lens height are estimates, and so is the folded path of the ribbon: about 1.4 mm below the roof and 1 mm from the nearest power wire in the model.
- No E5 part has been printed. The holder, BMS, charger, switch and UBEC sizes are estimates.
- **P2 → 20 cable.** The drawn route is about 214 mm, longer than the roughly 150 mm cable that comes with a servo. Measure yours; it probably needs an extension.
- Wire bends, the neck harness while the head moves, and the servo cables to the legs. The power wires were checked as tubes up to 2.1 mm thick, which is thin for 18 AWG silicone wire, and some gaps are tight.
- Screw lengths come from the 3D model, and so do the depths of the servos' holes. Measure one real servo before you buy, above all the holes for the front neck bridge. Try an M3 screw in a printed 2.5 mm hole first.
- The simulation uses the E5 parts, but its masses are estimates, the jaw is fixed and it doesn't check the neck against the trunk or the UBEC tray.
- The jaw servo is drawn from TowerPro's table and photos. The jaw's travel, end stops and hinge clearance are untested, and nothing in the runtime drives it yet.
- The remap script hasn't run on a real BNO055, and `miniuart-bt` hasn't been tried with your controller.
- There is no current, heat or battery-life test.

## Sources
- Feetech STS3215 C001 operating range and stall current: [Feetech wiki](https://ftservo.github.io/ftservo-wiki/products/models/st-3215-c001/main/).
- Waveshare Bus Servo Adapter (A): [product docs](https://docs.waveshare.com/Bus_Servo_Adapter_A), [FAQ](https://docs.waveshare.com/Bus_Servo_Adapter_A/FAQ) (5–8.4 V input, 2S, no regulator, 1 Mbit/s factory baud), [wiring example](https://docs.waveshare.com/Bus_Servo_Adapter_A/Product-Wiring-Example) (jumper A for UART, TX–TX and RX–RX), [schematic](https://files.waveshare.com/wiki/Bus-Servo-Adapter-(A)/Bus%20Servo%20Adapter%20(A)-Sch.pdf) (two servo ports in parallel on the power input, marked 6 A max).
- [Adafruit BNO055 guide](https://learn.adafruit.com/adafruit-bno055-absolute-orientation-sensor) and [board files](https://github.com/adafruit/Adafruit-BNO055-Breakout-PCB) (outline and hole patterns for the casing posts); [Raspberry Pi Zero 2 W](https://www.raspberrypi.com/products/raspberry-pi-zero-2-w/).
- Open Duck Mini v2: [BOM](https://docs.google.com/spreadsheets/d/1gq4iWWHEJVgAA_eemkTEsshXqrYlFxXAPwO515KpCJc/edit?usp=sharing), [runtime, v2 branch](https://github.com/apirrone/Open_Duck_Mini_Runtime/tree/v2) (`raw_imu.py`, `duck_config.py`, `v2_rl_walk_mujoco.py`), [simulation model](https://github.com/apirrone/Open_Duck_Playground) (its `imu` site sits unrotated in the base body: x forward, y left, z up).
- TowerPro SG92R: [dimensions](https://www.towerpro.com.tw/product/sg92r-7/), [voltage and stall current](https://servodatabase.com/servo/towerpro/sg92r), [signal wire and pulses](https://www.adafruit.com/product/169).
- `miniuart-bt`: [Raspberry Pi overlay notes](https://github.com/raspberrypi/firmware/blob/master/boot/overlays/README).
- HENGE 4A UBEC listings (35 × 20 × 5.8 mm, 7–25.5 V in, 4 A, 6 A max): [HiModel](https://www.himodel.com/m/electric/HENGE_4A_2-6S_Input_Switch_Mode_UBEC.html), [Aries RC](https://www.ariesrc.gr/en/bec/15345-henge-ubec-5v6v-4a6a-2-6s-lipo-nimh-battery-switch-mode-bec.html). The larger 8A version is 39 × 21 × 6 mm and too wide for the tray: [UpgradeRC](https://upgraderc.com/products/5v-6a-or-6v-6a-2-6s-lipo-6-16-cell-ni-mh-ubec-bec-jmt), [Qwinout](https://qwinout.com/products/henge-8a-ubec-output-5v-6v-6a-8a-max-12a-inport-7v-25-5v-2-6s-lipo-6-16-cell-ni-mh-input-switch-model-bec-for-rc-drone).
- Your listing: [charger](https://www.aliexpress.us/item/3256804573533843.html) (order the 2S variant).
- Website data: `hardware/data/placement.json` and `hardware/data/electronics.json` hold the board positions and connections the site draws; `hardware/data/harness.json` holds the power wires' paths and cut lengths.
