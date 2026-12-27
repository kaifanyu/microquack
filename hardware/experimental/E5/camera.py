"""Camera Module 2 bracket on the four screw posts behind the face, and the eye ring opened for its picture. Used by build_e5.py.

Assembly frame, millimetres: X forward, Y up, Z to the duck's right.
Board, holes and lens position follow the official drawing RPI-CAM-V2_1 of 12/11/2015. Its 20.8 is the width of the
ribbon connector's latch, not a hole spacing. The drawing gives no board thickness or lens height: both are estimates.
"""
import cadquery as cq, numpy as np, trimesh

EYE = (301.45, 0.05)                              # Y, Z of the eye opening's centre
POSTS = [(y, z) for y in (287.2, 315.6) for z in (-9.0, 9.15)]   # screw posts on the face, 2.2 mm holes
SEAT, T = 98.42, 2.4                              # rear end of those posts; plate thickness
BACK = SEAT - T                                   # the camera board lies on this face
# Camera Module 2, upside down so that its ribbon leaves upward. Offsets from the lens, Y and Z.
BOARD = (25.0, 23.862, 1.0)                       # Z, Y, thickness (estimate)
LONG = 23.862 - 9.462                             # lens to the edge away from the ribbon
HOLES = ((0.1, 21.0), (-12.4, 21.0))              # row's Y offset from the lens, spacing in Z; the board's holes are 2.2 mm
SCREWS = [(EYE[0] + HOLES[0][0], EYE[1] + k * HOLES[0][1] / 2) for k in (-1, 1)]    # M2, the row nearer the ribbon
FOV = (62.2, 48.8)                                # degrees, official
PUPIL = BACK + 4.5                                # lens's viewpoint, an estimate


def box(x0, x1, y0, y1, z0, z1):
    return cq.Workplane("XY").box(x1 - x0, y1 - y0, z1 - z0, centered=False).translate((x0, y0, z0))


def rod(x0, x1, y, z, d, d2=None):
    """Cylinder or cone along X."""
    w = cq.Workplane("YZ", origin=(x0, y, z)).circle(d / 2)
    return w.extrude(x1 - x0) if d2 is None else w.workplane(offset=x1 - x0).circle(d2 / 2).loft()


def bracket():
    y, z = EYE
    low = y - LONG                                # board's lower edge
    s = box(BACK, SEAT, low - 2.9, 318.9, z - 14.2, z + 14.2).edges("|X").fillet(3)
    s = s.cut(box(BACK - 1, SEAT + 1, y - 7, y + 5, z - 5, z + 5))                    # lens
    s = s.cut(box(BACK - 1, SEAT + 1, y - 12.2, y - 6, z - 7.5, z + 7.5))             # sensor's small connector
    for py, pz in POSTS:                                                              # M2.5 countersunk, heads flush
        s = s.cut(rod(BACK - 1, SEAT + 1, py, pz, 2.8)).cut(rod(BACK - .01, BACK + 1.3, py, pz, 5.0, 2.8))
    for py, pz in SCREWS:                                                             # M2 screw from behind, nut in the front
        s = s.cut(rod(BACK - 1, SEAT + 1, py, pz, 2.3))
        s = s.cut(cq.Workplane("YZ", origin=(BACK + .9, py, pz)).polygon(6, 4.2 / np.cos(np.pi / 6)).extrude(T))
    hook = box(BACK - BOARD[2] - 1.5, BACK + .1, low - 2.9, low - .2, z - 5, z + 5)
    return s.union(hook).union(box(BACK - BOARD[2] - 1.5, BACK - BOARD[2] - .25, low - .3, low + .9, z - 5, z + 5))


def module():
    """Simplified camera: (board with its connector and lens housing, lens barrel)."""
    y, z = EYE
    low, top = y - LONG, y - LONG + BOARD[1]
    s = box(BACK - BOARD[2], BACK, low, top, z - 12.5, z + 12.5)
    s = s.union(box(BACK - .1, BACK + 3, y - 4.25, y + 4.25, z - 4.25, z + 4.25))
    return s.union(box(BACK - BOARD[2] - 2.8, BACK - .5, top - 5.6, top, z - 10.4, z + 10.4)), rod(BACK + 3, BACK + 5.5, y, z, 7)


def mesh(s, tol=.03):
    v, f = s.val().tessellate(tol, .2)
    m = trimesh.Trimesh([p.toTuple() for p in v], f)
    m.merge_vertices()
    return m


def wide_ring(ring, margin=.8, early=.5):
    """Open the ring as a cone that just clears the picture's corners."""
    k = np.hypot(*np.tan(np.radians(np.array(FOV) / 2)))
    r = lambda x: 2 * (k * (x - PUPIL + early) + margin)
    x0, x1 = PUPIL + 4, 123.0
    return ring.difference(mesh(rod(x0, x1, *EYE, r(x0), r(x1))))


def apply_camera(P):
    """In place of the V5 lens holder, which fits no Raspberry Pi camera and had nothing to hold it."""
    del P["part__m12_lens_holder"], P["camera lens"]
    ring, color = P["part__noenoeil"]
    P["part__noenoeil"] = (wide_ring(ring), color)
    P["part__camera_bracket"] = (mesh(bracket()), "#3f6fc4")
    board, lens = module()
    P["CAM_board"], P["CAM_lens"] = (mesh(board), "#1f7a45"), (mesh(lens), "#15171a")
    for n in ("part__noenoeil", "part__camera_bracket"): assert P[n][0].is_volume and P[n][0].body_count == 1, n
