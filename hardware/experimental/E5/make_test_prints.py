"""Test pieces to print before the duck: hardware/stl/test/*.stl and manifest.json, the list and check table of the website's test page.

    python make_test_prints.py            # then: python make_test_plates.py --slice
Coupons are cut out of the official STL files, so holes, seats and print direction are the official ones. They carry a raised number
and are thrown away. The other parts of a test are official parts, printed as they are: keep them if they pass.
Boxes are in the assembly frame, millimetres: X forward, Y up, Z to the duck's right. No official file is changed.
"""
import json, sys
import cadquery as cq, numpy as np, trimesh
from shapely.geometry import box as rect
from shapely.ops import unary_union
from build_e5 import OUT, body, build, mesh
from make_prints import NEW, pose

STL = OUT.parents[1] / "stl"; TEST = STL / "test"
ANY = (-400, 400)
CUTS = {  # id: (official part, x, y, z, which test, what it is)
    "3A": ("jaw", (0, 47), (268, 302), (48, 62), "Right end of the jaw: 9.5 mm shaft, 12 mm shoulder, 3.3 mm hole"),
    "3B": ("motor_support", (22, 49), (270, 300), (42, 60), "Seat of the jaw bearing, 15.2 mm"),
    "4A": ("trunk_bearing_frame_right", ANY, (112.5, 124), ANY, "Seat of the hip bearing, 32.02 mm"),
    "4B": ("yaw_roll_link_right", ANY, (111, 125), ANY, "Hip shaft, 24.98 mm"),
    "5A": ("motor_support", (14, 64), (262, 302), (-50, -34), "Seat of the jaw servo, four 1.6 mm holes"),
    "5B": ("jaw", (0, 47), (268, 302), (-64, -52), "Left end of the jaw: pocket for the servo horn"),
    "6A": ("face_part", ANY, (280, 323), (-22, 22), "Face round the eye, four posts with 2.2 mm holes"),
    "7A": ("bottom_head_shell", (-33, 9.5), (250, 285), (-48, -16), "Speaker corner of the bottom head shell"),
    "8A": ("bottom_head_shell", (-45, -22), (250, 285), (-13, 13), "Rear screw joint, bottom head shell"),
    "8B": ("top_head_shell", (-45, -24), (275, 299), (-13, 13), "Rear screw joint, top head shell, 2.5 mm hole"),
    "9A": ("left_shell", (12, 34), (118, 142), (-16, 16), "Front seam, left body shell"),
    "9B": ("right_shell", (12, 34), (118, 142), (-16, 16), "Front seam, right body shell"),
    "9C": ("right_shell", (-23, 16), (152, 169), (28, 48), "Side of the right body shell with its two deck screws"),
    "10A": ("battery_casing", ANY, (156, 190), ANY, "Charger bay and switch seat"),
    "10B": ("battery_casing", (-39.5, -30), (127, 153), (-15, 15), "IMU posts, 2.1 mm holes"),
}
FINE = {"jaw", "bottom_head_shell", "top_head_shell", "left_shell", "right_shell"}      # printed in 0.12 mm layers
VERTICAL = [("M3", (2.4, 2.5, 2.6, 2.7), 7.4), ("M2.5", (2.0, 2.1, 2.2, 2.3), 6.4), ("M2", (1.5, 1.6, 1.7, 1.8), 5.6), ("1.6", (1.1, 1.2, 1.3), 5.0)]
FLAT = [("M3", (2.4, 2.5, 2.6, 2.7)), ("M2", (1.5, 1.6, 1.7, 1.8))]
CLEAR = (1.8, 2.2, 2.3, 2.7, 3.3, 3.4, 3.6)


def text(s, size, x, y, z, h=.6):
    """Raised letters, one closed mesh each; they reach .2 into what they stand on."""
    w = cq.Workplane("XY").text(s, size, h + .2, font="Arial", kind="bold")
    return [mesh(cq.Workplane(obj=g)).apply_translation((x, y, z - .2)) for g in w.solids().vals()]


def join(*m): return trimesh.boolean.union([k for q in m for k in (q if isinstance(q, list) else [q])])


def block(x0, x1, y0, y1, z0, z1): return cq.Workplane("XY").box(x1 - x0, y1 - y0, z1 - z0, centered=False).translate((x0, y0, z0))


