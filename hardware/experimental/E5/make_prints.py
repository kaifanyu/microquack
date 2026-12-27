"""Write the E5 prints into hardware/stl (STL + 3MF, laid out as the V5 files were) and update stl/manifest.json.

    python make_prints.py                # run make_bambu_plates.py afterwards
"""
import json
import numpy as np, trimesh
from scipy.spatial import cKDTree
from build_e5 import OUT, build, load_base
from glb import Model

STL = OUT.parents[1] / "stl"
CHANGED = {
    "left_shell": "Smooth outer skin that mirrors the right shell. Opening for the USB-C port and slide switch.",
    "right_shell": "Smooth outer skin that mirrors the left shell, with a groove inside the neck mount for the plugs of servo 30. The mount is about 18% thinner there; its strength is not calculated. Opening for the USB-C port and slide switch.",
    "trunk_base": "Four back casing holes, two cradle and tray holes, plus cable relief for IDs 10 and 20.",
    "upper_leg_left": "Twin servo access windows for 22 and 23 with a smooth outer face.",
    "upper_leg_right": "Twin servo access windows for 12 and 13 with a smooth outer face.",
    "battery_casing": "Takes the Open Duck 18650 holder from below. Charger bay with a USB-C port in the back, slide switch above it, four IMU posts on the front.",
    "battery_foot": "Screw-on foot with room for the three WAGO connectors; two M3 screws.",
    **{f"ankle_{s}": f"Two notches for the lower shin screws, a flat rim beside the plugs of servo {i}, and a floor that is one arc about the ankle axis, like the original Microduck. Measure a plug first: over 5 mm tall, it rubs on the rim as the ankle turns." for s, i in (("left", 24), ("right", 14))},
    "top_head_shell": "Recess at the left hinge clears the jaw's disc. Three 2.5 mm pilots take M3 x 12 screws from below; flat seats for the four M2 roof bolts.",
    "bottom_head_shell": "Recess at the left hinge clears the jaw's disc. Sound holes, speaker seat and two screw posts at the rear left. Drawn for the Adafruit 3923 speaker (30 x 20 x 5 mm); measure yours first. Four 2.5 mm pilots take M3 x 10 screws.",
    "face_part": "Four posts round the eye for the camera bracket. The corner posts and the two holes beside the slot window are gone: no part uses them.",
    "head_carrier": "Pi stand-offs and adapter posts with 2.1 mm pilots for M2.5 x 6 self-tapping screws.",
    "noenoeil": "The opening is wider toward the front, so the ring stays out of the camera's picture. Same outside as before.",
    "shin_left": None, "shin_right": None,
    "jaw": "The right pivot shaft is 9.5 mm (13.5 before), so it goes into the 10 x 15 x 3 bearing. An M3 x 12 screw from outside, a 12 mm washer and a lock nut keep the bearing in.",
    "motor_support": "Notch in the rim clears the jaw servo retainer and its two upper screws."}
NEW = {"camera_bracket": ("part__camera_bracket", "Camera Module 2 bracket", "Holds a Raspberry Pi Camera Module 2 upside down on the four posts behind the face: 4 M2.5 x 8 countersunk self-tapping screws, 2 M2 x 6 screws with nuts. Holes follow the official drawing."),
       "bms_cradle": ("TRAY_cradle", "BMS cradle", "Holds the BMS in front of the IMU; hangs under the deck on the UBEC tray's two screws."),
       "ubec_tray": ("UT_tray", "UBEC tray", "Holds a UBEC up to 20.5 mm wide on the torso deck, wires and jumper pins to the back; two PA2 x 8 screws go through it and the deck into the BMS cradle."),
       "speaker_amp_bracket": ("part__speaker_amp_bracket", "Speaker and amp bracket", "Holds the speaker down in the bottom head shell and carries the MAX98357A on top. Two KA2 x 6 screws and one cable tie. Fit it before the shell goes onto the head.")}


def v5_mesh(n):
    """The V5 part as the site model has it, before E4 and E5 changed it."""
    M = Model(); kind = {5125: "<u4", 5123: "<u2", 5126: "<f4"}; ms = []
    def read(i, k):
        a = M.doc["accessors"][i]; return np.frombuffer(M.chunks[a["bufferView"]], kind[a["componentType"]], a["count"] * k, a.get("byteOffset", 0)).reshape(-1, k)
    for p in M.doc["meshes"][M.node(n)["mesh"]]["primitives"]:
        ms.append(trimesh.Trimesh(read(p["attributes"]["POSITION"], 3), read(p["indices"], 1).reshape(-1, 3), process=False))
    m = trimesh.util.concatenate(ms); m.apply_transform(M.world(n)); m.merge_vertices(); return m


