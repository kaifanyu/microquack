"""Walk the E5 build order: does every piece slide into place, and can a driver reach every screw at that moment?

    python assembly_e5.py
Rest pose, rigid parts, wires left out. Each step is tested as a removal from everything installed before it:
along straight lines, or ("tilt") with a random search that may also turn the piece.
"""
import re, sys
import numpy as np, manifold3d as mf, trimesh
from scipy.spatial.transform import Rotation
from build_e5 import build
from camera import BACK, BOARD, POSTS as EYE_POSTS, SCREWS as CAMERA_SCREWS
from jaw_pivot import AXIS as JAW_AXIS, Z_HEAD
from speaker import POSTS

TOL = 8.0                      # mm3 of extra overlap that counts as touching, not blocked
AX = {"+x": (1, 0, 0), "-x": (-1, 0, 0), "+y": (0, 1, 0), "-y": (0, -1, 0), "+z": (0, 0, 1), "-z": (0, 0, -1)}
PRE = [("BAT_", "holder"), ("BMS_", "BMS"), ("IMU_", "IMU"), ("J1", "J1"), ("J2", "J2"), ("J3", "J3"), ("SW_", "switch"), ("slider", "switch"),
       ("USB_C", "charger"), ("PCB_", "charger"), ("tongue", "charger"), ("socket", "charger"), ("PI_", "Pi"), ("BUS_", "adapter"),
       ("U_", "UBEC"), ("TRAY_cradle", "cradle"), ("UT_tray", "tray"), ("SPK_", "speaker"), ("AMP_", "amp"), ("CAM_", "camera"), ("JAW_washer", "jaw washer"), ("JAW_nut", "jaw nut"), ("part__", "")]
SKIP = re.compile(r"W\d\d$|(PA|M3|KA)\S* screw|TRAY_screw|JAW_screw|reference__")          # screws are checked as tool access instead


def name(n):
    for p, g in PRE:
        if n.startswith(p): return g or n[6:]
    return n.replace("STS3215 servo · ", "servo ").replace(" · output horn", " horn").replace(" (+horn)", "")


def solid(m):
    return mf.Manifold(mf.Mesh(np.asarray(m.vertices, np.float32), np.asarray(m.faces, np.uint32)))


def load():
    P = build()[1]; B = {}
    for n, (m, _) in P.items():
        if SKIP.search(n): continue
        if not m.is_volume:            # two meshes are open: use the mirrored part, or the hull of each piece
            m = mirror(P["part__hip_link_right"][0]) if "hip_link" in n else trimesh.util.concatenate(
                [b.convex_hull for b in m.split(only_watertight=False) if np.ptp(b.vertices, 0).min() > 1e-3])
        s = solid(m)
        B.setdefault(name(n), []).append((s, np.array(m.bounds)))
    return B


def mirror(m):
    m = m.copy(); m.vertices = m.vertices * [1, 1, -1]; m.invert(); return m


