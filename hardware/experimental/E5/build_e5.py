"""E5: fit the Open Duck 2x18650 spring holder into the rear casing and wire it as in the hand drawing.

Assembly frame, millimetres: X forward, Y up, Z to the duck's right. Starts from the V5 model
(source/microquack-v5.glb) plus source/: the boards, casing, deck and wire paths
of Codex's E4, and the finished body shells.
    python build_e5.py                   # needs cadquery trimesh manifold3d scipy numpy
Change BOX after measuring the real holder, print fit_gauge.stl, then print the rest.
"""
import json, sys
from pathlib import Path
import cadquery as cq, numpy as np, trimesh

OUT = Path(__file__).resolve().parent
sys.path.insert(0, str(OUT.parents[1]))
from glb import Model                  # hardware/glb.py
# ---- measure these on the real holder: length, width, depth. The shop page gives no size.
BOX = (77.5, 41.0, 21.0)           # modelled; Open Duck CAD has 76 x 41 x 20
BOX_MAX = (78.2, 42.4, 21.8)       # largest holder that still goes in
UBEC = (35.0, 20.0, 5.8)           # HENGE 4A (max 6A), shop listings; the tray's ledges and side walls follow this width
# ---- casing
X_BACK, X_FRONT, X_IN = -63.0, -37.2, -39.1    # outer back, outer front, inside of the front plate
WALL_BACK, WALL_SIDE = 1.6, 2.0
Z_IN = BOX_MAX[1] / 2 + 0.4                    # cavity half width
Z_OUT = Z_IN + WALL_SIDE
Y_FLOOR, Y_SPLIT, Y_TOP = 59.6, 85.24, 156.8   # floor must stay: 0.6 mm above ground when seated
Y_SEAT = Y_TOP - BOX_MAX[0] - 0.4              # ledges the holder stands on
X_CAV = X_BACK + WALL_BACK
WAGO = 8.4


def box(x, y, z):
    return cq.Workplane("XY").box(x[1] - x[0], y[1] - y[0], z[1] - z[0], centered=False).translate((x[0], y[0], z[0]))


def cyl(x, z, r, y0, y1):
    return cq.Workplane(cq.Plane((x, y0, z), (1, 0, 0), (0, 1, 0))).circle(r).extrude(y1 - y0)


def mesh(shape, tol=0.03):
    v, f = shape.val().tessellate(tol, 0.2) if len(shape.vals()) == 1 else cq.Compound.makeCompound(shape.vals()).tessellate(tol, 0.2)
    m = trimesh.Trimesh([p.toTuple() for p in v], f)
    m.merge_vertices()
    return m


def body(y0, y1):
    """Widened casing outline, rounded at the back."""
    return box((X_BACK, X_FRONT), (y0, y1), (-Z_OUT, Z_OUT)).edges("|Y and <X").fillet(3.8)


def cavity(y0, y1):
    return box((X_CAV, X_IN), (y0, y1), (-Z_IN, Z_IN)).edges("|Y and <X").fillet(1.0)


def make_foot():
    s = body(Y_FLOOR, Y_SPLIT).faces("<Y").edges("<X").chamfer(1.6)
    s = s.cut(cavity(Y_FLOOR + 1.4, Y_SPLIT + 1))
    for k in (-1, 1):
        s = s.union(ledge(k, 2.4))
    s = s.cut(box((X_IN - 1, X_FRONT + 1), (Y_FLOOR + 2.8, 81.6), (-17.6, 17.6)))      # wires leave forward
    for k in (-1, 1):                                          # screw tabs, same holes as V5
        t = box((X_FRONT - .6, -30.2), (80.0, Y_SPLIT), (9.5, 16.5))
        t = t.cut(cyl(-33.7, 13, 1.7, 79, 86)).cut(cyl(-33.7, 13, 3.1, 79, 82.4))
        s = s.union(t if k > 0 else t.mirror("XY"))
    return s


def ledge(k, w):
    """Side ledge the holder stands on; 45 degrees underneath, so it prints without supports."""
    pts = [(Z_IN + .6, Y_SEAT), (Z_IN - w, Y_SEAT), (Z_IN - w, Y_SEAT - .8), (Z_IN + .6, Y_SEAT - .8 - w - .6)]
    f = cq.Face.makeFromWires(cq.Wire.makePolygon([cq.Vector(X_CAV - .4, y, k * z) for z, y in pts], close=True))
    return cq.Workplane(obj=cq.Solid.extrudeLinear(f, cq.Vector(X_IN - X_CAV + .9, 0, 0)))


