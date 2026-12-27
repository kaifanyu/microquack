"""Redraw the screws, washers and nuts in the base model of E5, hardware/experimental/E5/source/microquack-v5.glb.

Position, length, head diameter and head height are those of the assembly, except that the ankle cap screws are
PA1.6 x 4 as in the parts list (x 5 almost bottoms out). What this script adds is the
real shape: button heads with a hex socket, pan heads with a cross recess, threads, points and hex nuts.

- M3 machine screws: ISO 7380-1 button head (5.7 x 1.65 mm, 2 mm hex socket, 1.04 mm deep), 0.5 mm pitch.
- Washers: DIN 433 (6 x 0.5 mm) and ISO 7089 (7 x 0.5 mm). Nuts: ISO 4032, 5.5 mm across flats, 2.4 mm.
- PA self-tapping screws: pan head, cross recess, pointed. Pitch of the nearest ISO 1478 size
  (ST1.5: 0.5, ST1.9: 0.6, ST2.9: 1.1 mm). Recess and core diameters are typical values; check your screws.

Usage, from the repo root (needs numpy and trimesh), then rebuild the site model and the simulation:
    python hardware/make_screws.py
    python hardware/experimental/E5/make_site_model.py
    python sim/glb_to_mjcf.py
"""
import numpy as np
import trimesh

from glb import Model

# Every ring of a screw uses these angles. They include the corners of the hex and of the cross.
ARM = .30                                             # half width of a cross arm / its length
CORNERS = [q * np.pi / 2 + a for q in range(4) for a in (-np.arctan(ARM), np.arctan(ARM), np.pi / 4)]
ANGLES = np.unique(np.round(np.mod([*np.arange(0, 2 * np.pi, np.pi / 18), *CORNERS], 2 * np.pi), 9))
COS, SIN = np.cos(ANGLES), np.sin(ANGLES)
ROWS = 3                                              # thread rows per pitch: root, crest, crest


def hexagon(across_flats):
    return across_flats / 2 / np.cos(np.mod(ANGLES, np.pi / 3) - np.pi / 6)


def cross(length):
    with np.errstate(divide="ignore"):
        c, s = abs(COS), abs(SIN)
        return np.maximum(np.minimum(length / c, ARM * length / s), np.minimum(length / s, ARM * length / c))


def rings(*profile):
    """Closed solid through (radius, height) rings, bottom to top. Each value is one number or one per angle."""
    n = len(ANGLES)
    V = [np.column_stack([r * COS, r * SIN, np.broadcast_to(z, n)]) for r, z in profile]
    j, k = np.arange(n), np.roll(np.arange(n), -1)
    F = [np.column_stack(t) for i in range(len(V) - 1) for a, b in [(i * n, i * n + n)]
         for t in ((a + j, a + k, b + k), (a + j, b + k, b + j))]
    return V, F


def solid(V, F):
    m = trimesh.Trimesh(np.concatenate(V), np.concatenate(F), process=False)
    m.merge_vertices(digits_vertex=6)
    m.update_faces(m.nondegenerate_faces())
    m.remove_unreferenced_vertices()
    assert m.is_watertight, "open mesh"
    if m.volume < 0:
        m.invert()
    return m


def thread(length, major, minor, pitch, threaded, point):
    """Shank rings from the tip (z = -length) up to the head (z = 0), as a grid that follows the helix."""
    n, turns = len(ANGLES), threaded / pitch
    k = np.arange(int(np.ceil((turns + 1) * ROWS)) + 1)[:, None]
    up = (k / ROWS - ANGLES / (2 * np.pi)) * pitch     # height above the tip
    inside = (up > 0) & (up < threaded)
    up = np.clip(up, 0, threaded)
    r = np.where(k % ROWS == 0, minor, major) / 2 * np.ones(n)
    r[~inside] = minor / 2
    if point:                                         # cone
        r *= np.minimum(1, (up + .03) / point)
    else:                                             # 45 degree end chamfer
        r = np.minimum(r, minor / 2 - .05 + up)
    V = [np.column_stack([r[i] * COS, r[i] * SIN, up[i] - length]) for i in range(len(k))]
    F, last = [], len(k) - 1
    idx = lambda row, col: np.clip(row, 0, last) * n + col
    for i in range(last):
        j = np.arange(n - 1)
        F += [np.column_stack([idx(i, j), idx(i, j + 1), idx(i + 1, j + 1)]),
              np.column_stack([idx(i, j), idx(i + 1, j + 1), idx(i + 1, j)])]
        # After a full turn the grid meets itself one pitch lower.
        a, b, c, d = idx(i, n - 1), idx(i - ROWS, 0), idx(i + 1 - ROWS, 0), idx(i + 1, n - 1)
        F.append(np.array([[a, b, c], [a, c, d]]))
    return V, F