def ladder_vertical():
    """Posts like the ones in the duck, holes standing up; a row of through holes in the base plate."""
    px, py = 13.0, 15.0; w, d = 4 * px + 14, 4 * py + 14
    s, marks = block(0, w, 0, d, 0, 2), []
    for j, (name, sizes, od) in enumerate(VERTICAL):
        y = d - 7 - j * py
        marks += text(name, 4.6, 6.5, y, 2)
        for i, v in enumerate(sizes):
            x = 20 + i * px
            s = s.union(cq.Workplane("XY", origin=(x, y, 0)).circle(od / 2).extrude(10)).cut(cq.Workplane("XY", origin=(x, y, 1)).circle(v / 2).extrude(12))
            marks += text(str(v), 4.2, x, y - od / 2 - 3.0, 2)
    for i, v in enumerate(CLEAR):
        x = 5.5 + i * 9.1
        s = s.cut(cq.Workplane("XY", origin=(x, 10.2, -1)).circle(v / 2).extrude(5)); marks += text(str(v), 3.9, x, 4.4, 2)
    return join(mesh(s), marks)


def ladder_flat():
    """The same holes lying down, as in the battery casing, the ankle and the deck: M3 in one side, M2 in the other. Sizes on top."""
    n = len(FLAT[0][1]); w, d = 13 + n * 11.0, 19.0; s, marks = block(0, w, 0, d, 0, 8.6), []
    for (name, sizes), back in zip(FLAT, (False, True)):
        y = d - 4.2 if back else 4.2; marks += text(name, 4.4, 5.5, y, 8.6)
        for i, v in enumerate(sizes):
            x = 17 + i * 11.0; hole = cq.Workplane("XZ", origin=(x, d + 1 if back else 9, 4.3)).circle(v / 2).extrude(10)
            s = s.cut(hole); marks += text(str(v), 4.4, x, y, 8.6)
    return join(mesh(s), marks)


def tag(label, m, keep):
    """Raised number on a small plate at the coupon's foot, where it touches neither the other pieces nor the screws and bearings."""
    base = 1.2; w, d = 4.4 * len(label) + 3.6, 8.4
    def outline(heights):
        out = []
        for h in heights:
            q = m.section([0, 0, 1], [0, 0, h])
            if q is not None: out += q.to_2D(to_2D=trimesh.transformations.translation_matrix([0, 0, -h]))[0].polygons_full
        return unary_union([p.buffer(.01) for p in out])
    foot, whole, spots = outline((.15, .6, 1.0)), outline(np.arange(.15, m.bounds[1][2], .75)), []
    x0, y0, x1, y1 = foot.bounds
    for x in np.arange(x0 - w, x1 + .1, .5):
        for y in np.arange(y0 - d, y1 + .1, .5):
            r = rect(x, y, x + w, y + d); a = r.intersection(foot).area
            if not 5 <= a <= 16: continue
            hidden = r.buffer(-1.4).intersection(whole).area             # the number must stay readable
            if hidden > 1.5: continue
            u = unary_union([r, whole]).bounds; score = (u[2] - u[0]) * (u[3] - u[1]) - 6 * a
            spots.append((score, x, y))
    for _, x, y in sorted(spots):                                        # smallest coupon first
        t = join(mesh(block(x, x + w, y, y + d, 0, base)), text(label, 5.6, x + w / 2, y + d / 2, base))
        if all(t.intersection(k).volume < 1e-3 for k in keep): return join(m, t)
    raise ValueError(f"no room for the number on {label}")


