"""Independent fit checks for E5, on the meshes: part overlaps, wire gaps, holder insertion.
    python check_e5.py
"""
import sys
import numpy as np, trimesh
from build_e5 import *

E4, P, routes, cqs, casing, deck, gauge = build()
bad = 0
wires = {r["id"]: r for r in routes}
solid = {n: m for n, (m, _) in P.items() if n not in wires}


def near(a, b, pad=0.0):
    return np.all(a[0] < b[1] + pad) and np.all(b[0] < a[1] + pad)


def overlap(a, b):
    if not near(a.bounds, b.bounds): return 0.0
    if a.is_volume and b.is_volume:
        return abs(a.intersection(b).volume)
    s = a if a.is_volume else b; o = b if a.is_volume else a      # open servo shells: sample the surface
    pts = np.vstack([o.vertices[(o.vertices > s.bounds[0]).all(1) & (o.vertices < s.bounds[1]).all(1)], np.empty((0, 3))])
    return float(s.contains(pts).sum()) * 1e-3 if len(pts) else 0.0


print("== parts that changed, against everything (mm3)")
changed = [n for n in solid if n.startswith(("part__battery", "part__trunk_base", "TRAY", "UT_", "BAT_", "BMS_", "U_", "J", "SW_bridge", "SPK_", "AMP_", "part__speaker", "part__left_shell", "part__right_shell", "part__ankle", "part__top_head", "part__bottom_head", "part__face", "part__head_carrier", "part__noenoeil", "part__camera", "CAM_", "part__jaw", "bearing 4", "JAW_"))]
grp = lambda n: n.split("_")[0] if not n.startswith("part__") else n
seen = {}
for n in changed:
    for k in solid:
        if grp(k) == grp(n) or (k in changed and k < n): continue
        v = overlap(solid[n], solid[k])
        if v > .02:
            was = overlap(E4[n][0], E4[k][0]) if n in E4 and k in E4 else 0
            seen[(n, k)] = v
            print(f"  {n} x {k}: {v:.2f}   (E4 {was:.2f})")

print("== wires: smallest gap from the wire surface (mm), ends excluded")
S = {}
for i, r in wires.items():
    p = np.array(r["points"])
    q = np.vstack([np.linspace(a, b, max(2, int(np.linalg.norm(b - a) / .5)), endpoint=False) for a, b in zip(p, p[1:])] + [p[-1:]])
    S[i] = q
for i, q in S.items():
    r = wires[i]["r"]; best = []
    if i in ("W18", "W19"): continue                              # jaw servo wires, unchanged from E4
    mid = q[6:-6]
    for n, m in solid.items():
        pad = r + 1.2
        sel = mid[((mid > m.bounds[0] - pad) & (mid < m.bounds[1] + pad)).all(1)]
        if not len(sel): continue
        _, d, _ = trimesh.proximity.closest_point(m, sel)
        if m.is_volume: d = np.where(m.contains(sel), -d, d)
        k = d.argmin(); best.append((round(d[k] - r, 2), n, sel[k].round(1).tolist()))
    for j, w in S.items():
        if j == i: continue
        d = np.linalg.norm(mid[:, None] - w[None], axis=2); k = np.unravel_index(d.argmin(), d.shape)
        best.append((round(d[k] - r - wires[j]["r"], 2), j, mid[k[0]].round(1).tolist()))
    best.sort(key=lambda t: t[0])
    print(" ", i, [b for b in best[:4] if b[0] < .6] or best[:1])

print("== holder: static gap to casing + foot, then pulled down 90 mm with the foot off")
for L, W, D in (BOX, BOX_MAX):
    h = mesh(box((X_CAV + .05, X_CAV + .05 + D), (Y_SEAT + .02, Y_SEAT + .02 + L), (-W / 2, W / 2)).edges("|Y and <X").fillet(1.0))
    v = [overlap(h, casing), overlap(h, P["part__battery_foot"][0])]
    sw = 0
    for dy in range(0, 95, 3):
        g = h.copy().apply_translation((0, -dy, 0)); sw = max(sw, overlap(g, casing), overlap(g, P["part__battery_foot"][0]) if dy < 0 else 0)
    print(f"  {L} x {W} x {D}: overlap casing {v[0]:.3f} foot {v[1]:.3f} mm3, while sliding {sw:.3f}; side {Z_IN - W / 2:.2f}, depth {X_IN - X_CAV - D:.2f}, top {Y_TOP - Y_SEAT - L:.2f} mm")
for n in ("part__left_shell", "part__right_shell"):
    q = casing.vertices; q = q[(abs(q[:, 2]) > 21.5) & (q[:, 1] < 158)]
    _, d, _ = trimesh.proximity.closest_point(solid[n], q[::3]); print("  casing to", n, d.min().round(2), "mm")
print("  foot bottom y", P["part__battery_foot"][0].bounds[0][1].round(2), "(E4 59.6)")