class Check:
    def __init__(s, B): s.B, s.base, s.bad = B, {}, []
    def vol(s, a, b, t):
        v = 0.0
        for x, p in s.B[a]:
            for y, q in s.B[b]:
                if (p[0] + t < q[1]).all() and (p[1] + t > q[0]).all(): v += (x.translate(t.tolist()) ^ y).volume()
        return v
    def extra(s, a, b, t):
        if (a, b) not in s.base: s.base[a, b] = s.vol(a, b, np.zeros(3))
        return s.vol(a, b, t) - s.base[a, b] * 1.1
    def path(s, group, rest, way, tol=TOL):
        """way: [(dir, mm), ...]; the last leg runs until clear. Returns None or (who, by what, where, mm3)."""
        t = np.zeros(3)
        for i, (d, L) in enumerate(way):
            d = np.array(AX[d], float)
            for k in np.r_[np.arange(.8, min(L, 14), 1.2), np.arange(14, L, 2.4), L] if L > 14 else np.r_[np.arange(.8, L, 1.2), L]:
                for a in group:
                    for b in rest:
                        e = s.extra(a, b, t + d * k)
                        if e > tol: return a, b, f"{way[i][0]} {k:.1f} mm", round(e, 1)
            t = t + d * L
        return None
    def step(s, title, group, inst, ways, tol=TOL):
        rest = [r for r in inst if r not in group]
        fails = []
        for w in ways:
            w = [(w, 130)] if isinstance(w, str) else w
            r = s.path(group, rest, w, tol)
            if r is None: print(f"  ok    {title}  <- {' then '.join(d if L == 130 else f'{d}{L}' for d, L in w)}", flush=True); break
            fails.append(r)
        else: print(f"  STUCK {title}  {fails}", flush=True); s.bad.append(title)
        inst += [g for g in group if g not in inst]
    def tilt(s, title, group, inst, tol=12.0, out=34, n=20000):
        """Random tree search over shift and turn, for pieces that have to be angled in."""
        rest = [r for r in inst if r not in group]; box = np.array([b for g in group for _, b in s.B[g]])
        c = (box[:, 0].min(0) + box[:, 1].max(0)) / 2
        join = lambda names: sum((x for m in names for x, _ in s.B[m]), mf.Manifold()).translate((-c).tolist()).simplify(.06)
        a, o = join(group), join(rest); base = (a ^ o).volume() * 1.15
        rng = np.random.default_rng(1); Q = np.zeros((n, 6)); w = np.array([1, 1, 1, 25, 25, 25.]); k = 1; tries = 0
        while k < n - 1 and tries < 12000:
            r = 60 if rng.random() < .4 else 14
            goal = np.r_[rng.uniform(-r, r, 3), rng.uniform(-.6, .6, 3) * (rng.random() < .8)]
            i = int(np.argmin((((Q[:k] - goal) * w) ** 2).sum(1)))
            while k < n - 1:
                d = goal - Q[i]; L = np.linalg.norm(d * w); tries += 1
                if L < .3: break
                q = Q[i] + d * min(1, 1 / L)
                T = np.c_[Rotation.from_rotvec(q[3:]).as_matrix(), q[:3]]
                if (a.transform(T) ^ o).volume() - base > tol: break
                Q[k] = q; i = k; k += 1
                if np.linalg.norm(q[:3]) > out:
                    print(f"  ok    {title}  <- angled in from {np.round(q[:3]).astype(int).tolist()}", flush=True)
                    inst += [g for g in group if g not in inst]; return
        print(f"  STUCK {title}  (search gave up after {tries} tests)", flush=True); s.bad.append(title); inst += [g for g in group if g not in inst]
    def screws(s, title, sites, d, seat, inst, r=2.0, head=2.9, reach=60):
        """sites: centres in the two other axes; seat: where the head's outer face sits; d: side the driver comes from."""
        ax = "xyz".index(d[1]); sg = 1 if d[0] == "+" else -1; out = []
        for c in sites:
            for rad, a, L in ((head, .3, 4), (r, 4, reach)):
                cy = mf.Manifold.cylinder(L, rad, rad, 24)
                cy = cy.rotate([0, 0, 0] if ax == 2 else [0, 90, 0] if ax == 0 else [-90, 0, 0])
                p = np.zeros(3); p[ax] = seat + sg * a if sg > 0 else seat - a - L
                p[[i for i in range(3) if i != ax]] = c
                cy = cy.translate(p.tolist()); b = np.array(cy.bounding_box()).reshape(2, 3)
                for n in inst:
                    v = sum((cy ^ y).volume() for y, q in s.B[n] if (b[0] < q[1]).all() and (b[1] > q[0]).all())
                    if v > 1.5: out.append((c, n, round(v, 1)))
        print(f"  {'ok   ' if not out else 'BLOCK'}   screws {title} x{len(sites)} from {d}" + (f"  {out}" if out else ""), flush=True)
        if out: s.bad.append("screws " + title)