def make_casing(old):
    """The upper half (charger bay, switch seat, hooks, IMU posts) stays V5/E4; the battery bay is rebuilt."""
    add = body(Y_SPLIT, 157.8).cut(cavity(Y_SPLIT - 1, Y_TOP))
    keep = box((-50, X_FRONT + 1), (Y_SPLIT - 1, 158), (-21.0, 21.0))                  # leave the front openings alone
    new = old.union(mesh(add.cut(keep)))
    a = mesh(body(157.79, 157.8)).vertices
    b = old.section([0, 1, 0], [0, 160.4, 0]).vertices
    b = b[(b[:, 0] < -37.3) & (abs(b[:, 2]) < 21.6)]
    taper = trimesh.convex.convex_hull(np.vstack([a, b])).difference(mesh(box((-61.5, -30), (150, 165), (-19, 19))))
    new = new.union(taper).difference(mesh(cavity(Y_SPLIT - 1, Y_TOP)))
    plug = mesh(box((-42.6, X_IN - .05), (Y_TOP, 157.8), (-12.5, -3.5)))               # E4 cable hole, now above the holder
    new = new.union(plug)
    for k in (-1, 1):                                                                  # two cables pass the deck edge here
        z = sorted((k * 12.6, k * 20.4))
        new = new.difference(mesh(box((X_FRONT - .9, X_FRONT + 2.8), (147.5, 162.8), z)))
    return new


def make_cradle():
    """BMS cradle: hangs under the deck, two PA2 screws through the deck."""
    s = box((-21.9, -20.4), (108.6, 155.4), (-10.4, 10.4))
    s = s.union(box((-25.2, -20.4), (150.2, 155.4), (-10.4, 10.4)))
    for k in (-1, 1):
        s = s.cut(cyl(-22.6, k * 7.5, .85, 149, 156))
        s = s.cut(box((-30, -19), (136.5, 139.5), tuple(sorted((k * 9.4, k * 11)))))   # zip tie
    return s


def make_ubec_tray():
    """The UBEC lies on two ledges, clear of the motor pair that runs under it (wire tops at y 161.8)."""
    wall = UBEC[1] / 2 + .4
    ledge_in = min(wall - 1.5, 10.4)
    s = box((-24.4, 18.0), (158.55, 159.45), (-13.8, 13.8))
    for k in (-1, 1):
        s = s.union(box((-20, 17), (159.4, 162.05), tuple(sorted((k * ledge_in, k * 13.8)))))
        s = s.union(box((-20, 17), (162.0, 165.0), tuple(sorted((k * wall, k * 13.8)))))
        s = s.cut(cyl(-22.6, k * 7.5, 1.2, 158, 160))
        s = s.cut(box((-3, 0.5), (159.45, 161.2), tuple(sorted((k * (ledge_in - .5), k * 15)))))     # zip tie
    return s.cut(box((-20.6, 16.0), (158, 160), (-8.8, 8.8)))                          # cables and raised frame pads


def make_holder():
    L, W, D = BOX
    y0 = Y_SEAT
    s = box((X_CAV + .2, X_CAV + .2 + D), (y0, y0 + L), (-W / 2, W / 2)).edges("|Y and <X").fillet(1.0)
    s = s.cut(box((X_CAV + 1.6, 0), (y0 + 1.5, y0 + L - 1.5), (-W / 2 + 1.2, W / 2 - 1.2)))
    return s.cut(box((-48, 0), (y0 + 22, y0 + L - 22), (-30, 30)))


