#!/usr/bin/env python3
"""Find the BNO055 axis_remap for Microquack. Run it on the robot's Pi.

V5 stands the BNO055 upright on the battery casing's front face, so neither remap in Open Duck's
raw_imu.py fits. Open Duck's policy reads the chip's gyro and accelerometer straight after the
chip's axis remap, in the frame of the simulation's `imu` site: x forward, y left, z up.
This script finds the remap that gives that frame from three still poses:

  1. standing upright            -> z (up) points up
  2. lying on its back, face up  -> x (forward) points up
  3. lying on its right side     -> y (left) points up

You can hold the poses by hand: within about 25 degrees is enough. Keep the robot still while the
script reads (about 1 s), and leave it on its right side until the script finishes. After the
poses it tests once, with the robot still, which way the chip reads its remap registers. Bosch's
examples only swap X and Y, and they can't tell the possible readings apart. It then writes the
remap, checks the reading and prints the tuple for raw_imu.py.

usage (on the Pi, in the runtime's Python environment, walking runtime stopped):
    python find_imu_remap.py                            # three poses, then prints the remap
    python find_imu_remap.py --show Z X Y POS NEG POS   # apply a remap and stream readings to check it
    python find_imu_remap.py --selftest                 # checks the maths with a simulated chip, no hardware

The chip forgets its remap at power-off, and raw_imu.py sets it again at every start, so running
this changes nothing permanent. Not tested on hardware.
"""
import argparse
import itertools
import random
import sys
import time

G = 9.81
IDENTITY = (0, 1, 2, 0, 0, 0)
# (robot axis that points up, instruction); the last pose is held for the register test and the check
POSES = [
    ('z', 'Stand the robot upright, as it stands to walk.'),
    ('x', 'Lay the robot on its back, face up.'),
    ('y', 'Lay the robot on its right side (its left side up). Leave it there until the script finishes.'),
]
# Possible readings of the remap registers. Field 'pick': each output axis names the physical axis it takes.
# Field 'send': each physical axis names the output axis it goes to. Sign 'out' belongs to the output axis,
# sign 'in' to the physical axis. The datasheet's own example (swap X and Y) reads the same under all four.
RULES = [(field, sign) for field in ('pick', 'send') for sign in ('out', 'in')]
TUPLES = [perm + signs for perm in itertools.permutations(range(3)) for signs in itertools.product((0, 1), repeat=3)]


def chip_matrix(t, rule):
    """M with output = M @ physical, for remap tuple t = (x, y, z, x_sign, y_sign, z_sign) under one rule."""
    field, sign = rule
    m = [[0] * 3 for _ in range(3)]
    for a in range(3):
        j, k = (a, t[a]) if field == 'pick' else (t[a], a)   # output axis j takes physical axis k
        m[j][k] = -1 if t[3 + (j if sign == 'out' else k)] else 1
    return m


def matvec(m, v):
    return [sum(m[i][k] * v[k] for k in range(3)) for i in range(3)]


def dist(a, b):
    return sum((x - y) ** 2 for x, y in zip(a, b)) ** 0.5


def fmt(v):
    return '(' + ', '.join('%+6.2f' % c for c in v) + ')'


def up_axis(v):
    """(axis index, sign, cosine to that axis) of the axis nearest the reading v; v must be about 1 g."""
    n = sum(c * c for c in v) ** 0.5
    if not 0.7 * G < n < 1.3 * G:
        raise ValueError('reading %s is not about 1 g (%.2f m/s^2); was the robot still?' % (fmt(v), n))
    k = max(range(3), key=lambda i: abs(v[i]))
    return k, (1 if v[k] > 0 else -1), abs(v[k]) / n


def mount_from_poses(readings):
    """readings: {'x'|'y'|'z': physical reading with that robot axis up}. Returns A, robot = A @ physical."""
    rows = {}
    for axis, v in readings.items():
        k, s, c = up_axis(v)
        if c < 0.9:   # 25.8 degrees
            raise ValueError('pose with %s up: no sensor axis within 25 degrees of vertical %s; hold it squarer' % (axis, fmt(v)))
        rows[axis] = [0, 0, 0]
        rows[axis][k] = s
    A = [rows['x'], rows['y'], rows['z']]
    if len({r.index(next(c for c in r if c)) for r in A}) < 3:
        raise ValueError('two poses put the same sensor axis up; repeat them')
    x, y, z = A
    if [x[1] * y[2] - x[2] * y[1], x[2] * y[0] - x[0] * y[2], x[0] * y[1] - x[1] * y[0]] != z:
        raise ValueError('the poses give a left-handed frame: the robot lay on its front or its left side; repeat them')
    return A


def pick_probe(p):
    """The remap whose output differs most between the four rules, for the still physical reading p."""
    def spread(t):
        outs = [matvec(chip_matrix(t, r), p) for r in RULES]
        return min(dist(a, b) for a, b in itertools.combinations(outs, 2))
    return max(TUPLES, key=spread)