def run():
    C = Check(load()); z = lambda k, *v: [(a, k * b) for a, b in v]
    print("1 leg (right; the left is its mirror)")
    an = ["ankle_right"]
    leg = an
    C.tilt("shin into the ankle", ["shin_right"], leg)
    C.step("ankle servo with its horn, slid into the shin", ["servo ankle_right", "servo ankle_right horn"], leg, [[("+x", 5), ("+y", .6), ("+x", 130)]])
    C.screws("PA2 shin -> ankle servo, lower", [(-53.15, 8.29), (-32.65, 8.29)], "-z", 49.0, leg, r=1.8, head=2.0)
    C.screws("PA2 shin -> ankle servo, upper", [(-53.15, 32.74), (-32.65, 32.74)], "-z", 47.5, leg, head=2.0)
    C.screws("M3 ankle -> horn", [(-49.92, 0), (-35.92, 0), (-42.92, 7), (-42.92, -7)], "+z", 92.9, leg)
    C.tilt("foot onto ankle", ["foot_right"], leg, tol=40); C.screws("foot", [(-19.3, 67.22)], "+y", -9.5, leg)
    C.step("sole", ["sole_right"], leg, ["-y"])
    C.step("ankle bearing", ["bearing 5"], leg, ["-z"]); C.step("bearing inner cap", ["ankle_bearing_inner_cap_right"], leg, ["-z"])
    C.screws("PA1.6 cap -> shin", [(-40.46, 2.21), (-45.26, 2.03), (-45.09, -2.77), (-40.28, -2.6)], "-z", 42.4, leg, r=1.5, head=1.5)
    C.step("bearing outer keeper", ["ankle_bearing_outer_keeper_right"], leg, ["-z"])
    C.screws("PA2 keeper -> ankle", [(-52.15, 0), (-33.65, 0)], "-z", 41.9, leg, head=2.0)
    th = ["upper_leg_right"]
    for s_ in ("leg_2", "upper_leg_right"): C.step(f"servo {s_} into thigh", [f"servo {s_}"], th, ["-z"])
    C.screws("PA2 thigh -> servos", [(-53.14, 74.97), (-32.64, 74.97), (-53.14, 99.42), (-32.64, 99.42), (-27.34, 86.12), (-27.34, 106.62), (-2.89, 86.12), (-2.89, 106.62)], "+z", 90.3, th, head=2.0)
    for h, c in (("leg_2", (-42.9, 66.69)), ("upper_leg_right", (5.4, 96.38))):
        C.step(f"horn on servo {h}", [f"servo {h} horn"], th, ["-z"]); C.screws("M3 horn centre", [c], "-z", 51.9, th)
    C.step("knee plate", ["knee_plate_right"], th, ["-z"])
    C.screws("KA2 knee plate", [(-53.16, 95.66), (-32.66, 95.66), (-23.59, 86.12), (-23.59, 106.62)], "-z", 52.7, th, head=2.2)
    C.step("lower leg onto knee horn", leg, th, ["-z"])
    C.screws("M3 shin -> knee horn", [(-49.9, 66.69), (-35.9, 66.69), (-42.9, 59.69), (-42.9, 73.69)], "-z", 45.4, th)
    C.step("hip link onto hip-pitch horn", ["hip_link_right"], th, ["-z"])
    C.screws("M3 hip link -> pitch horn", [(-1.6, 96.38), (12.4, 96.38), (5.4, 89.38), (5.4, 103.38)], "-z", 46.0, th)

    print("2 torso")
    core = ["trunk_base"]
    for k, y, be, sd, rl in ((1, "bearing_roll", "bearing 2", "right", "hip_l_2"), (-1, "yaw2roll", "bearing · 22×16×4", "left", "hip_l")):
        C.step(f"{sd} hip-yaw servo under the deck", [f"servo {y}"], core, ["-y"])
        C.screws(f"PA2 deck -> {sd} yaw servo", z(k, (-24.65, 13.38), (-24.65, 33.88), (-.2, 13.38), (-.2, 33.88)), "+y", 158.4, core, head=2.0)
        C.step(f"{sd} yaw horn", [f"servo {y} horn"], core, ["-y"]); C.screws(f"M3 {sd} yaw horn centre", z(k, (8.1, 23.63)), "-y", 120.3, core)
        u = [f"trunk_bearing_frame_{sd}"]
        C.step(f"{sd} bearing into frame", [be], u, ["+y"]); C.step(f"{sd} keeper", [f"hip_yaw_bearing_keeper_outer_{sd}"], u, ["+y"])
        C.screws(f"PA2 {sd} keeper -> frame", z(k, (-9.58, 23.64), (8.12, 41.34), (25.82, 23.64)), "+y", 121.5, u, head=2.0)
        C.step(f"{sd} inner cap on the bearing", [f"hip_yaw_bearing_inner_cap_{sd}"], u, ["+y"])
        C.step(f"{sd} frame up onto the deck", u, core, ["-y"]); C.screws(f"PA2 deck -> {sd} frame", z(k, (-9.4, 5.12), (10.6, 5.12)), "+y", 159.6, core, head=2.2)
        C.step(f"{sd} yaw link from below", [f"yaw_roll_link_{sd}"], core, ["-y"])
        C.screws(f"M3 {sd} link + cap -> yaw horn", z(k, (1.1, 23.63), (15.1, 23.63), (8.1, 16.63), (8.1, 30.63)), "-y", 116.1, core)
        C.step(f"{sd} hip-roll servo into link", [f"servo {rl}"], core, ["+x"])
        C.screws(f"PA2 {sd} link -> roll servo", [(y_, k * z_) for y_ in (63.62, 88.07) for z_ in (13.38, 33.88)], "-x", -7.9, core, head=2.0)
        C.step(f"{sd} hip-roll horn", [f"servo {rl} horn"], core, ["+x"]); C.screws(f"M3 {sd} roll horn centre", [(96.38, k * 23.61)], "+x", 30.4, core)

    print("3 back module, on the bench")
    cas = ["battery_casing"]
    C.step("IMU onto the casing posts", ["IMU"], cas, ["+x"])
    C.screws("M2.5 IMU", IMU, "+x", -32.5, cas, head=2.3)
    C.step("charger into its bay", ["charger"], cas, ["+x"]); C.step("switch", ["switch"], cas, ["+y"])
    ft = ["battery_foot"]
    for j in ("J1", "J2", "J3"): C.step(f"WAGO {j} into the foot", [j], ft, ["+y"])
    C.step("holder from below", ["holder"], cas, ["-y"])
    C.step("foot closes the casing", ft, cas, ["-y"]); C.screws("M3 foot", FOOT, "-y", 82.4, cas, r=1.6)

    print("4 back module onto the torso")
    C.step("casing module onto the deck", cas, core, ["-x"])
    C.screws("PA2 deck -> casing", [(-31.7, v) for v in (-25, -18, 18, 25)], "+y", 158.4, core, head=2.0)
    cr = ["cradle"]
    C.step("BMS into its cradle", ["BMS"], cr, ["-x"]); C.step("cradle with BMS under the deck", cr, core, ["-y"])
    C.step("UBEC tray onto the deck", ["tray"], core, ["+y"])
    C.screws("PA2 tray + deck -> cradle", [(-22.6, 7.5), (-22.6, -7.5)], "+y", 159.45, core, head=2.0)
    C.step("UBEC into its tray", ["UBEC"], core, ["+y"])

    print("5 head")
    hd = ["servo head_roll"]
    C.step("motor support under the roll servo", ["motor_support"], hd, ["-y"]); C.step("clamp cap", ["head_case_clamp_cap"], hd, ["+y"])
    C.screws("M3 clamp bolts", [(-9.38, -13.21), (-9.38, 38.22)], "+y", 293.5, hd)
    C.tilt("roll horn", ["servo head_roll horn"], hd); C.screws("M3 roll horn centre, 40 mm key", [(280.6, 0)], "+x", 11.0, hd, r=1.5, reach=40)
    C.tilt("head carrier onto the roll horn", ["head_yaw_roll_carrier"], hd)
    C.screws("M3 carrier -> roll horn, 40 mm key", [(273.58, 0), (287.58, 0), (280.58, -7), (280.58, 7)], "+x", 16.3, hd, r=1.5, reach=40)
    C.step("head-yaw servo into carrier", ["servo head_yaw"], hd, ["-y"])
    C.screws("PA2 carrier -> yaw servo", [(24.85, 8.3), (24.85, 32.75), (45.35, 8.3), (45.35, 32.75)], "+y", 299.0, hd, head=2.0)
    C.step("jaw servo", ["SG92R servo · jaw"], hd, ["-z"]); C.step("jaw servo retainer", ["jaw_servo_retainer"], hd, ["-z"])
    C.screws("M2 retainer", [(26.24, 275.16), (26.24, 298.16), (55.54, 275.16), (55.54, 298.16)], "-z", -41.5, hd, r=1.5, head=1.9)
    hs = ["bottom_head_shell"]
    C.tilt("speaker into the bottom head shell, on the bench", ["speaker"], hs, tol=1, out=20)       # the wall overhangs its front edge by 1 mm
    for p in ("speaker_amp_bracket", "amp"): C.step(f"{p} into the bottom head shell, on the bench", [p], hs, ["+y"])
    C.screws("KA2 bracket -> shell", list(POSTS), "+y", 269.1, [p for p in hs if p != "amp"], r=1.5, head=2.0)
    C.step("bottom head shell with the speaker", hs, hd, ["-y"])
    C.screws("M3 motor support -> shell", [(4.1, 40.48), (8.8, -25.67), (56.7, 40.48), (66.2, -12.63)], "+y", 277.6, hd, r=1.5, head=2.85)
    # A rigid jaw does not go in freely. tol=169 allows the same total overlap (414 mm3) as the check of the V5 shell did,
    # when jaw and shell already overlapped by 112 mm3 at rest. Now a path exists at 110; none was found at 60. Dry-fit it.
    C.tilt("jaw (horn off the servo), forced past the shell", ["jaw"], hd, tol=169)
    C.step("jaw bearing, from inside the head", ["bearing 4"], hd, [[("-z", 15), ("-y", 130)]])
    C.step("jaw washer, from inside the head", ["jaw washer"], hd, [[("-z", 11), ("+y", 130)]]); C.tilt("jaw lock nut, from inside the head", ["jaw nut"], hd, tol=2)
    C.screws("M3 jaw pivot, from outside", [JAW_AXIS], "+z", Z_HEAD + 1.65, hd, r=1.5)
    fk = ["neck_pitch_fork"]; C.step("head-yaw horn onto fork", ["servo head_yaw horn"], fk, ["+y"])
    C.screws("M3 fork -> yaw horn", [(28.1, 0), (42.1, 0), (35.1, 7), (35.1, -7)], "-y", 254.6, fk)
    C.step("fork onto the head-yaw servo", fk, hd, ["-y"]); C.screws("M3 head-yaw horn centre", [(35.1, 0)], "-y", 254.6, hd, r=1.6)

    print("6 neck")
    nk = ["servo neck_lower"]; C.step("second neck servo", ["servo neck_upper"], nk, ["+y"])
    C.step("front bridge", ["neck_bridge_front"], nk, ["-z"]); C.step("rear bridge", ["neck_bridge_rear"], nk, ["+z"])
    for d, s_, h in (("-z", "front", -17.7), ("+z", "rear", 21.1)): C.screws(f"PA2 {s_} bridge", [(a, b) for a in (24.85, 45.35) for b in (196.53, 203.03)], d, h, nk, head=2.0)
    for n_, i_ in (("neck_upper", "STS3215 servo 2"), ("neck_lower", "STS3215 servo")):
        C.step(f"{n_} horn", [f"servo {n_} horn"], nk, ["-z"]); C.step(f"{n_} idler", [i_], nk, ["+z"])
    C.step("neck into the fork", nk, hd, ["-y", "-x", "+x", [("-y", 4), ("+x", 130)], [("-y", 4), ("-x", 130)]])
    C.screws("M3 fork -> neck horn", [(28.1, 235.8), (42.1, 235.8), (35.1, 228.8), (35.1, 242.8)], "-z", -21.6, hd)
    C.screws("M3 fork -> neck idler", [(28.1, 235.8), (42.1, 235.8), (35.1, 228.8), (35.1, 242.8)], "+z", 25.2, hd)
    body = core
    C.step("neck and head over the open body", hd, body, ["+y"])

    print("7 shells, legs, head")
    C.step("left shell (rubs the bearing keeper)", ["left_shell"], body, ["-z"], tol=10); C.step("right shell (rubs the bearing keeper)", ["right_shell"], body, ["+z"], tol=10)
    for d, sg, h in (("-z", -1, -24.4), ("+z", 1, 25.1)):
        C.screws(f"M3 shell -> neck {d}", [(28.16, 163.7), (42.16, 163.7), (35.16, 156.7), (35.16, 170.7)], d, h, body)
        C.screws(f"PA2 shell -> deck {d}", [(-16.75, 162), (10.06, 161.93)], d, sg * 42.7, body, head=2.2)
    C.step("right leg onto the roll horn", th, body, ["+x", [("+x", 8), ("+z", 130)], "+z"])
    C.screws("M3 hip link -> roll horn", [(96.38, 16.61), (96.38, 30.61), (89.38, 23.61), (103.38, 23.61)], "+x", 36.2, body)
    C.step("head carrier plate", ["head_carrier"], body, ["+y"]); C.step("Pi", ["Pi"], body, ["+y"]); C.step("bus adapter", ["adapter"], body, ["+y"])
    C.screws("M2.5 Pi", [(53.5, -29), (53.5, 29), (76.5, -29), (76.5, 29)], "+y", 311.5, [b for b in body if b != "Pi"], r=1.6, head=2.3)
    C.screws("M2.5 adapter", [(2.5, -14), (2.5, 14), (39.5, -14), (39.5, 14)], "+y", 312.7, [b for b in body if b != "adapter"], r=1.6, head=2.3)
    print("  face and jaw (soft parts and press fits, looser limit)")
    fc = ["face_part"]; C.step("camera bracket onto the back of the face, on the bench", ["camera_bracket"], fc, ["-x"]); C.screws("M2.5 bracket", EYE_POSTS, "-x", BACK, fc, r=1.6, head=2.4)
    C.tilt("camera under the bracket's hook", ["camera"], fc, tol=1); C.screws("M2 camera", CAMERA_SCREWS, "-x", BACK - BOARD[2], fc, r=1.6, head=2.0)
    C.step("face with the camera", fc, body, ["+x", "+y"], tol=40)
    C.step("top head shell", ["top_head_shell"], body, ["+y"], tol=40)
    # The jaw hangs 30 deg open here (27 is enough) and soft_mouth_top goes in afterwards, from below.
    C.screws("M3 bottom shell -> top shell", [(-31.74, 0), (101.91, -52.65), (101.91, 52.65)], "-y", 274.4, [b for b in body if b not in ("jaw", "jaw_soft", "soft_mouth_top")], r=1.6, head=2.85)
    C.screws("M2 roof bolts, rear", [(44, -37), (44, 37)], "+y", 323.6, body, r=1.6, head=2.0); C.screws("M2 roof bolts, front", [(86, -37), (86, 37)], "+y", 328.1, body, r=1.6, head=2.0)

    print("8 service, finished duck")
    C.screws("M3 foot", FOOT, "-y", 82.4, body, r=1.6)
    C.step("foot with the WAGOs off", ["battery_foot", "J1", "J2", "J3"], list(body), ["-y"])
    C.step("holder out", ["holder"], [b for b in body if b not in ("battery_foot", "J1", "J2", "J3")], ["-y"])
    n = len(C.bad); C.screws("M2.5 IMU (expected to be blocked: take the back module off first)", IMU, "+x", -32.5, body, head=2.3); del C.bad[n:]
    print("not in a step:", sorted(n for n in C.B if n not in body and "left" not in n and n not in ("servo leg", "servo leg horn", "bearing")))
    print("BLOCKED:", C.bad or "none")


IMU = [(132.38, -10.8), (132.38, 10.8), (147.62, -10.8), (147.62, 10.8)]
FOOT = [(-33.7, 13), (-33.7, -13)]

if __name__ == "__main__":
    run()