def main():
    P = build()[1]; key = {n: k for n, (k, *_) in NEW.items()}; T = {}
    man = {p["id"]: p for p in json.loads((STL / "manifest.json").read_text(encoding="utf8"))["parts"]}
    TEST.mkdir(exist_ok=True)
    for f in TEST.glob("*.stl"): f.unlink()
    for n in {c[0] for c in CUTS.values()}:
        err, T[n] = pose(P[key.get(n, f"part__{n}")][0], trimesh.load(STL / f"{n}.stl")); assert err < .01, n
    raw = {}
    for i, (n, x, y, z, _) in CUTS.items():
        b = trimesh.creation.box(bounds=np.array([x, y, z], float).T); raw[i] = P[f"part__{n}"][0].intersection(b)
        assert raw[i].is_volume and raw[i].body_count == 1, i
    hardware = [m if m.is_volume else m.convex_hull for k, (m, _) in P.items() if k.startswith(("bearing", "JAW_", "SG92R", "SPK_", "IMU", "PCB_", "SW_", "USB", "slider"))]
    rows = json.loads((OUT / "source" / "test_prints.json").read_text(encoding="utf8")); made = {}
    for i, (n, *_, what) in CUTS.items():
        R = T[n]; m = raw[i].copy().apply_transform(R); lift = trimesh.transformations.translation_matrix([*-m.bounds.mean(0)[:2], -m.bounds[0][2]]); m.apply_transform(lift)
        official = [P[key.get(o, f"part__{o}")][0] for t in rows["tests"] if str(t["id"]) == i[:-1] for o in t["official"]] + ([P["part__trunk_base"][0]] if i == "9C" else [])
        keep = [o.copy().apply_transform(R).apply_transform(lift) for j, o in raw.items() if j != i and j[:-1] == i[:-1]] + [h.copy().apply_transform(R).apply_transform(lift) for h in hardware + official]
        made[i] = (tag(i, m, [k for k in keep if (k.bounds[0] < m.bounds[1] + 25).all() and (k.bounds[1] > m.bounds[0] - 25).all()]), what, n)
    made["1"] = (ladder_vertical(), "Standing holes: pilots for M3, M2.5, M2 and M1.6, and a row of through holes", None)
    made["2"] = (ladder_flat(), "Lying holes: pilots for M3 and M2", None)
    g = trimesh.load(OUT / "fit_gauge.stl"); g.apply_transform(trimesh.geometry.align_vectors([0, 1, 0], [0, 0, 1])); g.apply_translation([*-g.bounds.mean(0)[:2], -g.bounds[0][2]])
    hole = trimesh.creation.box(bounds=[g.bounds[0] + [1.7, 2.1, -1], g.bounds[1] - [.5, 2.1, -1]]) if np.ptp(g.bounds[:, 0]) < np.ptp(g.bounds[:, 1]) else trimesh.creation.box(bounds=[g.bounds[0] + [2.1, 0, -1], g.bounds[1] - [2.1, 1.7, -1]])
    made["11"] = (tag("11", g, [hole]), "Ring as wide inside as the battery casing", None)
    pieces = []
    for i in sorted(made, key=lambda k: (int(k.rstrip("ABC")), k)):
        m, what, n = made[i]; assert m.is_watertight and m.body_count == 1, (i, m.body_count)
        m.apply_translation([*-m.bounds.mean(0)[:2], -m.bounds[0][2]]); m.export(TEST / f"test_{i}.stl")
        pieces.append(dict(id=f"test_{i}", label=i, name=what, coupon=True, cut_from=n, fine=n in FINE, size_mm=[round(float(v), 2) for v in m.extents], volume_cm3=round(m.volume / 1000, 2), file=f"stl/test/test_{i}.stl"))
        print(i, m.extents.round(1), round(m.volume / 1000, 2), "cm3")
    for t in rows["tests"]:
        for n in t.get("official", []):
            p = man[n]; pieces.append(dict(id=n, label=str(t["id"]), name=p["name"], coupon=False, cut_from=None, fine=n in FINE, size_mm=p["size_mm"], file=p["files"]["stl"]))
        t["pieces"] = [p["id"] for p in pieces if p["label"].rstrip("ABC") == str(t["id"])]; assert t["pieces"], t["id"]
    old = json.loads((TEST / "manifest.json").read_text(encoding="utf8")) if (TEST / "manifest.json").exists() else {}
    (TEST / "manifest.json").write_text(json.dumps(dict(note="Written by hardware/experimental/E5/make_test_prints.py and make_test_plates.py. Test pieces, not parts of the duck.",
        project="stl/test/microquack_test_plates.3mf", plates=old.get("plates", []), tests=rows["tests"], pieces=pieces), indent=1, ensure_ascii=False) + "\n", encoding="utf8")


if __name__ == "__main__":
    main()
