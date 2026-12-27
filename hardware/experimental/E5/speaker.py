"""Speaker and amplifier in the head's rear left corner, firing down through the bottom head shell. Used by build_e5.py.

Assembly frame, millimetres: X forward, Y up, Z to the duck's right.
Change SPK and AMP after measuring the real parts.
"""
import cadquery as cq, numpy as np, trimesh

SPK = (30.0, 20.0, 5.0)              # Adafruit 3923: X, Z, depth
CORNER = 6.0                         # corner radius of the oval speaker, an estimate
AMP = (19.4, 17.8, 1.6)              # Adafruit 3006 board: X, Z, thickness
CX, CZ = -9.5, -29.5                 # speaker centre
AX, AZ = -11.5, -30.5                # amplifier centre
SEAT, FOAM = 261.6, 0.5              # Y of the ring under the speaker; foam between them
TOP = SEAT + FOAM + SPK[2]           # speaker's back, underside of the bracket
PLATE = 2.0
POSTS = ((-28.4, -24.0), (4.6, -42.4))
HOLE, PITCH, OVAL = 2.4, 3.7, (12.0, 7.2)
FLOOR = 259.6                        # inside the 2.3 mm floor, where ring and posts end


def slab(w, d, y0, y1, x, z, r=0.0):
    """Plate in X-Z between two heights."""
    s = cq.Workplane("XZ").rect(w, d).extrude(-(y1 - y0))
    if r: s = s.edges("|Y").fillet(r)
    return s.translate((x, y0, z))


def pin(x, z, d, y0, y1):
    return cq.Workplane("XZ").circle(d / 2).extrude(-(y1 - y0)).translate((x, y0, z))


def mesh(s, tol=0.03):
    v, f = s.val().tessellate(tol, 0.2)
    m = trimesh.Trimesh([p.toTuple() for p in v], f)
    m.merge_vertices()
    return m


def holes():
    """Hexagonal pattern inside an oval, clear of the speaker's rim."""
    out, dz = [], PITCH * 3 ** .5 / 2
    for j in range(-3, 4):
        for i in range(-4, 5):
            x, z = (i + (j % 2) / 2) * PITCH, j * dz
            if (x / OVAL[0]) ** 2 + (z / OVAL[1]) ** 2 <= 1: out.append((CX + x, CZ + z))
    return out


def shell(old):
    ring = slab(SPK[0] + .4, SPK[1] + .4, FLOOR, SEAT, CX, CZ, CORNER).cut(slab(SPK[0] - 3.2, SPK[1] - 3.2, FLOOR - 1, SEAT + 1, CX, CZ, CORNER - 1.6))
    m = old.union(mesh(ring))
    for x, z in POSTS:
        m = m.union(mesh(pin(x, z, 5.6, FLOOR, TOP)))
    m = m.difference(mesh(slab(SPK[0] + .6, SPK[1] + .6, SEAT, TOP + 1, CX, CZ, CORNER)))         # the wall curves in at one corner
    for x, z in POSTS:
        m = m.difference(mesh(pin(x, z, 1.7, TOP - 5.5, TOP + 1)))
    for x, z in holes():
        m = m.difference(mesh(pin(x, z, HOLE, 255, SEAT + 2)))
    return m


def bracket():
    """Holds the speaker down and carries the amplifier, components up, on two ledges with a cable tie."""
    y1 = TOP + PLATE
    s = slab(25.0, 21.8, TOP, y1, AX, AZ, 2)
    x0, z0 = AX - 12.5, AZ - 10.9                                                                 # this corner would touch the curved wall
    s = s.cut(cq.Workplane("XZ").polyline([(x0 - 1, z0 - 1), (x0 + 5.5, z0 - 1), (x0 - 1, z0 + 5.5)]).close().extrude(-(PLATE + 2)).translate((0, TOP - 1, 0)))
    for x, z in POSTS:                                                                            # arms to the two screws
        dx, dz = x - AX, z - AZ
        n = float(np.hypot(dx, dz))
        arm = cq.Workplane("XY").box(n, PLATE, 7.0).rotate((0, 0, 0), (0, 1, 0), -np.degrees(np.arctan2(dz, dx)))
        s = s.union(arm.translate(((x + AX) / 2, TOP + PLATE / 2, (z + AZ) / 2))).union(pin(x, z, 7.0, TOP, y1))
    for k in (-1, 1):
        z = AZ + k * (AMP[1] / 2 + .25)
        s = s.union(slab(12.0, 1.6, y1 - .1, y1 + 2 + AMP[2] + 1, AX, z + k * .8))                # side walls
        s = s.union(slab(12.0, 1.7, y1 - .1, y1 + 2, AX, z - k * .8))                             # ledges: 2 mm for the solder joints
        s = s.cut(slab(3.0, 6.0, y1, y1 + 1.4, AX, z))                                            # cable tie
    for x, z in POSTS:
        s = s.cut(pin(x, z, 2.3, TOP - 1, y1 + 1))
    return s


def speaker():
    return mesh(slab(SPK[0], SPK[1], SEAT + FOAM, TOP, CX, CZ, CORNER))


def amp(terminal=10.0):
    """Board plus the space for its screw terminal, whose height is an estimate."""
    y = TOP + PLATE + 2
    return mesh(slab(AMP[0], AMP[1], y, y + AMP[2], AX, AZ).union(slab(7, 8, y + AMP[2] - .1, y + AMP[2] + terminal, AX + 6, AZ)))


def apply_speaker(P):
    m, color = P["part__bottom_head_shell"]; m = shell(m)
    assert m.is_volume and m.body_count == 1
    P["part__bottom_head_shell"] = (m, color)
    P["part__speaker_amp_bracket"] = (mesh(bracket()), "#445b73")
    P["SPK_speaker"] = (speaker(), "#b5433b")
    P["AMP_board"] = (amp(), "#7751ad")
