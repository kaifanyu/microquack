"""Machine E5 socket access in assembly mm."""

import json
from pathlib import Path
import numpy as np
import trimesh


def socket_frame(m):
    a = m["sockets"]["A"]
    center = (np.array(a["center_mm"]) + m["sockets"]["B"]["center_mm"]) / 2
    return (
        center,
        *(np.array(a[k], float) for k in ("normal", "width_axis", "height_axis")),
    )


ports = {
    m["motor_id"]: socket_frame(m)
    for m in json.loads(
        (Path(__file__).resolve().parents[2] / "data/motor_routes.json").read_text(
            encoding="utf8"
        )
    )["motors"]
}


def unit(v):
    return v / np.linalg.norm(v)


def box(i, L, W, d0, d1, shift=0, r=0):
    p, v, u, b = ports[i]
    p = p + u * shift
    vs = []
    for a in np.linspace(0, 2 * np.pi, 65):
        vs.append(
            p
            + u * ((L / 2 - r) * np.sign(np.cos(a)) + r * np.cos(a))
            + b * ((W / 2 - r) * np.sign(np.sin(a)) + r * np.sin(a))
        )
    return trimesh.convex.convex_hull(np.vstack([vs + d * v for d in [d0, d1]]))


def part(i):
    return (
        "part__trunk_base"
        if i % 10 == 0
        else "part__upper_leg_" + ("left" if i > 20 else "right")
    )


ids = [10, 20, 12, 13, 22, 23]


def tool(i):
    return (
        box(i, 9.4, 6.3, 2, 19, 5.9 * (1 if i == 10 else -1), r=1.3)
        if i % 10 == 0
        else box(i, 20.8, 6.4, 0.6, 14, r=1.2).apply_translation(-0.65 * ports[i][3])
    )


def mod(P):
    for n in set(map(part, ids)):
        P[n] = P[n].difference([tool(i) for i in ids if part(i) == n])


def apply_access(parts):
    P = {n: parts[n][0] for n in set(map(part, ids))}
    mod(P)
    for name, m in P.items():
        if not m.is_volume or m.body_count != 1:
            raise ValueError(name)
        parts[name] = (m, parts[name][1])