def access_cuts(P):
    """Room for screws that V5 hides: the two lower shin screws, and the jaw servo retainer under the motor support's rim."""
    z = lambda x, y, r, a, b: mesh(cq.Workplane("XY").center(x, y).circle(r).extrude(b - a).translate((0, 0, a)))
    out = {}
    for side, k in (("right", 1), ("left", -1)):
        m = P[f"part__ankle_{side}"][0]
        for x in (-53.15, -32.65):
            m = m.difference(z(x, 8.29, 2.3, *sorted((k * 40, k * 48.6))))
        out[f"ankle_{side}"] = m
        # With the ankle around it, the servo can only slide in from the front: open the two blind recesses behind it that way.
        # 48.5 ends inside the slot behind the first recess (48.15-48.88); stopping at 48.95 left a 0.07 mm skin.
        m = P[f"part__shin_{side}"][0]
        for x, y, f in ((-42.9, (-3.2, 3.9), 48.5), (-34.5, (17.0, 30.4), 49.8)):
            m = m.difference(mesh(box((x, -28), y, sorted((k * f, k * 56)))))
        out[f"shin_{side}"] = m
    m = P["part__motor_support"][0].difference(mesh(box((22.4, 59.4), (297.4, 303), (-47, -38.35))))
    out["motor_support"] = m.difference(mesh(cyl(4.19, 40.49, 3.1, 277.65, 284)))         # head of one shell screw
    return out


def smooth_shells():
    """The finished outer skins, left-right symmetric. Edited by hand from V5 with a fitted surface, so they are source files, not generated."""
    return {n: trimesh.load(OUT / "source" / f"{n}.stl") for n in ("left_shell", "right_shell")}


def arc_path(pts, r=3.0, n=6):
    """Polyline with rounded corners."""
    p = [np.array(a, float) for a in pts]
    out = [p[0]]
    for a, b, c in zip(p, p[1:], p[2:]):
        u, v = a - b, c - b
        lu, lv = np.linalg.norm(u), np.linalg.norm(v)
        u, v = u / lu, v / lv
        t = min(r, lu * .48, lv * .48)
        for s in np.linspace(0, 1, n):
            out.append((1 - s) ** 2 * (b + u * t) + 2 * s * (1 - s) * b + s * s * (b + v * t))
    out.append(p[-1])
    return np.round([q for i, q in enumerate(out) if i == 0 or np.linalg.norm(q - out[i - 1]) > 1e-3], 3)


def tube(pts, r):
    q = [trimesh.creation.cylinder(r, segment=[a, b], sections=12) for a, b in zip(pts, pts[1:])]
    q += [trimesh.creation.icosphere(subdivisions=1, radius=r).apply_translation(a) for a in pts[1:-1]]
    return trimesh.util.concatenate(q)


RED, BLACK, BLUE, ORANGE = "#e03730", "#242838", "#287be9", "#ff9c20"
dJ, dJ3 = Y_FLOOR + 1.5 + WAGO / 2 - 67.0, Y_FLOOR + 1.6 + WAGO * 1.5 - 76.7           # WAGO move from E4
dB = -4.9                                                                              # BMS move from E4
Y1, Y3 = 66.2 + dJ, 75.9 + dJ3


def port(k, n):
    return (-42.16, Y3 if k == 3 else Y1, {1: (-15.2, -9.6, -4), 2: (4, 9.6, 15.2), 3: (-11.2, -5.6, 0, 5.6, 11.2)}[k][n - 1])


def riser(p, x, z):
    """From a WAGO port, forward out of the foot, then up between the two screw tabs."""
    return [p, (-38.5, p[1], p[2]), (x, p[1] + (3 if p[1] > 70 else 1), z), (x, 88, z)]


def fit_ubec(v):
    """E4 drew the UBEC at 40 x 24 x 8 mm: bring those points to the real size, on the tray's ledges."""
    return (np.asarray(v, float) - (-5, 161, 0)) * (UBEC[0] / 40, UBEC[2] / 8, UBEC[1] / 24) + (-2.5, 162.05, 0)