def pose(a, b):
    """Rigid move that lays mesh a onto mesh b (the same part): principal axes, then ICP."""
    pa, pb = a.sample(4000, seed=1), b.sample(40000, seed=2); tree = cKDTree(pb); best = (9e9, None)
    Ra, Rb = (np.linalg.eigh(np.cov(p.T))[1] for p in (pa, pb))
    for s in np.ndindex(2, 2, 2):
        R = Rb @ np.diag(1 - 2 * np.array(s)) @ Ra.T
        if np.linalg.det(R) < 0: continue
        T = np.eye(4); T[:3, :3] = R; T[:3, 3] = pb.mean(0) - R @ pa.mean(0)
        T, _, _ = trimesh.registration.icp(pa, pb, initial=T, max_iterations=60, reflection=False, scale=False)
        d = tree.query(trimesh.transform_points(pa, T))[0]
        if d.mean() < best[0]: best = (d.mean(), T)
    T = trimesh.registration.icp(a.vertices[::5], b.vertices, initial=best[1], max_iterations=80, reflection=False, scale=False)[0]   # same vertices: exact
    return np.median(cKDTree(b.vertices).query(trimesh.transform_points(a.vertices, T))[0]), T


def lay(m):
    m = m.copy(); m.apply_translation(-np.r_[m.bounds.mean(0)[:2], m.bounds[0][2]]); return m


def contact(m):
    down = (m.face_normals[:, 2] < -.98) & (m.triangles_center[:, 2] < .15)
    steep = (m.face_normals[:, 2] < -np.cos(np.radians(45))) & ~down
    return f"bed contact {m.area_faces[down].sum():.0f} mm2, steep overhang {m.area_faces[steep].sum():.0f} mm2"


def write(n, m):
    assert m.is_watertight and m.body_count == 1, n
    m.export(STL / f"{n}.stl"); trimesh.Scene({n: m}).export(STL / f"{n}.3mf")
    return [round(float(v), 2) for v in m.extents]


if __name__ == "__main__":
    P = build()[1]; path = STL / "manifest.json"; man = json.loads(path.read_text(encoding="utf8")); parts = {p["id"]: p for p in man["parts"]}
    poses = OUT / "source" / "print_poses.json"; saved = json.loads(poses.read_text()) if poses.exists() else {}
    for n, note in CHANGED.items():                      # noenoeil is round, so its pose was set by its flat front face, not fitted
        if n not in saved:                               # measured once, from the V5 print file before it is replaced
            err, T = pose(v5_mesh(f"part__{n}"), trimesh.load(STL / f"{n}.stl")); print(n, "pose error", round(err, 5), "mm"); assert err < .01, n
            saved[n] = T.tolist()
        m = P[f"part__{n}"][0].copy(); m.apply_transform(np.array(saved[n]))
        m = lay(m); p = parts[n]; p["size_mm"] = write(n, m)
        p["orientation"] = ("smooth face down; " if n.startswith("upper_leg") else "broad side down; " if n.startswith("shin") else "as V5: ") + contact(m)
        p["status"] = {"label": "Changed in E5 · not yet printed", "style": "review"}
        if note: p["note"] = note
        elif "ankle servo" not in p["note"]: p["note"] += " E5 opens the two recesses behind the ankle servo so the servo slides in from the front."
        print(n, p["size_mm"], p["orientation"])
    parts["noenoeil"]["name"] = "Eye ring"; parts["battery_casing"]["name"] = "Battery casing (Open Duck holder)"; parts["battery_foot"]["name"] = "Battery foot (WAGO bay)"
    for n, (k, name, note) in NEW.items():
        best = None
        for d in np.vstack([np.eye(3), -np.eye(3)]):     # largest flat face down, then least overhang
            m = lay(P[k][0].copy().apply_transform(trimesh.geometry.align_vectors(d, [0, 0, -1])))
            c = contact(m); s = float(c.split()[2]) - .5 * float(c.split()[-2])
            if best is None or s > best[0]: best = (s, m, c)
        size = write(n, best[1]); print(n, size, best[2])
        row = dict(id=n, name=name, kind="print", material="PLA+ / PETG", qty=1, size_mm=size, files={"stl": f"stl/{n}.stl", "3mf": f"stl/{n}.3mf"},
                   nodes=[n], orientation="auto: " + best[2], status={"label": "New in E5 · not yet printed", "style": "review"}, note=note)
        if n in parts: parts[n].update(row)
        else:
            i = man["parts"].index(parts[{"speaker_amp_bracket": "bottom_head_shell", "camera_bracket": "face_part"}.get(n, "battery_foot")]); man["parts"].insert(i + 1, row); parts[n] = row
    pr = [p for p in man["parts"] if p["kind"] == "print"]; man["summary"].update(print_files=len(pr), printed_pieces=sum(p["qty"] for p in pr))
    path.write_text(json.dumps(man, indent=1, ensure_ascii=False) + "\n", encoding="utf8"); poses.write_text(json.dumps(saved)); print(man["summary"])
