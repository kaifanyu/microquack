"""The jaw's right pivot: a shaft that fits the 10 x 15 x 3 bearing in motor_support, and the screw that keeps the bearing in.

Used by build_e5.py, after apply_screw_holes(P). Running it twice changes nothing more.
Assembly frame, millimetres: X forward, Y up, Z to the duck's right. The head's inside is toward lower z.
V5 drew the shaft 13.5 mm thick, for a bore of 10. The original Microduck has a 10 mm shaft here.
From inside to outside: M3 lock nut, washer 3.2 x 12 x 1, shaft with the bearing on it, shoulder, jaw, M3 x 12 button head.
"""
import numpy as np, trimesh

AXIS = (35.19, 284.67)      # x, y of the hinge
SEAT = (35.24, 284.90)      # centre of the bearing seat in motor_support, 0.24 mm off the hinge
SHAFT = 9.5                 # and not 9.8: this leaves room for that offset
SHOULDER = 12.0             # touches the inner ring only; the outer ring starts at about 13.5
Z_END, Z_SHOULDER, Z_DISC = 50.3, 53.5, 54.0      # end of the shaft, bearing stop, hinge disc
BEARING = Z_SHOULDER - 3.0  # inner face of the bearing
BORE, HEAD, Z_HEAD = 3.3, 6.4, 57.0               # M3 clearance hole, recess for the button head, its seat
SCREW, WASHER, NUT = 12.0, (12.0, 1.0), (5.5, 4.0)


def rod(z0, z1, d, at=AXIS, sections=128):
    return trimesh.creation.cylinder(radius=d / 2, height=z1 - z0, sections=sections).apply_translation((*at, (z0 + z1) / 2))


def ring(z0, z1, d):
    """Everything round the shaft that has to go; 19 mm stays inside the hinge disc's edge."""
    return rod(z0, z1, 19).difference(rod(z0 - 1, z1 + 1, d))


def jaw(m):
    m = m.difference(rod(49, Z_END, 19))
    m = m.difference(ring(Z_END - .1, Z_SHOULDER, SHAFT)).difference(ring(Z_SHOULDER - .01, Z_DISC, SHOULDER))
    return m.difference(rod(49, 61, BORE)).difference(rod(Z_HEAD, 61, HEAD))


def fasteners():
    z = Z_END - WASHER[1]
    screw = trimesh.util.concatenate([rod(Z_HEAD - SCREW, Z_HEAD, 3, sections=32), rod(Z_HEAD, Z_HEAD + 1.65, 5.7, sections=48)])
    washer = rod(z, Z_END, WASHER[0]).difference(rod(z - 1, Z_END + 1, 3.2))
    nut = rod(z - NUT[1], z, NUT[0] / np.cos(np.pi / 6), sections=6).difference(rod(z - 9, z + 1, 3))
    return {"JAW_screw": screw, "JAW_washer": washer, "JAW_nut": nut}


def apply_jaw_pivot(P):
    m, color = P["part__jaw"]; m = jaw(m)
    assert m.is_volume and m.body_count == 1
    P["part__jaw"] = (m, color)
    b, color = P["bearing 4"]; b = b.copy(); c = b.bounds.mean(0)
    P["bearing 4"] = (b.apply_translation(np.array([*SEAT, BEARING + 1.5]) - c), color)
    for n, f in fasteners().items(): P[n] = (f, "#b8c6c9")
