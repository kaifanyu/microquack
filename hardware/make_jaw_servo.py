"""Rebuild the jaw's SG92R micro servo in the base model of E5, hardware/experimental/E5/source/microquack-v5.glb.

TowerPro publishes no CAD for the SG92R, so the shape is drawn here from its dimension table
(https://www.towerpro.com.tw/product/sg92r-7/) and product photos. Details the table leaves out
(ear thickness, boss and spline sizes, horn) are read off the photos or fitted to the printed parts
that hold the servo: motor_support, jaw_servo_retainer and the four-arm horn pocket in the jaw.

Usage, from the repo root (needs cadquery and numpy), then rebuild the site model and the simulation:
    python hardware/make_jaw_servo.py
    python hardware/experimental/E5/make_site_model.py
    python sim/glb_to_mjcf.py
"""
import cadquery as cq
import numpy as np

from glb import Model

NODE = "SG92R servo · jaw (+horn)"

# TowerPro's table, mm.
TOTAL, LENGTH, HEIGHT, WIDTH, EARS, EAR_Z = 34.5, 22.8, 26.7, 12.6, 32.5, 16.0

# Servo frame: output shaft on +Z, case bottom at z = 0, case running toward +X.
SHAFT_X = 5.8              # shaft to the near end of the case
EAR_T = 1.95               # the clamp leaves 1.99 mm
CASE_TOP = 22.6
HORN_Z, HORN_T = 31.75, 1.6  # in the jaw's pocket, which starts at z = 31.69
X0, X1 = -SHAFT_X, LENGTH - SHAFT_X
MID = (X0 + X1) / 2

BLUE, DARK, WHITE = "#1c3f9e", "#17181b", "#eceeea"
PURPLE, STEEL = "#7a2468", "#a9adb0"
WIRES = ["#e8871e", "#c62f25", "#6b4226"]  # signal, 5 V, ground


def cyl(x, y, z, d, h):
    return cq.Workplane("XY", origin=(x, y, z)).circle(d / 2).extrude(h)


def box(x0, x1, w, z0, z1):
    return cq.Workplane("XY", origin=((x0 + x1) / 2, 0, z0)).rect(x1 - x0, w).extrude(z1 - z0)


def solids():
    """(shape, colour) pairs in the servo frame."""
    lid = box(X0 + .15, X1 - .15, WIDTH - .3, 0, 2.2).faces("<Z").chamfer(.5)
    case = box(X0, X1, WIDTH, 2.35, CASE_TOP).edges("|Z").fillet(.5).faces(">Z").edges().chamfer(.3)
    seam = box(X0 + .25, X1 - .25, WIDTH - .5, 2.0, 2.5)
    boss = cyl(0, 0, CASE_TOP, 11.8, HEIGHT - CASE_TOP).faces(">Z").edges().fillet(.6)
    idler = cyl(7.2, 0, CASE_TOP, 5.4, HEIGHT - CASE_TOP - .5).faces(">Z").edges().fillet(.5)
    ears = box(MID - EARS / 2, MID + EARS / 2, WIDTH - .4, EAR_Z, EAR_Z + EAR_T).edges("|Z").fillet(.6)
    for side in (-1, 1):
        x = MID + side * 13.85
        ears = ears.cut(cyl(x, 0, EAR_Z - 1, 2.0, 5)).cut(
            cq.Workplane("XY", origin=(x + side * 1.5, 0, EAR_Z - 1)).rect(3, 1.1).extrude(5))
    yield case.union(ears).union(boss).union(idler), BLUE
    yield lid, BLUE
    yield seam, DARK

    spline = cyl(0, 0, HEIGHT, 4.2, 3.2)
    for i in range(21):
        a = 2 * np.pi * i / 21
        spline = spline.union(cyl(2.1 * np.cos(a), 2.1 * np.sin(a), HEIGHT, .5, 3.2))
    yield spline, DARK

    horn = cyl(0, 0, 29.0, 7.0, HORN_Z + HORN_T - 29.0)
    for length, angle, holes in ((27.8, 0, 5), (18.0, 90, 3)):
        arm = cq.Workplane("XY", origin=(0, 0, HORN_Z)).slot2D(length, 3.2).extrude(HORN_T)
        for k in range(holes):
            for side in (-1, 1):
                arm = arm.cut(cyl(side * (length / 2 - 1.6 - 2 * k), 0, HORN_Z - 1, 1.0, 5))
        horn = horn.union(arm.rotate((0, 0, 0), (0, 0, 1), angle))
    yield horn, WHITE
    head = HORN_Z + HORN_T
    yield cyl(0, 0, head, 4.2, TOTAL - head).faces(">Z").edges().fillet(.35).cut(
        box(-1.3, 1.3, .5, TOTAL - .5, TOTAL + 1)).cut(box(-.25, .25, 2.6, TOTAL - .5, TOTAL + 1)), STEEL

    # Label on the side that faces up in the head.
    def plate(cx, cz, w, h, depth):
        return cq.Workplane("XZ", origin=(cx, -WIDTH / 2, cz)).rect(w, h).extrude(depth)
    yield plate(MID, 8.7, 20.6, 11.4, .05), PURPLE
    yield plate(MID, 8.7, 18.6, 4.6, .08), DARK
    for text, z, size in (("SG92R", 8.7, 4.4), ("Micro servo", 4.6, 2.2)):
        yield cq.Workplane("XZ", origin=(MID, -WIDTH / 2, z)).text(text, size, .12), WHITE

    # The first millimetres of the lead; the Wiring view draws the rest.
    for wire, y in zip(WIRES, (1.25, 0, -1.25)):
        yield cq.Workplane("YZ", origin=(X0 - 7.5, y, 1.7)).circle(.6).extrude(7.6), wire


def linear(hex_colour):
    c = np.array([int(hex_colour[i:i + 2], 16) for i in (1, 3, 5)]) / 255
    return np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)


def mesh():
    """Vertices (servo frame), normals, colours and triangles; smooth within each CAD face."""
    P, N, C, I, base = [], [], [], [], 0
    for shape, colour in solids():
        for face in shape.faces().vals():
            v, t = face.tessellate(.04, .25)
            v, t = np.array([p.toTuple() for p in v]), np.array(t)
            flat = np.cross(v[t[:, 1]] - v[t[:, 0]], v[t[:, 2]] - v[t[:, 0]])
            n = np.zeros_like(v)
            for k in range(3):
                np.add.at(n, t[:, k], flat)
            n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
            P.append(v); N.append(n); C.append(np.tile(linear(colour), (len(v), 1))); I.append(t + base)
            base += len(v)
    return [np.concatenate(a) for a in (P, N, C, I)]


# Assembly frame (mm; x forward, y up, z right): the shaft points to the duck's left.
# Shaft position from the GLB's SG92R_jaw_axis; the ears rest on motor_support at z = -38.32.
AXIS_X, AXIS_Y, BOTTOM_Z = 35.235, 284.63, -38.32 + EAR_Z
FLIP = np.array([1, -1, -1])


def main():
    P, N, C, I = mesh()
    P = P * FLIP + [AXIS_X, AXIS_Y, BOTTOM_Z]
    model = Model()
    paint = model.material("SG92R servo", baseColorFactor=[1, 1, 1, 1], metallicFactor=0, roughnessFactor=.35)
    model.node(NODE)["mesh"] = model.mesh("SG92R_jaw_servo", P, N * FLIP, I, paint, C)
    model.save()
    print(f"Jaw servo: {len(I)} triangles, bounds {P.min(0).round(2).tolist()} to {P.max(0).round(2).tolist()} mm")


if __name__ == "__main__":
    main()
