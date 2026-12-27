"""Write frontend/models/microquack-e5.glb: the site's duck with the E5 parts, each one its own node so it can be pulled out.

    python make_site_model.py            # source/microquack-v5.glb (the input) is only read
The simulator is built from the result: run sim/glb_to_mjcf.py afterwards.
Also writes hardware/data/harness.json, the power and speaker wires and the camera ribbon the Wiring view draws, and puts the current printed
parts into frontend/models/e5-cables.bin. The cable paths and contact flags in that file are not recomputed.
"""
import base64, gzip, json, re
import numpy as np, trimesh
from build_e5 import OUT, RED, BLACK, BLUE, ORANGE, build, cyl, mesh
from glb import GLB, Model
from speaker import POSTS

REPO = OUT.parents[2]
NEW = {  # node: (E5 pieces, label, what it is)
    "electronics__holder": (r"BAT_(holder|contact)", "18650 battery holder", "Your Open Duck's 2 x 18650 spring holder. Modelled at 77.5 x 41 x 21 mm, estimated."),
    "electronics__cell_left": (r"BAT_cell-1$", "18650 cell, left", "Molicel P30B, 18.5 x 65 mm."),
    "electronics__cell_right": (r"BAT_cell1$", "18650 cell, right", "Molicel P30B, 18.5 x 65 mm."),
    "electronics__bms": (r"BMS_", "2S BMS", "Your Open Duck's BMS on the cradle in front of the IMU. Size estimated."),
    "electronics__charger": (r"PCB_|USB_C|tongue|socket", "2S USB-C charger", "In the bay at the top of the casing, port in the back. Size estimated."),
    "electronics__switch": (r"SW_|slider", "Slide switch", "Switches battery positive for the whole duck, above the USB-C port."),
    "electronics__ubec": (r"U_", "UBEC, 5 V", "On its tray on the torso deck."),
    "electronics__wago_1": (r"J1", "WAGO 1, battery +", "221-413: charger BAT, BMS P+, switch centre."),
    "electronics__wago_2": (r"J2", "WAGO 2, switched +", "221-413: switch outer pin, motor board +, UBEC IN+."),
    "electronics__wago_3": (r"J3", "WAGO 3, common -", "221-415: BMS P-, charger GND, motor board -, UBEC IN-, one spare."),
    "electronics__speaker": (r"SPK_", "Speaker, 8 ohm 1 W", "Adafruit 3923, 30 x 20 x 5 mm, facing down through the holes in the bottom head shell. Corner radius estimated."),
    "electronics__amp": (r"AMP_", "MAX98357A amplifier", "Adafruit 3006 on the speaker bracket. The screw terminal's height is estimated."),
    "part__speaker_amp_bracket": (r"part__speaker_amp_bracket$", "Speaker and amp bracket", "Two KA2 x 6 screws into the bottom head shell."),
    "part__camera_bracket": (r"part__camera_bracket$", "Camera Module 2 bracket", ""),
    "electronics__camera": (r"CAM_", "Camera Module 2", "Mounted upside down so its ribbon leaves upward. Board size, holes and lens position follow the official drawing; board thickness and lens height are estimates."),
    "M3×12 screw · jaw pivot": (r"JAW_screw", "M3 × 12 screw · jaw pivot", "Button-head screw, driven in from outside the jaw. With the washer and the lock nut it keeps the 10 x 15 x 3 bearing on the jaw's right shaft."),
    "M3 washer · jaw pivot": (r"JAW_washer", "Washer 3.2 × 12 × 1 mm · jaw pivot", "Lies against the end of the jaw's shaft and stops the bearing. An ordinary 9 mm washer falls through the bearing."),
    "M3 nut · jaw pivot": (r"JAW_nut", "M3 lock nut · jaw pivot", "Inside the head, behind the washer. 4 mm high."),
    "part__bms_cradle": (r"TRAY_cradle$", "BMS cradle", "Hangs under the deck on two PA2 x 8 screws."),
    "part__ubec_tray": (r"UT_tray$", "UBEC tray", "On the deck; the cradle's two screws go through it."),
}
HEAD = ("part__camera_bracket", "electronics__camera", "electronics__speaker", "electronics__amp", "part__speaker_amp_bracket")      # these move with the head
SCREWS = {"PA2×8 screw · BMS cradle": [("y", -22.6, z, 151.5, 159.45, 1.0, 1.9, 1.55) for z in (-7.5, 7.5)],
          "PA2×6 screw · casing": [("y", -31.7, z, 152.4, 158.4, 1.0, 2.0, 1.5) for z in (-25, -18, 18, 25)],
          "M3×10 screw · foot": [("-y", -33.7, z, 82.4, 92.4, 1.45, 2.75, 1.7) for z in (-13, 13)],
          "KA2×6 screw · speaker": [("y", x, z, 263.1, 269.1, 1.0, 2.0, 1.5) for x, z in POSTS],
          "M2.5×5 screw · IMU": [("x", y, z, -37.5, -32.5, 1.2, 2.1, 1.4) for y in (132.38, 147.62) for z in (-10.8, 10.8)]}