def make_routes(old):
    R, F = -35.5, -32.2                          # rear and front row of the riser bundle
    o = {r["id"]: r["points"] for r in old}
    yb, yt = 126 + dB, 119 + dB
    def head(p):                                 # E4's neck path, opened up for the thicker motor pair
        x = p[13][0]
        return [(x, 250, p[13][2]), (x, 259.5, -15.0), (x, 289, -15.0), (x, 302.6, -14.6), (x, 302.6, -24 if x < 17 else -21.5)] + p[18:]
    chg = lambda p, x, z, y, lane, end: riser(p, x, z) + [(x, y, z), (-33.2, y + 5.5, lane), (-33.2, 145, lane), (-36.6, 150, lane), (-36.6, 159.8, lane)] + end
    swi = lambda p, x, z, y, lane, xt, zt, zp, *up: riser(p, x, z) + [(x, y, z), (-33.2, y + 5, lane), (-33.2, 145, lane), (-36.6, 150, lane),
                                                                (-36.6, 161.4, lane), (xt, 164.4, zt), *up, (xt, 169.45, zp), (-38.2, 169.45, zp)]
    neck = lambda k, z0, z1, y, i: riser(port(k, 1 if k == 2 else 3), F if k == 2 else R, z0)[:3] + [
        (F if k == 2 else R, y, z0), (-28, y, z0), (-18.55, y, z1), (-18.55, 160.75, z1), (20.3, 160.75, i[0]), (20.3, 178, i[0]), (18, 190, i[0]), (18, 240, i[0])] + i[1]
    S = [
        ("W01", "电池盒", "电池盒 总正 8.4 V", "BMS B+", .8, RED, [(-45, 152.6, 9.75), (-41.9, 152.6, 5), (-42.0, 146, 2.5), (-42.4, 126, 2.5), (-38, 121.5, 3.5), (-30, yb, 7), (-23.55, yb, 7)]),
        ("W02", "电池盒", "电池盒 中点 4.2 V", "BMS BM", .8, BLUE, [(-45, 82.6, 0), (-42.4, 85, 0), (-42.4, 119, 0), (-38, yb, 0), (-23.55, yb, 0)]),
        ("W03", "电池盒", "电池盒 总负 0 V", "BMS B−", .8, BLACK, [(-45, 152.6, -9.75), (-41.9, 152.6, -5), (-42.0, 146, -2.5), (-42.4, 126, -2.5), (-38, 121.5, -3.5), (-30, yb, -7), (-23.55, yb, -7)]),
        ("W04", "常电正极", "BMS P+", "J1.2", 1.05, RED, riser(port(1, 2), F, -4.2) + [(F, yt - 3, -4.2), (-29, yt, -2), (-23.55, yt, -2)]),
        ("W05", "充电", "USB-C 充电板 BAT", "J1.1", .78, RED, chg(port(1, 1), F, -6.9, 98.5, -18.3, [(-33.4, 163.4, -14.6), (-38.5, 163.25, -12.4), (-41, 163.2, -6.5), (-41, 161.5, -5.2)])),
        ("W06", "开关", "J1.3", "S1 中脚", 1.05, RED, swi(port(1, 3), F, -1.5, 108.5, 15.5, -35.7, 10, 0, (-35.7, 165.2, 0))),
        ("W07", "开关", "S1 边脚", "J2.3", 1.05, RED, swi(port(2, 3), F, 6.6, 98.5, 18.2, -33.0, 13.4, 3)),
        ("W08", "电机板", "J2.1", "电机板 DC+", 1.05, RED, neck(2, 1.2, 1.2, 102.6, (-1.5, head(o["W24"])))),
        ("W09", "UBEC", "J2.2", "UBEC IN+", 1.05, RED, riser(port(2, 2), F, 3.9) + [(F, 102.6, 3.9), (-28, 102.6, 3.9), (-18.55, 102.6, 3.9), (-18.55, 162.0, 3.9)]),
        ("W10", "公共负极", "BMS P−", "J3.2", 1.05, BLACK, riser(port(3, 2), R, -3.3) + [(R, yt - 2, -3.3), (-30, yt, -7), (-23.55, yt, -7)]),
        ("W11", "充电", "USB-C 充电板 GND", "J3.1", .78, BLACK, chg(port(3, 1), R, -6.2, 106, -15.5, [(-35.6, 161.7, -14.0), (-40, 161.5, -12.0), (-41.5, 161.5, -8.4)])),
        ("W12", "电机板", "J3.3", "电机板 DC−", 1.05, BLACK, neck(3, 1.2, -1.5, 105.8, (-4.2, head(o["W25"])))),
        ("W13", "UBEC", "J3.4", "UBEC IN−", 1.05, BLACK, riser(port(3, 4), R, 3.9) + [(R, 105.8, 3.9), (-28, 105.8, 3.9), (-18.55, 105.8, 6.6), (-18.55, 162.0, 6.6)]),
    ]
    up = lambda p: [fit_ubec([p[0]])[0].tolist()] + [[x + 2.5, y + 1.05, z] for x, y, z in p[1:2]] + p[2:]
    def side(p, x):                              # beside the motor pair where both pass under the head carrier
        z = p[2][2]
        return [p[0], (x, 298, -17.5), (x, 302.4, -17.5), (x, 302.4, z), (x - 1.4, 314, z)] + p[4:]
    S += [("W14", "5 V", "UBEC OUT 5 V", "T+ 头部分线", .72, ORANGE, up(o["W18"])), ("W15", "5 V", "T+ 头部分线", "Pi 5V（脚 2）", .72, ORANGE, side(o["W19"], 21.8)),
          ("W16", "5 V", "UBEC OUT GND", "T− 头部分线", .72, BLACK, up(o["W21"])), ("W17", "5 V", "T− 头部分线", "Pi GND（脚 6）", .72, BLACK, side(o["W22"], 23.8)),
          ("W18", "5 V", "T+ 头部分线", "嘴舵机 +", .52, ORANGE, o["W20"]), ("W19", "5 V", "T− 头部分线", "嘴舵机 −", .52, BLACK, o["W23"])]
    out = []
    for i, g, a, b, r, c, p in S:
        q = arc_path(p, 4.0 if r > .7 else 1.5)
        L = float(np.linalg.norm(np.diff(q, axis=0), axis=1).sum())
        ins = 11 if "J" in (a[0], b[0]) else 0
        ex = 45 if i in ("W08", "W12", "W14", "W16") else {"W01": 25, "W02": 80, "W03": 25}[i] if i in ("W01", "W02", "W03") else 15 if ins else 8
        out.append(dict(id=i, group=g, source=a, target=b, r=r, color=c, points=q.tolist(), length=round(L, 2), insert=ins, extra=ex,
                        trial=int(np.ceil((L + ins + ex) / 5) * 5), status="按占位端子估算，先试弯再裁线"))
    return out


