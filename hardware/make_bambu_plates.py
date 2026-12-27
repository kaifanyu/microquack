"""Build the Microquack Bambu Studio print project: every printed piece, grouped onto plates.

Bambu Studio's own command line loads the STLs from hardware/stl/, arranges each
plate with its own arranger and writes a normal multi-plate project (.3mf). The project
starts on a Bambu Lab P2S 0.4 nozzle with 0.20mm Standard; change the printer in Bambu
Studio and the plates follow.

    python hardware/make_bambu_plates.py            # write hardware/stl/print_plate/microquack_plates.3mf
    python hardware/make_bambu_plates.py --slice    # also slice every plate into a scratch folder

Filament 1 is PLA Basic (all rigid parts), filament 2 is TPU 95A HF (soles and mouth).
Plate 1 has no supports. On the other plates, tree supports are switched on per part,
so they only appear on parts that have steep overhangs. The curved outside shells print
in 0.12 mm layers, everything else in 0.20 mm.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

PRINT_DIR = Path(__file__).resolve().parent / "stl"
OUT_DIR = PRINT_DIR / "print_plate"
OUT_NAME = "microquack_plates.3mf"

BAMBU_DIR = Path(r"C:\Program Files\Bambu Studio")
PROFILE_DIR = BAMBU_DIR / "resources" / "profiles" / "BBL"

MACHINE = "Bambu Lab P2S 0.4 nozzle"
PROCESS = "0.20mm Standard @BBL P2S"
FILAMENTS = ["Bambu PLA Basic @BBL P2S", "Bambu TPU 95A HF @BBL P2S"]
FILAMENT_COLOURS = ["#00AE42", "#161616"]
PLA, TPU = 1, 2
# Project-level setting; the P2S ships with, and defaults to, the textured PEI plate.
PROJECT_KEYS = {"curr_bed_type": "Textured PEI Plate"}

SUPPORT = {"enable_support": "1", "support_type": "tree(auto)"}
NO_SUPPORT = {"enable_support": "0"}
# The duck's visible curved skin: thinner layers make the steps on shallow slopes smaller.
FINE = {"layer_height": "0.12"}
FINE_PARTS = {"left_shell", "right_shell", "top_head_shell", "bottom_head_shell", "jaw"}

# (plate name, filament, per-part settings, [(part, count), ...])
PLATES = [
    ("1 Flat parts - no supports", PLA, NO_SUPPORT, [
        ("head_carrier", 1), ("face_part", 1), ("knee_plate_left", 1), ("knee_plate_right", 1),
        ("noenoeil", 1), ("hip_yaw_bearing_keeper_outer_left", 1), ("hip_yaw_bearing_keeper_outer_right", 1),
        ("jaw_servo_retainer", 1), ("neck_bridge_front", 1), ("neck_bridge_rear", 1),
        ("ankle_keeper_base", 2), ("bms_cradle", 1), ("ubec_tray", 1), ("speaker_amp_bracket", 1),
        ("camera_bracket", 1),
    ]),
    ("2 Head roof + neck", PLA, SUPPORT, [
        ("top_head_shell", 1), ("head_yaw_roll_carrier", 1), ("neck_pitch_fork", 1),
        ("head_case_clamp_cap", 1),
    ]),
    ("3 Head base + jaw", PLA, SUPPORT, [
        ("bottom_head_shell", 1), ("jaw", 1), ("motor_support", 1),
    ]),
    ("4 Torso + battery", PLA, SUPPORT, [
        ("left_shell", 1), ("right_shell", 1), ("trunk_base", 1),
        ("battery_casing", 1), ("battery_foot", 1),
    ]),
    ("5 Hips + thighs", PLA, SUPPORT, [
        ("trunk_bearing_frame_left", 1), ("trunk_bearing_frame_right", 1),
        ("yaw_roll_link_left", 1), ("yaw_roll_link_right", 1),
        ("hip_link_left", 1), ("hip_link_right", 1),
        ("upper_leg_left", 1), ("upper_leg_right", 1),
    ]),
    ("6 Feet + ankles + shins", PLA, SUPPORT, [
        ("foot_left", 1), ("foot_right", 1), ("ankle_left", 1), ("ankle_right", 1),
        ("shin_left", 1), ("shin_right", 1),
    ]),
    ("7 TPU - soles + mouth", TPU, None, [
        ("sole_left", 1), ("sole_right", 1), ("jaw_soft", 1), ("soft_mouth_top", 1),
    ]),
]
# TPU plate: support only where the part has real overhangs.
TPU_SUPPORT = {"sole_left": SUPPORT, "sole_right": SUPPORT, "jaw_soft": SUPPORT, "soft_mouth_top": NO_SUPPORT}

# Bambu's arranger starts with the biggest part in the middle of the plate, which leaves
# too little room around the bottom head shell. This plate gets a fixed layout instead:
# the front-left corner of each part's bounding box, in plate millimetres (256 x 256 bed).
FIXED_LAYOUT = {
    "3 Head base + jaw": {
        "bottom_head_shell": (8.0, 8.0),    # to 165.6 x 131.9
        "jaw": (176.0, 8.0),                # to 216.5 x 131.4
        "motor_support": (8.0, 142.0),      # to 94.0 x 243.6
    },
}

META_KEYS = {"name", "type", "from", "inherits", "include", "instantiation", "setting_id",
             "description", "filament_id"}


def profile_index() -> dict[str, Path]:
    index = {}
    for sub in ("machine", "process", "filament"):
        for path in (PROFILE_DIR / sub).rglob("*.json"):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, UnicodeDecodeError):
                continue
            if "name" in data:
                index[data["name"]] = path
    return index


def resolve(name: str, index: dict[str, Path]) -> dict:
    """Flatten a system preset the way Bambu Studio does: parent, then includes, then own keys."""
    own = json.loads(index[name].read_text(encoding="utf-8"))
    config = resolve(own["inherits"], index) if own.get("inherits") else {}
    includes = own.get("include") or []
    if isinstance(includes, str):
        includes = [includes]
    for inc in includes:
        inc_data = resolve(inc, index)
        config.update({k: v for k, v in inc_data.items() if k not in META_KEYS})
    config.update(own)
    return config


def write_preset(name: str, index: dict[str, Path], folder: Path, extra: dict | None = None) -> Path:
    config = resolve(name, index)
    config.pop("inherits", None)
    config.pop("include", None)
    config.update(extra or {})
    config["name"] = name
    config["from"] = "system"
    path = folder / (name.replace(" ", "_").replace("@", "") + ".json")
    path.write_text(json.dumps(config, indent=2), encoding="utf-8")
    return path


def stl_bounds(path: Path) -> tuple[np.ndarray, np.ndarray]:
    data = path.read_bytes()
    if data[:5] == b"solid" and b"facet" in data[:400]:
        raise SystemExit(f"ASCII STL not handled: {path}")
    count = int.from_bytes(data[80:84], "little")
    tris = np.frombuffer(data, dtype=np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]),
                         count=count, offset=84)
    verts = tris["v"].reshape(-1, 3)
    return verts.min(axis=0), verts.max(axis=0)


def assemble_list() -> dict:
    plates = []
    for plate_name, filament, settings, parts in PLATES:
        layout = FIXED_LAYOUT.get(plate_name)
        objects = []
        for part, count in parts:
            stl = PRINT_DIR / f"{part}.stl"
            if not stl.exists():
                raise SystemExit(f"missing print file: {stl}")
            params = settings if settings is not None else TPU_SUPPORT[part]
            if part in FINE_PARTS:
                params = {**params, **FINE}
            obj = {
                "path": str(stl),
                "count": count,
                "filaments": [filament],
                "print_params": params,
            }
            if layout:
                lo, _ = stl_bounds(stl)
                x, y = layout[part]
                obj.update(pos_x=[x - float(lo[0])], pos_y=[y - float(lo[1])], pos_z=[-float(lo[2])])
            objects.append(obj)
        plates.append({"plate_name": plate_name, "need_arrange": layout is None, "objects": objects})
    return {"plates": plates}


def check_complete() -> None:
    manifest = json.loads((PRINT_DIR / "manifest.json").read_text(encoding="utf-8"))
    wanted = {p["id"]: p["qty"] for p in manifest["parts"] if p["kind"] == "print"}
    placed: dict[str, int] = {}
    for _, _, _, parts in PLATES:
        for part, count in parts:
            placed[part] = placed.get(part, 0) + count
    if placed != wanted:
        missing = {k: v for k, v in wanted.items() if placed.get(k) != v}
        extra = {k: v for k, v in placed.items() if k not in wanted}
        raise SystemExit(f"plates do not match the manifest; missing/wrong {missing}, extra {extra}")
    print(f"{sum(placed.values())} pieces from {len(placed)} print files on {len(PLATES)} plates")


def run_cli(args: list[str], work: Path) -> dict:
    exe = BAMBU_DIR / "bambu-studio.exe"
    cmd = [str(exe), "--datadir", str(work / "datadir"), "--debug", "3", *args]
    subprocess.run(cmd, check=False, timeout=1800)
    result_file = work / "out" / "result.json"
    if not result_file.exists():
        raise SystemExit("Bambu Studio wrote no result.json")
    return json.loads(result_file.read_text(encoding="utf-8"))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--slice", action="store_true", help="also slice every plate (into --work) to check it")
    parser.add_argument("--work", type=Path, default=None, help="scratch folder (default: a temp folder)")
    opts = parser.parse_args()

    check_complete()
    work = opts.work or Path(tempfile.mkdtemp(prefix="microquack_plates_"))
    for sub in ("presets", "out", "datadir"):
        (work / sub).mkdir(parents=True, exist_ok=True)

    index = profile_index()
    machine = write_preset(MACHINE, index, work / "presets")
    process = write_preset(PROCESS, index, work / "presets", PROJECT_KEYS)
    filaments = [write_preset(f, index, work / "presets") for f in FILAMENTS]
    plate_list = work / "assemble_list.json"
    plate_list.write_text(json.dumps(assemble_list(), indent=2), encoding="utf-8")

    common = [
        "--load-settings", f"{machine};{process}",
        "--load-filaments", ";".join(str(f) for f in filaments),
        "--load-assemble-list", str(plate_list),
        "--outputdir", str(work / "out"),
        # Without these the command line sizes the per-filament arrays from filament 1 only:
        # Bambu Studio then shows a single filament, and slicing a TPU-only plate crashes.
        "--filament-colour", ";".join(FILAMENT_COLOURS),
        "--filament-map", ",".join(["1"] * len(FILAMENTS)),
        "--filament-nozzle-map", ",".join(["1"] * len(FILAMENTS)),
        "--filament-volume-map", ",".join(["0"] * len(FILAMENTS)),
    ]
    result = run_cli([*common, "--export-3mf", OUT_NAME], work)
    if result.get("return_code") != 0:
        raise SystemExit(f"Bambu Studio failed: {result}")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    shutil.copy2(work / "out" / OUT_NAME, OUT_DIR / OUT_NAME)
    print(f"wrote {OUT_DIR / OUT_NAME}")

    if opts.slice:
        (work / "out" / "result.json").unlink()
        result = run_cli([*common, "--slice", "0", "--export-3mf", "sliced_check.gcode.3mf"], work)
        print(json.dumps(result, indent=1))
        if result.get("return_code") != 0:
            raise SystemExit("slicing failed")
    print(f"work folder: {work}")


if __name__ == "__main__":
    sys.exit(main())