PULL = {  # pull-out vector for the exploded view, assembly mm: parts inside each other would otherwise move together
    "part__battery_casing": (-190, 0, 0), "part__battery_foot": (-190, -150, 0), "part__bms_cradle": (-60, 0, 0), "electronics__bms": (-85, 0, 0), "electronics__imu": (-125, 0, 0),
    "electronics__charger": (-190, 55, 0), "electronics__switch": (-190, 85, 0), "electronics__holder": (-190, -85, 0), "electronics__cell_left": (-250, -85, -18), "electronics__cell_right": (-250, -85, 18),
    "electronics__wago_1": (-250, -135, -14), "electronics__wago_2": (-250, -135, 14), "electronics__wago_3": (-250, -165, 0), "part__ubec_tray": (-95, 45, 0), "electronics__ubec": (-95, 75, 0),
    "PA2×8 screw · BMS cradle": (-95, 105, 0), "PA2×6 screw · casing": (-150, 40, 0), "M3×10 screw · foot": (-190, -185, 0), "M2.5×5 screw · IMU": (-105, 0, 0),
    "part__top_head_shell": (0, 285, 0), "electronics__pi": (30, 255, 0), "electronics__adapter": (-20, 255, 0), "part__head_carrier": (0, 230, 0), "part__motor_support": (0, 195, 0), "part__camera_bracket": (45, 175, 0), "electronics__camera": (5, 175, 0), "part__bottom_head_shell": (0, 135, 0), "electronics__speaker": (-70, 150, 0), "part__speaker_amp_bracket": (-95, 165, 0), "electronics__amp": (-120, 180, 0), "KA2×6 screw · speaker": (-95, 195, 0), "part__jaw": (70, 150, 0), "M3×12 screw · jaw pivot": (70, 150, 45), "M3 washer · jaw pivot": (70, 150, -20), "M3 nut · jaw pivot": (70, 150, -32),
    **{f"part__{n}_{s}": (0, y, z) for s, z in (("left", -70), ("right", 70)) for n, y in (("ankle", -130), ("foot", -165), ("sole", -200))}}
WIRE = {RED: "positive", BLACK: "ground", BLUE: "sense", ORANGE: "five"}


def screw(d, a, b, lo, hi, r, rh, h):
    """Shank from lo to hi; the head sits on the side the driver comes from."""
    if d == "x":
        m = trimesh.util.concatenate([trimesh.creation.cylinder(q, segment=[(p0, a, b), (p1, a, b)], sections=24) for q, p0, p1 in ((r, lo, hi), (rh, hi, hi + h))])
    else:
        seat = (hi, hi + h) if d == "y" else (lo - h, lo)
        m = trimesh.util.concatenate([trimesh.creation.cylinder(q, segment=[(a, p0, b), (a, p1, b)], sections=24) for q, (p0, p1) in ((r, (lo, hi)), (rh, seat))])
    return m