def button_head(dk, k, socket, depth):
    flat = socket / 2 / np.cos(np.pi / 6) + .12       # rim of the socket
    edge = .18                                        # short cylinder above the seat
    t = np.linspace(0, 1, 8)
    # Circle through (dk/2, edge) and (flat, k), centred on the axis.
    c = (flat ** 2 + k ** 2 - (dk / 2) ** 2 - edge ** 2) / (2 * (k - edge))
    R = np.hypot(dk / 2, edge - c)
    a0, a1 = np.arctan2(edge - c, dk / 2), np.arctan2(k - c, flat)
    dome = [(R * np.cos(a0 + (a1 - a0) * u), c + R * np.sin(a0 + (a1 - a0) * u)) for u in t]
    hexa = hexagon(socket)
    return [(dk / 2 - .06, 0), (dk / 2, .06), *dome, (hexa, k - .08), (hexa, k - depth), (.01, k - depth - .25)]


def pan_head(dk, k, recess):
    t = np.linspace(0, np.pi / 2, 7)
    side = [(dk / 2 * (.66 + .34 * np.cos(a)), k * (.38 + .54 * np.sin(a))) for a in t]
    rim = side[-1][0]
    crown = lambda r: k - .08 * k * (r / rim) ** 2     # slightly domed top
    top = cross(recess / 2)
    return [(dk / 2 - .05, 0), (dk / 2, .05), *side, (recess / 2 * 1.08, crown(recess / 2 * 1.08)), (top, crown(top)),
            (top * .55, k * .45), (.01, k * .3)]


def screw(length, major, minor, pitch, head, threaded=None, point=0):
    """One closed solid: the seat under the head is z = 0, the head is above it."""
    threaded = threaded or length
    V, F = thread(length, major, minor, pitch, threaded, point)
    rows = len(V)
    shank = [(major / 2, threaded - length + .1), (major / 2, 0)] if threaded < length else [(minor / 2, 0)]
    HV, HF = rings((minor / 2, threaded - length), *shank, *head)
    n = len(ANGLES)
    # Caps: the tip, and the bottom of the recess. The head's first ring lies on the last thread row.
    base, total = rows * n, (rows + len(HV)) * n
    F += [f + base for f in HF]
    j, k = np.arange(n), np.roll(np.arange(n), -1)
    V += HV + [np.array([[0, 0, -length], [0, 0, head[-1][1]]])]
    F += [np.column_stack([np.full(n, total), k, j]), np.column_stack([np.full(n, total + 1), total - n + j, total - n + k])]
    return solid(V, F)


def ring(bore, *outer):
    """Closed ring: the outer profile bottom to top, then back down the bore."""
    V, F = rings(*outer, (bore / 2, outer[-1][1]), (bore / 2, outer[0][1]), outer[0])
    return solid(V, F)


def washer(od, thick, bore=3.2, top=0):
    r = od / 2
    return ring(bore, (r - .05, top - thick), (r, top - thick + .05), (r, top - .05), (r - .05, top))


def nut(bottom, s=5.5, m=2.4):
    h = hexagon(s)
    lean = (h - s / 2) * np.tan(np.pi / 6) + .03       # 30 degree corner chamfer
    return ring(3.04, (s / 2 - .05, bottom), (h, bottom + lean), (h, bottom + m - lean), (s / 2 - .05, bottom + m))


M3 = dict(major=3.0, minor=2.39, pitch=.5, head=button_head(5.7, 1.65, 2.0, 1.04))
CLAMP = 51.43                                         # distance between the two head clamp bolts


def shapes():
    """kind -> (mesh, label, what the viewer says about it)"""
    tap = "Pan head with a cross recess, self-tapping, pointed. Head size from the assembly; thread pitch from ISO 1478."
    iso = "Button head to ISO 7380-1 with a 2 mm hex socket."
    bolt = trimesh.util.concatenate([screw(30, threaded=18, **M3), nut(-29.22)])
    far = bolt.copy()
    far.apply_translation([0, CLAMP, 0])
    return {
        "PA1.6x4": (screw(4, 1.6, 1.05, .5, pan_head(3.0, 1.18, 1.7), point=1.3), "PA1.6 × 4 self-tapping screw", tap),
        "PA2x5": (screw(5, 2.0, 1.35, .6, pan_head(3.8, 1.41, 2.1), point=1.6), "PA2 × 5 self-tapping screw", tap),
        "PA2x8": (screw(8, 2.0, 1.35, .6, pan_head(4.4, 1.62, 2.3), point=1.6), "PA2 × 8 self-tapping screw", tap),
        "M3x6": (screw(6, **M3), "M3 × 6 button-head screw", iso),
        "M3x8": (trimesh.util.concatenate([screw(8, **M3), washer(6, .5)]), "M3 × 8 button-head screw and DIN 433 washer", iso),
        "PA3x5": (trimesh.util.concatenate([screw(5, 3.0, 2.2, 1.1, pan_head(6.0, 2.0, 3.0), point=2.0), washer(7, .5)]),
                  "PA3 × 5 retaining screw and ISO 7089 washer", tap),
        "clamp": (trimesh.util.concatenate([bolt, far]), "Head clamp: two M3 × 30 button-head bolts and M3 nuts", iso),
    }