def identify_rule(t, p, out):
    """The rule that explains output `out` of remap t for the physical reading p."""
    errs = sorted((dist(matvec(chip_matrix(t, r), p), out), i) for i, r in enumerate(RULES))
    (e0, i0), (e1, _) = errs[0], errs[1]
    if e0 > 0.35 * G or e1 < 0.7 * G:
        raise RuntimeError('the register test is unclear (read %s); keep the robot still and run it again' % fmt(out))
    return RULES[i0]


def tuple_for(A, rule):
    return next(t for t in TUPLES if chip_matrix(t, rule) == A)


def find_remap(chip, ask):
    """Run the poses on `chip` (set(t), still_reading()); `ask(axis, text)` puts the robot in a pose."""
    chip.set(IDENTITY)
    readings = {}
    for axis, text in POSES:
        ask(axis, text)
        readings[axis] = chip.still_reading()
    A = mount_from_poses(readings)
    last = POSES[-1][0]
    p = readings[last]
    probe = pick_probe(p)
    chip.set(probe)
    rule = identify_rule(probe, p, chip.still_reading())
    t = tuple_for(A, rule)
    chip.set(t)
    k, s, c = up_axis(chip.still_reading())
    if (k, s) != ('xyz'.index(last), 1) or c < 0.9:
        raise RuntimeError('check failed: with the new remap, robot %s is not up; repeat the poses' % last)
    return t, A, rule


def remap_text(t):
    names = ['AXIS_REMAP_' + 'XYZ'[i] for i in t[:3]] + ['AXIS_REMAP_' + ('NEGATIVE' if b else 'POSITIVE') for b in t[3:]]
    return '            self.imu.axis_remap = (\n' + ''.join('                adafruit_bno055.%s,\n' % n for n in names) + '            )'


def parse_tuple(words):
    axes = {'X': 0, 'Y': 1, 'Z': 2}
    signs = {'POS': 0, 'POSITIVE': 0, 'NEG': 1, 'NEGATIVE': 1}
    w = [x.upper() for x in words]
    t = tuple(axes[x] for x in w[:3]) + tuple(signs[x] for x in w[3:])
    if len(t) != 6 or sorted(t[:3]) != [0, 1, 2]:
        raise ValueError('give three different axes and three signs, e.g. Z X Y POS NEG POS')
    return t


# ------------------------------------------------------------------------------------------- hardware
class Chip:
    def __init__(self, address):
        import adafruit_bno055, board, busio   # as Open Duck's raw_imu.py
        self.imu = adafruit_bno055.BNO055_I2C(busio.I2C(board.SCL, board.SDA), address=address)
        self.imu.mode = adafruit_bno055.NDOF_MODE

    def set(self, t):
        self.imu.axis_remap = tuple(t)   # the library switches to config mode and back
        time.sleep(0.4)

    def still_reading(self, n=40, dt=0.02, tries=5):
        for _ in range(tries):
            vals = []
            while len(vals) < n:
                v = self.imu.acceleration
                if v is not None and None not in v:
                    vals.append(v)
                time.sleep(dt)
            cols = list(zip(*vals))
            mean = [sum(c) / n for c in cols]
            spread = max((sum((x - m) ** 2 for x in c) / n) ** 0.5 for c, m in zip(cols, mean))
            if spread < 0.3:
                return mean
            print('  moving (spread %.2f m/s^2); hold it still' % spread)
        raise RuntimeError('the robot did not stay still')


def run(address):
    chip = Chip(address)

    def ask(axis, text):
        input('%s Then press Enter. ' % text)

    t, A, rule = find_remap(chip, ask)
    print('\nMount found (robot axis = sign x chip axis): ' + ', '.join(
        '%s = %s%s' % (a, '+' if max(r) == 1 else '-', 'XYZ'[[abs(c) for c in r].index(1)]) for a, r in zip('xyz', A)))
    print('Register reading: field %s, sign %s. The robot on its right side reads y up with this remap.\n' % rule)
    print('In raw_imu.py, put this in the branch your duck_config uses (imu_upside_down false: the else branch):\n')
    print(remap_text(t))
    print('\nShort form: %s' % ' '.join(['XYZ'[i] for i in t[:3]] + [('NEG' if b else 'POS') for b in t[3:]]))
    print('Check it: python find_imu_remap.py --show ' + ' '.join(['XYZ'[i] for i in t[:3]] + [('NEG' if b else 'POS') for b in t[3:]]))


def show(address, t):
    chip = Chip(address)
    chip.set(t)
    print('x forward, y left, z up. Upright: z about +9.8. On its back: x about +9.8. On its right side: y about +9.8.')
    print('Tip it nose-down: x goes negative. Ctrl+C to stop.')
    while True:
        a, g = chip.imu.acceleration, chip.imu.gyro
        if a is not None and None not in a and g is not None and None not in g:
            print('acc %s m/s^2   gyro %s' % (fmt(a), fmt(g)), end='\r', flush=True)
        time.sleep(0.2)


