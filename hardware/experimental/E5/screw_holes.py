"""Screw holes in the head: narrower pilots, flat bolt seats, and no holes that nothing uses.

Used by build_e5.py, after apply_speaker(P). Running it twice changes nothing more.
Assembly frame, millimetres: X forward, Y up, Z to the duck's right.
face_part          the four long corner posts are gone and the two holes beside the slot window are filled: no part uses them
bottom_head_shell  4 pilots for M3x10 from motor_support: 2.97 -> 2.5 mm
top_head_shell     3 pilots for M3x12 from below: 2.83 -> 2.5 mm; flat seats for the four M2 roof bolts
head_carrier       Pi stand-offs 2.59 -> 2.1 mm for M2.5x6 self-tapping screws; adapter pilots go right through
"""
import numpy as np, trimesh

PILOT = 2.5                 # M3 cuts its own thread in this. Print a test piece first: printed holes come out smaller.
FACE_POSTS = [(y, z) for y in (285.95, 316.82) for z in (-38.91, 39.18)]
FACE_BACK = 108.14          # x of the face's inner surface round the posts
FACE_HOLES = [(301.38, -43.60), (301.38, -16.87)]
SUPPORT = [(4.04, 40.48), (8.76, -25.67), (56.69, 40.48), (66.14, -12.64)]
ROOF = [(-31.74, -.02), (101.91, -52.65), (101.91, 52.65)]
BOLTS = {(44, 37): 322.25, (44, -37): 322.25, (86, 37): 326.75, (86, -37): 326.75}      # y of the seat: M2x18 rear, M2x22 front
SEAT = 4.6                  # M2 pan and button heads are 3.8-4.0 mm across
PI = [(x, z) for x in (53.5, 76.5) for z in (-29, 29)]
ADAPTER = [(x, z) for x in (2.5, 39.5) for z in (-14, 14)]
TAP25 = 2.1                 # same pilot as the IMU posts and the adapter


def rod(axis, at, lo, hi, d):
    """Cylinder along x or y from lo to hi; at = the other two coordinates in x, y, z order."""
    m = trimesh.creation.cylinder(radius=d / 2, height=hi - lo, sections=96)
    m.apply_transform(trimesh.geometry.align_vectors((0, 0, 1), (1, 0, 0) if axis == "x" else (0, 1, 0)))
    c = np.insert(np.array(at, float), 0 if axis == "x" else 1, (lo + hi) / 2); return m.apply_translation(c)


def narrow(m, at, lo, hi, old, new, end=None):
    """Fill a pilot along y between lo and hi, then drill it again at the new diameter (as far as end)."""
    return m.union(rod("y", at, lo, hi, old + .1)).difference(rod("y", at, lo - .5 if end is None else end, hi + .5, new))


def face(m):
    for at in FACE_POSTS: m = m.difference(rod("x", at, 90, FACE_BACK, 9))
    for at in FACE_HOLES: m = m.union(rod("x", at, 104.09, 109.6, 3.0))
    return m


def bottom(m):
    for at in SUPPORT:      # the last post is open on one side below y 267
        lo = 267.0 if at == SUPPORT[3] else 261.6
        m = narrow(m, at, lo, 274.2, 2.97, PILOT, lo - .1)
    return m


def top(m):
    for at in ROOF: m = narrow(m, at, 280.0, 295.2, 2.83, PILOT, 279.5)
    for (x, z), y in BOLTS.items(): m = m.difference(rod("y", (x, z), y, 340, SEAT))
    return m


def carrier(m):
    for at in PI: m = narrow(m, at, 304.6, 310.0, 2.6, TAP25)
    for at in ADAPTER: m = m.difference(rod("y", at, 304, 306, TAP25))
    return m


EDIT = {"face_part": face, "bottom_head_shell": bottom, "top_head_shell": top, "head_carrier": carrier}


def apply_screw_holes(P):
    for n, edit in EDIT.items():
        m, color = P[f"part__{n}"]; m = edit(m)
        assert m.is_volume and m.body_count == 1, n
        P[f"part__{n}"] = (m, color)
