# Microquack steel parts

Cut these from flat steel; they are not printed. The DXF profiles have no kerf compensation. The source does not name a steel grade, so choose one with your supplier. Deburr each part and check that it is flat.

| File | Part | Thickness | Qty | Notes |
|---|---|---|---|---|
| `ankle_inner_cap_r3p1_1mm.dxf` | Ankle bearing inner cap (R3.1) | 1.00 mm | 2 | OD 11 mm, four 1.8 mm holes on a 6.2 mm circle. Fits the R3.1 shins only; the original R3.4 caps do not. PA1.6x4 screws give 3 mm of thread; PA1.6x5 leaves only 0.05 mm before the screw bottoms out. |
| `hip_yaw_inner_cap_1mm.dxf` | Hip yaw bearing inner cap | 1.00 mm | 2 | OD 26.7 mm, ID 6.4 mm, four 3.4 mm holes on a 14 mm circle. Held by the horn's four M3x6 screws through 3 mm of PLA plus the cap (2 mm of thread); check that the screws do not bottom out. |
| `ankle_keeper_shim_0p10mm.dxf` | Ankle keeper contact shim | 0.10 mm | 2 | Ring, ID 13.8 mm, OD 14.9 mm; one under each printed keeper base. 0.10 mm is below the usual 0.5 mm minimum for sheet cutting, so order it from a shim maker. Do not leave it out or double it. |

STEP models, in this folder: `ankle_bearing_inner_cap_left_r3p1_steel.step`, `ankle_bearing_inner_cap_right_r3p1_steel.step`, `hip_yaw_bearing_inner_cap_left.step`, `hip_yaw_bearing_inner_cap_right.step`, `ankle_keeper_contact_shim_0p10_steel.step`.

Build notes: [docs/BUILD.md](../../docs/BUILD.md#print-files).