def load_base():
    """Every V5 part in assembly millimetres, with E4's parts on top. Returns {node: (mesh, hex colour)}."""
    M = Model(); o = {}
    kind = {5126: "<f4", 5125: "<u4", 5123: "<u2", 5121: "u1"}
    def read(i, k):
        a = M.doc["accessors"][i]
        return np.frombuffer(M.chunks[a["bufferView"]], kind[a["componentType"]], a["count"] * k, a.get("byteOffset", 0)).reshape(-1, k)
    for n in M.doc["nodes"]:
        if "mesh" not in n or n["name"].startswith("electronics__"): continue
        q = M.doc["meshes"][n["mesh"]]["primitives"]
        m = trimesh.util.concatenate([trimesh.Trimesh(read(p["attributes"]["POSITION"], 3), read(p["indices"], 1).reshape(-1, 3), process=False) for p in q])
        m.apply_transform(M.world(n["name"])); m.merge_vertices()
        c = M.doc["materials"][q[0].get("material", 0)].get("pbrMetallicRoughness", {}).get("baseColorFactor", [.8] * 3)
        o[n["name"]] = (m, "#%02x%02x%02x" % tuple(int(255 * v ** (1 / 2.2)) for v in c[:3]))
    s = trimesh.load(OUT / "source" / "e4_parts.glb")
    for n in s.graph.nodes_geometry:
        T, k = s.graph[n]; m = trimesh.Trimesh(s.geometry[k].vertices, s.geometry[k].faces, process=False)
        m.apply_transform(T); m.merge_vertices()
        o[n] = (m, "#%02x%02x%02x" % tuple(int(v) for v in s.geometry[k].visual.material.baseColorFactor[:3]))
    return o


