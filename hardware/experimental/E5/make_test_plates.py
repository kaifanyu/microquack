"""Lay the test prints out on three plates: hardware/stl/test/microquack_test_plates.3mf. Run make_test_prints.py first.

    python make_test_plates.py --slice   # also slices and writes each plate's time and weight into stl/test/manifest.json
Printer, filament, layers and supports come from ../../make_bambu_plates.py, so a test piece prints like the real part.
"""
import json, sys, tempfile
from pathlib import Path
import numpy as np
HW = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(HW))
import make_bambu_plates as B

TEST = HW / "stl" / "test"
FLAT = {"test_1", "test_2", "test_6A", "test_10B", "test_11"} | {n for n, _ in B.PLATES[0][3]}     # these print without supports
PLATES = [
    ("Test 1 Screws and bearings", ["test_1", "test_2", "test_3A", "test_3B", "test_4A", "test_4B", "hip_yaw_bearing_keeper_outer_right", "test_5A", "test_5B", "jaw_servo_retainer"]),
    ("Test 2 Head, shells, battery", ["test_6A", "camera_bracket", "noenoeil", "test_7A", "speaker_amp_bracket", "test_8A", "test_8B", "test_9A", "test_9B", "test_9C", "test_10A", "test_10B", "test_11"]),
    ("Test 3 Real parts to keep", ["shin_right", "ankle_right", "ankle_keeper_base", "neck_bridge_front", "neck_bridge_rear", "trunk_base", "bms_cradle", "ubec_tray", "head_carrier", "battery_foot"]),
]


def layout(ids, gap=10.0, width=190.0):
    """Rows of parts, deepest first, in the middle of the 256 mm bed. Bambu's own arranger gives up on this mix of small parts."""
    size = {n: np.subtract(*B.stl_bounds(path(n))[::-1])[:2] for n in ids}; rows, x, y = [[]], 0.0, 0.0
    for n in sorted(ids, key=lambda n: -size[n][1]):
        w, d = size[n]
        if rows[-1] and x + w > width: y += max(size[k][1] for k, *_ in rows[-1]) + gap; x = 0.0; rows.append([])
        rows[-1].append((n, x, y)); x += w + gap
    spots = {n: np.array((x, y)) for row in rows for n, x, y in row}
    end = np.max([spots[n] + size[n] for n in ids], axis=0); assert (end < 236).all(), end
    return {n: (v + (256 - end) / 2) for n, v in spots.items()}


def path(n): return (TEST if n.startswith("test_") else HW / "stl") / f"{n}.stl"


def assemble_list():
    out = []
    for name, ids in PLATES:
        spots, objects = layout(ids), []
        for n in ids:
            lo = B.stl_bounds(path(n))[0]; x, y = spots[n]
            objects.append({"path": str(path(n)), "count": 1, "filaments": [B.PLA], "pos_x": [float(x - lo[0])], "pos_y": [float(y - lo[1])], "pos_z": [-float(lo[2])],
                            "print_params": {**(B.NO_SUPPORT if n in FLAT else B.SUPPORT), **(B.FINE if pieces[n]["fine"] else {})}})
        out.append({"plate_name": name, "need_arrange": False, "objects": objects})
    return {"plates": out}


man = json.loads((TEST / "manifest.json").read_text(encoding="utf8")); pieces = {p["id"]: p for p in man["pieces"]}
assert sorted(n for _, ids in PLATES for n in ids) == sorted(pieces), set(pieces) ^ {n for _, ids in PLATES for n in ids}
B.assemble_list, B.check_complete, B.OUT_DIR, B.OUT_NAME = assemble_list, lambda: None, TEST, "microquack_test_plates.3mf"
work = Path(tempfile.mkdtemp(prefix="microquack_test_")); sys.argv += ["--work", str(work)]
B.main()
if "--slice" in sys.argv:
    done = json.loads((work / "out" / "result.json").read_text(encoding="utf8"))["sliced_plates"]
    assert len(done) == len(PLATES)
    man["plates"] = [dict(name=name, pieces=ids, minutes=round(p["total_predication"] / 60), grams=round(sum(f["total_used_g"] for f in p["filaments"]))) for (name, ids), p in zip(PLATES, sorted(done, key=lambda p: p["id"]))]
    for p in done: print(p["id"], p["warning_message"])
    (TEST / "manifest.json").write_text(json.dumps(man, indent=1, ensure_ascii=False) + "\n", encoding="utf8")
    for p in man["plates"]: print(p["name"], p["minutes"], "min", p["grams"], "g")