def lin(hex_):
    c = np.array([int(hex_[i:i + 2], 16) for i in (1, 3, 5)]) / 255
    return np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)


def shell_normals(s):
    """Blend normals across short trim edges while keeping counterbores sharp."""
    from scipy.spatial import cKDTree
    v=s.vertices
    normals=s.vertex_normals.copy()
    x,y,z=v.T
    idx=np.flatnonzero((x>9)&(x<30)&(y>146)&(y<173)&(abs(z)>24.6))
    tree=cKDTree(v)
    distances,near=tree.query(v[idx],k=72,distance_upper_bound=1.6)
    near[near==len(v)]=0
    nearby=normals[near]
    weights=np.exp(-(distances/.95)**2)*np.clip((np.einsum('ijk,ik->ij',nearby,normals[idx])-.90)/.075,0,1)
    normals[idx]=trimesh.unitize(np.einsum('ij,ijk->ik',weights,nearby))
    return normals


def put(M, name, pieces, parent, extras=None):
    """Replace or add one node; pieces are (mesh in assembly mm, hex colour). Printed parts stay white: the site colours them from data/colors.json."""
    V, N, F, C = [], [], [], []; n0 = 0
    inv = np.linalg.inv(M.world(name) if any(n.get("name") == name for n in M.doc["nodes"]) else M.world(parent))
    for m, c in pieces:
        s = trimesh.graph.smooth_shade(m, angle=.6)
        normals = shell_normals(s) if name in ("part__left_shell", "part__right_shell") else None
        s.apply_transform(inv)
        V.append(s.vertices); N.append(trimesh.unitize(normals @ np.linalg.inv(inv[:3,:3])) if normals is not None else s.vertex_normals); F.append(s.faces + n0); C.append(np.tile(lin(c), (len(s.vertices), 1))); n0 += len(s.vertices)
    mat = M.material("e5 parts", baseColorFactor=[1, 1, 1, 1], metallicFactor=0, roughnessFactor=.6)
    i = M.mesh(name, np.vstack(V), np.vstack(N), np.vstack(F), mat, np.vstack(C))
    old = next((n for n in M.doc["nodes"] if n.get("name") == name), None)
    if old is None:
        M.doc["nodes"].append(old := {"name": name}); M.node(parent).setdefault("children", []).append(len(M.doc["nodes"]) - 1)
    old["mesh"] = i
    if extras: old["extras"] = dict(extras)


def refresh_cables(P):
    """Swap the current printed parts into the cable-motion page: vertices as int16 at 1/80 mm, at most 65535 per part."""
    f = REPO / "frontend" / "models" / "e5-cables.bin"; meshes, frames, paths = json.loads(gzip.decompress(f.read_bytes()))
    revised = r"part__((left|right)_shell|upper_leg|trunk_base|ankle_(left|right)$|(top|bottom)_head_shell|speaker|camera|face_part|head_carrier|noenoeil|jaw$)|SPK_|AMP_|CAM_"
    meshes += [[n, t, None, "", "", "head_roll"] for n, t in (("part__speaker_amp_bracket", ""), ("SPK_speaker", "board"), ("AMP_board", "board"), ("part__camera_bracket", ""), ("CAM_board", "board"), ("CAM_lens", "board"))
               if not any(m[0] == n for m in meshes)]
    out = []
    for name, kind, motor, v, i, group in meshes:
        if kind == "orig" or name in ("part__m12_lens_holder", "camera lens"): continue
        if name in P and (re.match(revised, name) or re.match(r"part__(shin_|motor_support)", name)):
            m = P[name][0]
            assert len(m.vertices) < 65536, name
            v, i = (base64.b64encode(a.tobytes()).decode() for a in (np.round(m.vertices * 80).astype("<i2"), m.faces.astype("<u2")))
            if re.match(r"part__", name): kind = "trial" if re.match(revised, name) else "support"
        out.append([name, kind, motor, v, i, group])
    f.write_bytes(gzip.compress(json.dumps([out, frames, paths], separators=(",", ":")).encode(), 9, mtime=0))