# ------------------------------------------------------------------------------------------- self-test
class SimChip:
    """A chip on a given mount (robot = A_true @ physical) that reads its registers by `rule`."""
    def __init__(self, A_true, rule, rng, tilt_deg=20.0, noise=0.03 * G):
        self.A, self.rule, self.rng, self.tilt, self.noise = A_true, rule, rng, tilt_deg, noise
        self.t, self.up = IDENTITY, [0, 0, G]

    def pose(self, axis, _text):
        e = [0.0, 0.0, 0.0]
        e['xyz'.index(axis)] = 1.0
        while True:   # tilt the up direction by up to tilt_deg in a random direction
            d = [self.rng.uniform(-1, 1) for _ in range(3)]
            d = [c - sum(dc * ec for dc, ec in zip(d, e)) * ec for c, ec in zip(d, e)]
            n = sum(c * c for c in d) ** 0.5
            if n > 1e-3:
                break
        import math
        a = math.radians(self.rng.uniform(0, self.tilt))
        self.up = [G * (math.cos(a) * ec + math.sin(a) * c / n) for ec, c in zip(e, d)]

    def set(self, t):
        self.t = t

    def still_reading(self):
        At = [[self.A[j][i] for j in range(3)] for i in range(3)]
        phys = matvec(At, self.up)
        return [c + self.rng.gauss(0, self.noise) for c in matvec(chip_matrix(self.t, self.rule), phys)]


def selftest():
    rng = random.Random(7)
    det = lambda m: (m[0][0] * (m[1][1] * m[2][2] - m[1][2] * m[2][1]) - m[0][1] * (m[1][0] * m[2][2] - m[1][2] * m[2][0])
                     + m[0][2] * (m[1][0] * m[2][1] - m[1][1] * m[2][0]))
    mounts = []
    for t in TUPLES:
        m = chip_matrix(t, ('pick', 'out'))
        if det(m) == 1 and m not in mounts:
            mounts.append(m)
    assert len(mounts) == 24, len(mounts)
    # the datasheet's P0 (X/Y swap, X negative) reads differently under the field rules, so the test matters
    assert chip_matrix((1, 0, 2, 1, 0, 0), ('pick', 'out')) != chip_matrix((1, 0, 2, 1, 0, 0), ('send', 'in'))
    runs = 0
    for rule in RULES:
        for A_true in mounts:
            for _ in range(5):
                sim = SimChip(A_true, rule, rng)
                t, A, r = find_remap(sim, sim.pose)
                assert A == A_true and r == rule, (A_true, rule, A, r)
                # the chip now outputs robot axes: chip_matrix(t) @ A_true^T is the identity
                At = [[A_true[j][i] for j in range(3)] for i in range(3)]
                M = chip_matrix(t, rule)
                assert [[sum(M[i][k] * At[k][j] for k in range(3)) for j in range(3)] for i in range(3)] == \
                    [[1, 0, 0], [0, 1, 0], [0, 0, 1]]
                runs += 1
    # wrong poses are refused
    sim = SimChip(mounts[5], RULES[0], rng, tilt_deg=0)
    for bad in ({'x': 'z'}, {'y': 'z'}):   # same pose twice
        try:
            find_remap(sim, lambda axis, text: sim.pose(bad.get(axis, axis), text))
            raise AssertionError('same pose twice was accepted')
        except ValueError:
            pass
    left = SimChip(mounts[9], RULES[0], rng, tilt_deg=0)
    def on_left_side(axis, text):
        left.pose(axis, text)
        if axis == 'y':
            left.up = [-c for c in left.up]
    try:
        find_remap(left, on_left_side)
        raise AssertionError('left side was accepted')
    except ValueError:
        pass
    for t in TUPLES:   # every remap tuple maps back from its own short form
        assert parse_tuple(['XYZ'[i] for i in t[:3]] + [('NEG' if b else 'POS') for b in t[3:]]) == t
    print('selftest passed: %d runs (24 mounts x 4 register readings x 5), up to 20 degrees of tilt and 0.03 g noise;'
          ' same-pose and left-side errors refused' % runs)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--address', type=lambda s: int(s, 0), default=0x28, help='I2C address (0x28, or 0x29 with ADR high)')
    ap.add_argument('--show', nargs=6, metavar='A', help='apply this remap and stream readings, e.g. Z X Y POS NEG POS')
    ap.add_argument('--selftest', action='store_true', help='check the maths with a simulated chip, no hardware')
    args = ap.parse_args()
    if args.selftest:
        selftest()
    elif args.show:
        show(args.address, parse_tuple(args.show))
    else:
        run(args.address)


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print()
    except (ValueError, RuntimeError) as e:
        sys.exit('error: %s' % e)
