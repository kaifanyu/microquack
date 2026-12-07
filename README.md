# Microquack

A small walking duck robot: the Microduck layout with 14 Feetech STS3215 servos, a Raspberry Pi Zero 2 W and bus servo adapter in the head, and a 2S 18650 pack in the back. It reuses the parts of an Open Duck Mini v2.

Status: designed, not yet built or tested on hardware.

## What's here

| Folder | Contents |
|---|---|
| `stl/` | Every part to print: 42 files as STL and 3MF (43 pieces). `manifest.json` lists each one with its material, count and size. |
| `stl/print_plate/` | `microquack_plates.3mf`: all 43 pieces on 7 Bambu Studio plates. |
| `stl/steel/` | DXF and STEP files for the 4 steel bearing caps and 2 shims, with a cut list. |
| `frontend/` | The interactive 3D assembly website. |
| `docs/` | Build notes, wiring and Pi setup ([BUILD.md](docs/BUILD.md)) and the [wiring diagram](docs/wiring_diagram.svg). |
| `runtime/` | `find_imu_remap.py`: run it on the Pi to find the BNO055 axis remap. |
| `tools/` | `make_bambu_plates.py`: rebuilds the print plates. |

## Print

Open `stl/print_plate/microquack_plates.3mf` in Bambu Studio. Plates 1–6 are PLA; plate 7 is TPU (soles and mouth). It is set up for a P2S; change the printer in Bambu Studio if you have another one. All seven plates take about 31 hours.

To rebuild the plates (needs Bambu Studio and numpy): `python tools/make_bambu_plates.py`.

## Website

From the repo root:

```sh
python -m http.server 8742
```

Then open <http://localhost:8742/frontend/>. On GitHub Pages, deployed from the root of `main`, the site is at `/frontend/`.

## Build

[docs/BUILD.md](docs/BUILD.md) covers the Open Duck Mini v2 parts to reuse, the parts to buy, power and wiring, Pi setup and the runtime changes.

## Credits

Microquack started from [Papaduck](https://github.com/rafaelcaricio/papaduck_interactive) by Rafael Carício. It builds on [Open Duck Mini v2](https://github.com/apirrone/Open_Duck_Mini) by Antoine Pirrone and the Microduck layout.