def drop(M, name):
    i = M.doc["nodes"].index(M.node(name)); M.doc["nodes"][i].pop("mesh"); M.doc["nodes"][i]["name"] = name + " (V5, removed)"


if __name__ == "__main__":
    E4, P, routes, *_ = build()
    M = Model(GLB)
    for n in ("electronics__pack", "electronics__button", "electronics__charger", "part__m12_lens_holder", "camera lens"): drop(M, n)
    for n in ("left_shell", "right_shell", "upper_leg_left", "upper_leg_right", "trunk_base", "battery_casing", "battery_foot", "ankle_left", "ankle_right", "shin_left", "shin_right", "motor_support", "top_head_shell", "bottom_head_shell", "face_part", "head_carrier", "noenoeil", "jaw"):
        n = f"part__{n}"; x = dict(M.node(n).get("extras", {})); x["geometry_revision"] = "e5"
        put(M, n, [(P[n][0], "#ffffff")], M.parent(n), {k: v for k, v in x.items() if not k.startswith(("source_", "reference_file", "reference_sha"))})
    for n, (rx, label, note) in NEW.items():
        pieces = [v for k, v in P.items() if re.match(rx, k)]; assert pieces, n
        if n.startswith("part__"): pieces = [(m, "#ffffff") for m, _ in pieces]
        put(M, n, pieces, M.parent("part__jaw") if "jaw" in n else "jaw_soft" if n in HEAD else "trunk_base", {} if n.startswith("part__") else {"reference_label": label, "fit_scope": note})
    put(M, "bearing 4", [P["bearing 4"]], M.parent("bearing 4"), M.node("bearing 4").get("extras"))       # 0.5 mm further in than V5
    for n, sites in SCREWS.items():
        for i, s in enumerate(sites): put(M, n if i == 0 else f"{n} {i + 1}", [(screw(*s), "#b8c6c9")], "jaw_soft" if "speaker" in n else "trunk_base", {"explode_mm": PULL[n]})
    for i in range(5, 9):                                # V5 drew these four 8 mm long; the build uses PA2 x 6
        n = f"PA2×8 screw {i}"; (x0, y0, z0), (x1, y1, z1) = P[n][0].bounds
        put(M, n, [(screw("y", (x0 + x1) / 2, (z0 + z1) / 2, y1 - 7.5, y1 - 1.5, 1.0, 2.0, 1.5), P[n][1])], M.parent(n), {**M.node(n).get("extras", {}), "reference_label": "PA2 × 6 self-tapping screw"})
    for n, v in PULL.items():
        M.node(n).setdefault("extras", {})["explode_mm"] = v
    refresh_cables(P)
    M.path = REPO / "frontend" / "models" / "microquack-e5.glb"; M.save()
    data = [dict(id=r["id"], color=r["color"], signal=WIRE[r["color"]], radius=r["r"], cut_mm=r["trial"], points=np.round(r["points"], 1).tolist()) for r in routes]
    for w in json.loads((OUT / "source" / "speaker_wires.json").read_text(encoding="utf8"))["wires"]:       # drawn, not measured; 20 mm slack
        length = np.linalg.norm(np.diff(w["points"], axis=0), axis=1).sum()
        data.append(dict(id=w["id"], color=w["color"], signal=w["signal"], radius=.6, cut_mm=int(np.ceil((length + 20) / 5) * 5), points=w["points"]))
    ribbon = json.loads((OUT / "source" / "ribbon_route.json").read_text(encoding="utf8"))
    (REPO / "hardware" / "data" / "harness.json").write_text(
        json.dumps({"units": "mm", "note": "Written by hardware/experimental/E5/make_site_model.py. cut_mm is a first trial length. W wires were checked against the model at rest; A wires (amplifier and speaker) are drawn paths. ribbon is a fitted estimate.", "wires": data, "ribbon": {k: ribbon[k] for k in ("length_mm", "from_camera", "to_pi")}}, separators=(",", ":")) + "\n", encoding="utf8")
    print(M.path, round(M.path.stat().st_size / 1e6, 1), "MB")