def build():
    E4 = load_base()
    old = json.loads((OUT / "source" / "wiring-E4.json").read_text(encoding="utf8"))["routes"]
    P = {n: v for n, v in E4.items() if not (n.startswith(("W", "BAT_", "TRAY_", "M_")))}
    move = lambda pre, t: [P[n][0].apply_translation(t) for n in P if n.startswith(pre)]
    move(("J1", "J2"), (0, dJ, 0)); move("J3", (0, dJ3, 0)); move("BMS_", (0, dB, 0))
    for n in P:
        if n.startswith("U_"): P[n][0].vertices = fit_ubec(P[n][0].vertices)
    cqs = dict(battery_foot=make_foot(), bms_cradle=make_cradle(), ubec_tray=make_ubec_tray(), holder_reference=make_holder())
    casing = make_casing(E4["part__battery_casing"][0])
    P["part__battery_casing"] = (casing, E4["part__battery_casing"][1])
    P["part__battery_foot"] = (mesh(cqs["battery_foot"]), E4["part__battery_foot"][1])
    deck = P["part__trunk_base"][0]
    for k in (-1, 1):
        deck = deck.difference(mesh(cyl(-22.6, k * 7.5, 1.1, 154, 159)))
    P["part__trunk_base"] = (deck, P["part__trunk_base"][1])
    for n, m in {**access_cuts(P), **smooth_shells()}.items():
        P[f"part__{n}"] = (m, P[f"part__{n}"][1])
    P["TRAY_cradle"] = (mesh(cqs["bms_cradle"]), "#445b73")
    P["UT_tray"] = (mesh(cqs["ubec_tray"]), "#445b73")
    for k in (-1, 1):
        P[f"TRAY_screw{k}"] = (mesh(cyl(-22.6, k * 7.5, 1.0, 151.5, 159.45).union(cyl(-22.6, k * 7.5, 1.9, 159.45, 161.0))), "#b8c6c9")
        P[f"BAT_cell{k}"] = (mesh(cyl(X_CAV + 1.7 + 9.3, k * 9.75, 9.25, Y_SEAT + 6.2, Y_SEAT + 71.2)), "#357e9e")
        for e, y in (("a", Y_SEAT + 1.6), ("b", Y_SEAT + BOX[0] - 6.1)):
            P[f"BAT_contact{k}{e}"] = (mesh(cyl(X_CAV + 11, k * 9.75, 3.5, y, y + 4.4)), "#b7bdc8")
    P["BAT_holder"] = (mesh(cqs["holder_reference"]), "#23282d")
    for i, z in enumerate((0, 3)):                                     # both poles of S1 in parallel
        P[f"SW_bridge{i}"] = (tube([(-38.4, 169.45, z), (-38.4, 172.45, z)], .4), "#e1b453")
    routes = make_routes(old)
    for r in routes:
        P[r["id"]] = (tube(np.array(r["points"]), r["r"]), r["color"])
    from servo_access import apply_access
    from clearances import apply_clearances
    from speaker import apply_speaker
    from screw_holes import apply_screw_holes
    from jaw_pivot import apply_jaw_pivot
    from camera import apply_camera
    apply_access(P); apply_clearances(P); apply_speaker(P); apply_screw_holes(P); apply_jaw_pivot(P); apply_camera(P)
    deck = P["part__trunk_base"][0]
    gauge = body(0, 10).cut(cavity(-1, 11)).cut(box((X_IN - 1, X_FRONT + 1), (-1, 11), (-17.6, 17.6)))
    return E4, P, routes, cqs, casing, deck, gauge


if __name__ == "__main__":
    E4, P, routes, cqs, casing, deck, gauge = build()
    cq.exporters.export(gauge, str(OUT / "fit_gauge.step")); mesh(gauge).export(OUT / "fit_gauge.stl")
    (OUT / "wiring-E5.json").write_text(json.dumps(dict(model="Microquack E5", units="mm", axes="X forward / Y up / Z robot right", routes=routes), ensure_ascii=False, indent=1), encoding="utf8")
    changed = [n for n in P if n in ("TRAY_cradle", "UT_tray") or n.startswith("part__") and (n not in E4 or P[n][0] is not E4[n][0])]
    if "--export" in sys.argv:              # the parts in the assembly frame, for other CAD programs; out/ is not in git
        from camera import bracket as camera_bracket
        from speaker import bracket as speaker_bracket
        out = OUT / "out"; out.mkdir(exist_ok=True)
        for n, s in {**cqs, "speaker_amp_bracket": speaker_bracket(), "camera_bracket": camera_bracket()}.items(): cq.exporters.export(s, str(out / f"{n}.step"))
        for n in changed: P[n][0].export(out / f"{n.removeprefix('part__')}.stl")
    for n in changed:
        m = P[n][0]; print(n, "watertight", m.is_watertight, "bodies", m.body_count, "cm3", round(m.volume / 1000, 2), m.bounds.round(2).tolist())
    for r in routes: print(r["id"], r["source"], "->", r["target"], r["length"], r["trial"])