# node -> (kind, seat under the head in the assembly frame (mm), direction the head points)
PLACES = {}


def place(kind, names, seats, head):
    PLACES.update({name: (kind, seat, head) for name, seat in zip(names, seats, strict=True)})


def numbered(name, *numbers):
    return [f"{name} {n}" if n > 1 else name for n in numbers]


ANKLE = [(-40.5, -2.437), (-45.312, -2.437), (-45.312, 2.375), (-40.5, 2.375)]
place("PA1.6x4", numbered("PA1.6×4 screw", 1, 2, 3, 4), [(x, y, 42.59) for x, y in ANKLE], (0, 0, -1))
place("PA1.6x4", numbered("PA1.6×4 screw", 5, 6, 7, 8), [(x, y, -42.59) for x, y in ANKLE], (0, 0, 1))
place("PA2x5", numbered("PA2×5 screw", 3, 4), [(x, -.031, 41.91) for x in (-52.156, -33.656)], (0, 0, -1))
place("PA2x5", numbered("PA2×5 screw", 1, 2), [(x, -.031, -41.91) for x in (-52.156, -33.656)], (0, 0, 1))
place("PA2x8", numbered("PA2×8 screw", 1, 2), [(-16.75, 162, -41.12), (10, 162, -40.38)], (0, 0, -1))
place("PA2x8", numbered("PA2×8 screw", 3, 4), [(-16.75, 162, 41.12), (10, 162, 40.38)], (0, 0, 1))
place("PA2x8", numbered("PA2×8 screw", 5, 6, 7, 8),
      [(x, 157.88, z) for z in (5.125, -5.125) for x in (-9.438, 10.562)], (0, 1, 0))
for first, y0, order in ((1, 163.75, ((-7, 0), (0, -7), (7, 0), (0, 7))), (5, 235.75, ((7, 0), (0, 7), (-7, 0), (0, -7)))):
    four = range(first, first + 4)
    place("M3x8", numbered("M3×8 screw", *four), [(35.125 + x, y0 + y, 25.81) for x, y in order], (0, 0, 1))
    place("M3x6", numbered("M3×6 screw", *four), [(35.125 + x, y0 + y, -21.62) for x, y in order], (0, 0, -1))
place("PA3x5", ["reference__neck_aux_center_retainer", "reference__upper_neck_center_retainer"],
      [(35.125, 163.75, 20.68), (35.125, 235.75, 20.68)], (0, 0, 1))
place("clamp", ["reference__head_clamp_fasteners"], [(-9.38, 291.9, 38.215)], (0, 1, 0))


def main():
    model = Model()
    for node in model.doc["nodes"]:                   # the older model had the wrong size on these
        node["name"] = node.get("name", "").replace("M3×5 screw", "M3×8 screw").replace("PA1.6×5 screw", "PA1.6×4 screw")
    steel = model.material("Screw steel", baseColorFactor=[.62, .64, .67, 1], metallicFactor=.35, roughnessFactor=.3)
    meshes = {}
    for kind, (m, label, note) in shapes().items():
        assert m.is_watertight, kind
        s = trimesh.graph.smooth_shade(m, angle=np.radians(35))
        meshes[kind] = model.mesh(f"screw_{kind}", s.vertices, s.vertex_normals, s.faces, steel), label, note
        print(f"{kind:8s} {len(m.faces):5d} triangles, {m.volume * 7.85e-3:.2f} g in steel")
    missing = [n["name"] for n in model.doc["nodes"] if "mesh" in n and n["name"] not in PLACES
               and ("screw" in n["name"] or n["name"].startswith("reference__"))]
    assert not missing, missing
    for name, (kind, seat, head) in PLACES.items():
        z = np.array(head, float)
        world = np.eye(4)
        world[:3, :3] = np.column_stack([(1, 0, 0), np.cross(z, (1, 0, 0)), z])
        world[:3, 3] = seat
        node = model.node(name)
        M = np.linalg.inv(model.world(model.parent(name))) @ world
        for key in ("translation", "rotation", "scale"):
            node.pop(key, None)
        node["matrix"] = M.T.ravel().round(9).tolist()
        node["mesh"], label, note = meshes[kind]
        node["extras"] = {"kind": "reference_hardware", "reference_label": label, "fit_scope": note}
    model.save()
    print(f"{len(PLACES)} nodes, {model.path.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
