"""Run the Sit and GetUp policies in MuJoCo, with the inputs the robot will have.

    python sim/play_posture.py                  # window: the duck starts on the floor and gets up
    python sim/play_posture.py --check          # no window: randomized trials of both policies, prints the results
    python sim/play_posture.py --check getup --trials 400
    python sim/play_posture.py --video demo.mp4 # fall, get up, sit, stand, shove, get up again

Keys in the window: S sit or stand, P shove, F drop the duck at a random angle.

The duck's legs, trunk and head collide with each other here, unlike in play_policy.py. Every trial draws its own
floor friction, body masses, servo strength and sensor noise. Needs the same packages as play_policy.py.
"""

from __future__ import annotations

import argparse
import multiprocessing
import os
import time
from pathlib import Path

import mujoco
import numpy as np

import scenes
from play_policy import Policy, find_policy

SIT, STAND = (1.0, 0.0, 0.0), (0.0, 0.0, 0.0)
HEAD = ("neck_pitch", "head_pitch", "head_yaw", "head_roll")
FEET = ("left_ankle", "right_ankle")
SEAT = ("left_hip_yaw", "right_hip_yaw", "trunk")
GETUP_S = 20.0  # length of one fall trial: room for a second attempt after a late shove
HAND_OVER_RAD = 0.3  # Sit takes over once every joint is this close to the home pose
FIRST_TRY_S = 9.0  # standing by then means the first attempt worked


class Duck:
    """The self-colliding model on the flat floor, with randomization and the quantities the checks need."""

    def __init__(self, spec: mujoco.MjSpec | None = None):
        self.model, self.data = scenes.load_self_colliding(spec)
        m = self.model
        self.trunk = m.body("trunk").id
        self.floor = m.geom("floor").id
        self.nominal = (m.body_mass.copy(), m.body_inertia.copy(), m.geom_friction.copy(),
                        m.actuator_gainprm.copy(), m.actuator_biasprm.copy())  # fmt: skip

    def randomize(self, rng: np.random.Generator) -> None:
        """The training ranges: friction 0.5-1.2, mass +-15 % per body, servo stiffness +-20 %."""
        m = self.model
        mass, inertia, friction, gain, bias = self.nominal
        k = rng.uniform(0.85, 1.15, m.nbody)
        m.body_mass[:], m.body_inertia[:] = mass * k, inertia * k[:, None]
        m.geom_friction[:] = friction
        m.geom_friction[:, 0] = rng.uniform(0.5, 1.2)
        k = rng.uniform(0.8, 1.2, m.nu)
        m.actuator_gainprm[:], m.actuator_biasprm[:] = gain * k[:, None], bias * k[:, None]

    def home(self) -> None:
        mujoco.mj_resetDataKeyframe(self.model, self.data, self.model.key("home").id)
        mujoco.mj_forward(self.model, self.data)

    def drop(self, policy: Policy, rng: np.random.Generator) -> None:
        """Drop the duck at a random angle with its servos holding a random pose, and let it come to rest."""
        m, d = self.model, self.data
        mujoco.mj_resetData(m, d)
        near = np.clip(policy.default + rng.uniform(-0.3, 0.3, m.nu), policy.lo, policy.hi)
        pose = rng.uniform(policy.lo, policy.hi) if rng.random() < 0.5 else near
        quat = rng.standard_normal(4)
        d.qpos[:3], d.qpos[3:7] = (0, 0, 0.32), quat / np.linalg.norm(quat)
        d.qpos[policy.qadr] = pose
        d.ctrl[policy.acts] = pose
        for _ in range(round(2.0 / m.opt.timestep)):
            mujoco.mj_step(m, d)
        policy.action[:] = 0
        policy.target = pose.copy()

    def floor_forces(self) -> dict[str, float]:
        """Normal force between the floor and each body [N]."""
        m, d, out, w = self.model, self.data, {}, np.zeros(6)
        for i in range(d.ncon):
            a, b = d.contact[i].geom
            if self.floor in (a, b):
                mujoco.mj_contactForce(m, d, i, w)
                name = m.body(m.geom_bodyid[b if a == self.floor else a]).name
                out[name] = out.get(name, 0.0) + w[0]
        return out

    def tilt(self) -> float:
        return float(np.degrees(np.arccos(np.clip(self.data.xmat[self.trunk][8], -1, 1))))

    def height(self) -> float:
        return float(self.data.xpos[self.trunk][2])

    def standing(self) -> bool:
        """Upright, at full height, with nothing but feet on the floor."""
        return self.tilt() < 20 and self.height() > 0.15 and set(self.floor_forces()) <= set(FEET)

    def both_feet(self) -> bool:
        f = self.floor_forces()
        return all(f.get(n, 0.0) > 0.5 for n in FEET)

    def shake(self) -> float:
        """Typical joint speed right now [rad/s]; close to 0 when the duck holds still."""
        return float(np.sqrt(np.mean(self.data.qvel[6:] ** 2)))

    def seated(self) -> bool:
        f = self.floor_forces()
        seat = sum(f.get(n, 0.0) for n in SEAT)
        return self.tilt() < 20 and self.height() < 0.07 and seat > 5 and not any(n in f for n in HEAD)


class NoisyPolicy(Policy):
    """The policy with the sensor noise it was trained with."""

    rng: np.random.Generator | None = None

    def observe(self, data, command):
        obs = super().observe(data, command)
        if self.rng is not None:
            n, s = len(self.default), self.spec["obs_scales"]
            amp = np.concatenate([np.full(3, 0.2 * s["gyro"]), np.full(3, 0.05), np.zeros(3), np.full(n, 0.02),
                                  np.full(n, 1.0 * s["joint_vel"]), np.zeros(n)])  # fmt: skip
            obs = obs + amp * self.rng.uniform(-1, 1, len(obs))
        return obs


class RecoveryClock:
    """The GetUp policy's command, from time and the gravity direction alone, as the robot will keep it."""

    def __init__(self, policy: Policy):
        self.spec, self.dt = policy.spec["clock"], 1 / policy.spec["control_hz"]
        self.restart()

    def restart(self) -> None:
        self.t, self.side = 0.0, None

    def command(self, duck: Duck) -> np.ndarray:
        """The command for this step; moves the clock on by one step."""
        up, c = duck.data.xmat[duck.trunk].reshape(3, 3)[2], self.spec
        if self.side is None and self.t >= c["choose_side_at_s"]:
            self.side = "front" if up[0] < 0 else "back"
        end = c["duration_s"][self.side or "front"]
        if self.t > end + c["restart_after_s"] and up[2] < np.cos(np.radians(c["restart_tilt_deg"])):
            self.restart()
        progress = min(1.0, self.t / c["duration_s"][self.side or "front"])
        self.t += self.dt
        return np.array([progress, {None: 0.0, "front": -1.0, "back": 1.0}[self.side], 0.0])


def tick(duck: Duck, policy: Policy, command) -> None:
    policy.act(duck.data, command)
    for _ in range(policy.substeps):
        mujoco.mj_step(duck.model, duck.data)


# ----------------------------------------------------------------------------------------------
# Checks: one process per core, every trial seeded by its number
# ----------------------------------------------------------------------------------------------


def _start(path: str, baseline: bool) -> None:
    global _duck, _policy, _baseline
    _duck, _baseline = Duck(), baseline
    _policy = NoisyPolicy(Path(path), _duck.model)


class ScriptedRecovery:
    """The motion the GetUp policy learned from, replayed on the same clock with no other feedback."""

    def __init__(self, duck: Duck, policy: Policy, clock: RecoveryClock):
        import motors  # on the path since scenes.load_self_colliding()

        self.paths = {k: tuple(map(np.array, motors.recovery_path(k))) for k in ("front", "back")}
        self.duck, self.policy, self.clock = duck, policy, clock

    def tick(self) -> None:
        duck, p = self.duck, self.policy
        self.clock.command(duck)
        times, poses = self.paths[self.clock.side or "front"]
        target = np.array([np.interp(self.clock.t, times, poses[:, j]) for j in range(poses.shape[1])])
        p.target = np.clip(target, p.target - p.max_step, p.target + p.max_step)
        duck.data.ctrl[p.acts] = p.target
        for _ in range(p.substeps):
            mujoco.mj_step(duck.model, duck.data)


def getup_trial(seed: int) -> dict:
    """One fall, with a shove at a random moment of the first attempt or just after it."""
    duck, policy, rng = _duck, _policy, np.random.default_rng(seed)
    duck.randomize(rng)
    policy.rng = rng
    duck.drop(policy, rng)
    clock = RecoveryClock(policy)
    script = ScriptedRecovery(duck, policy, clock) if _baseline else None
    up = duck.data.xmat[duck.trunk].reshape(3, 3)[2]  # world up in the trunk frame
    axis = int(np.argmax(np.abs(up)))
    start = (("on its front" if up[0] < 0 else "on its back"), "on a side",
             ("upright" if up[2] > 0 else "upside down"))[axis]  # fmt: skip
    since, head, spin, shake, hz = None, 0.0, 0.0, [], policy.spec["control_hz"]
    shove, angle = round(rng.uniform(0.0, FIRST_TRY_S) * hz), rng.uniform(-np.pi, np.pi)
    for i in range(round(GETUP_S * hz)):
        if i == shove:
            duck.data.qvel[:2] += 0.4 * np.array([np.cos(angle), np.sin(angle)])
        script.tick() if script else tick(duck, policy, clock.command(duck))
        head = max(head, sum(v for k, v in duck.floor_forces().items() if k in HEAD))
        spin = max(spin, float(np.linalg.norm(duck.data.qvel[3:6])))
        if i >= (GETUP_S - 1) * hz:
            shake.append(duck.shake())
        if not duck.standing():
            since = None
        elif since is None:
            since = (i + 1) / hz
    return {"start": start, "ok": since is not None and since <= GETUP_S - 1, "time": since, "head": head, "spin": spin,
            "shake": float(np.mean(shake))}  # fmt: skip


def sit_trial(seed: int) -> dict:
    """Three sits and three stands with a shove in each; a trial ends at the first fall."""
    duck, policy, rng = _duck, _policy, np.random.default_rng(seed)
    duck.randomize(rng)
    policy.rng = rng
    duck.home()
    policy.action[:] = 0
    policy.target = policy.default.copy()
    hz = policy.spec["control_hz"]
    progress, knots, _, poses = 0.0, *_sit_path()
    out = {"sit": 0, "stand": 0, "fell": False, "down": 0.0, "landing": 0.0, "lifted": [], "shake": []}
    for phase in range(6):
        command = SIT if phase % 2 == 0 else STAND
        shove = round(rng.uniform(0.0, 4.5) * hz)
        for i in range(round(5 * hz)):
            if i == shove:
                angle = rng.uniform(-np.pi, np.pi)
                duck.data.qvel[:2] += 0.2 * np.array([np.cos(angle), np.sin(angle)])
            if _baseline:
                step = 1 / hz / 2.0
                progress += np.clip(command[0] - progress, -step, step)
                duck.data.ctrl[policy.acts] = [np.interp(progress, knots, poses[:, j]) for j in range(poses.shape[1])]
                for _ in range(policy.substeps):
                    mujoco.mj_step(duck.model, duck.data)
            else:
                tick(duck, policy, command)
            if i != shove:
                out["down"] = max(out["down"], -duck.data.qvel[2])
            if command[0]:
                f = duck.floor_forces()
                out["landing"] = max(out["landing"], sum(f.get(n, 0.0) for n in SEAT))
            elif i >= 4 * hz and not shove < i < shove + hz:
                out["lifted"].append(not duck.both_feet())
                out["shake"].append(duck.shake())
            if duck.tilt() > 60:
                out["fell"] = True
                return out
        key = "sit" if command[0] else "stand"
        out[key] += int(duck.seated() if command[0] else duck.standing())
    return out


def _start_show(getup: str, sit: str) -> None:
    global _show
    _show = Show(Path(getup), Path(sit))


def hand_over_trial(seed: int) -> dict:
    """A fall without shoves: GetUp, then Sit holding the stand. Counts falls after the duck first stood."""
    _show.rng = np.random.default_rng(seed)
    _show.duck.randomize(_show.rng)
    _show.drop()
    stood, down, falls, at = False, True, 0, None
    for i in range(round(GETUP_S * _show.sit.spec["control_hz"])):
        _show.tick()
        if at is None and _show.active is _show.sit:
            at = (i + 1) / _show.sit.spec["control_hz"]
        fallen = _show.duck.tilt() > 50
        falls += int(stood and fallen and not down)
        stood, down = stood or _show.duck.standing(), fallen
    return {"falls": falls, "at": at, "ok": falls == 0 and at is not None and _show.duck.standing()}


def check_hand_over(getup: Path, sit: Path, trials: int) -> bool:
    with multiprocessing.Pool(max(1, (os.cpu_count() or 2) // 2), _start_show, (str(getup), str(sit))) as pool:
        r = pool.map(hand_over_trial, range(trials), chunksize=4)
    ok, times = sum(x["ok"] for x in r), [x["at"] for x in r if x["at"] is not None]
    print(f"GetUp, then Sit, no shoves: {ok} / {trials} = {ok / trials:.1%} up and stayed up; "
          f"{sum(x['falls'] > 0 for x in r)} fell again, {trials - len(times)} never handed over"
          + (f"; Sit takes over after {np.median(times):.1f} s (median)" if times else ""))  # fmt: skip
    return ok / trials >= 0.95


def _sit_path():
    import motors  # on the path since scenes.load_self_colliding()

    progress, heights, poses = motors.sit_path()
    return np.array(progress), np.array(heights), np.array(poses)


def _run(trial, onnx: Path, trials: int, baseline: bool = False) -> list[dict]:
    with multiprocessing.Pool(max(1, (os.cpu_count() or 2) // 2), _start, (str(onnx), baseline)) as pool:
        return pool.map(trial, range(trials), chunksize=4)


def check_getup(onnx: Path, trials: int) -> bool:
    rates = []
    print(f"{trials} falls, {GETUP_S:.0f} s each with a 0.4 m/s shove; up means standing for at least the last second")
    for label, baseline in ((f"GetUp policy, {onnx.parent.name}/{onnx.name}", False), ("script, no feedback", True)):
        r = _run(getup_trial, onnx, trials, baseline)
        ok = sum(x["ok"] for x in r)
        rates.append(ok / trials)
        first = sum(x["ok"] and x["time"] < FIRST_TRY_S for x in r)
        print(f"{label}: {ok} / {trials} = {ok / trials:.1%} up, {first / trials:.1%} at the first attempt")
        for start in ("on its front", "on its back", "on a side", "upside down", "upright"):
            g = [x for x in r if x["start"] == start]
            t = [x["time"] for x in g if x["ok"]]
            if g:
                print(f"  {start:13s} {len(t):4d} / {len(g):<4d}"
                      + (f" after {np.median(t):.1f} s (median), {np.max(t):.1f} s (slowest)" if t else ""))
        head, spin = [x["head"] for x in r], [x["spin"] for x in r]
        print(f"  hardest head knock {np.median(head):.0f} N, fastest turn {np.median(spin):.1f} rad/s (medians; "
              f"95 % below {np.percentile(head, 95):.0f} N and {np.percentile(spin, 95):.1f} rad/s)")
        print(f"  joints moving at {np.median([x['shake'] for x in r if x['ok']]):.2f} rad/s while standing still")
    return rates[0] >= 0.95


def check_sit(onnx: Path, trials: int) -> bool:
    rates = []
    for label, baseline in (("Sit policy", False), ("same path, no feedback", True)):
        r = _run(sit_trial, onnx, trials, baseline)
        full = sum(x["sit"] == 3 and x["stand"] == 3 for x in r)
        rates.append(full / trials)
        print(f"{label}: {trials} trials of 3 sits and 3 stands, a 0.2 m/s shove in each" if not baseline else label)
        print(f"  all six done   {full:4d} / {trials} = {full / trials:.1%}; fell in {sum(x['fell'] for x in r)}")
        print(f"  seated {sum(x['sit'] for x in r)} / {3 * trials}, stood {sum(x['stand'] for x in r)} / {3 * trials}; "
              f"fastest drop {np.median([x['down'] for x in r]):.2f} m/s, seat force peak "
              f"{np.median([x['landing'] for x in r]):.0f} N (medians; the duck weighs 15 N)")
        lifted = [v for x in r for v in x["lifted"]]
        shake = np.mean([v for x in r for v in x["shake"]])
        print(f"  standing still: joints moving at {shake:.2f} rad/s, a foot unloaded {np.mean(lifted):.1%} of the time")
    return rates[0] >= 0.95


# ----------------------------------------------------------------------------------------------
# Window and video
# ----------------------------------------------------------------------------------------------


class Show:
    """GetUp until the duck has stood near the home pose for half a second, then Sit; back when the duck falls."""

    def __init__(self, getup: Path, sit: Path, seed: int = 0):
        self.duck, self.rng = Duck(), np.random.default_rng(seed)
        self.getup, self.sit = Policy(getup, self.duck.model), Policy(sit, self.duck.model)
        self.clock = RecoveryClock(self.getup)
        self.drop()

    def drop(self) -> None:
        self.duck.drop(self.getup, self.rng)
        self.active, self.want_sit, self.up_for = self.getup, False, 0.0
        self.clock.restart()

    def shove(self, speed: float) -> None:
        angle = self.rng.uniform(-np.pi, np.pi)
        self.duck.data.qvel[:2] += speed * np.array([np.cos(angle), np.sin(angle)])
        self.duck.data.qvel[3:5] += self.rng.uniform(-1, 1, 2) * speed * 4

    def _switch(self, to: Policy) -> None:
        to.action = np.clip((self.active.target - to.default) / to.spec["action_scale"], -4, 4)
        to.target = self.active.target.copy()
        self.active = to

    def tick(self) -> None:
        if self.active is self.getup:
            offset = np.abs(self.duck.data.qpos[self.sit.qadr] - self.sit.default).max()
            ready = self.duck.tilt() < 20 and offset < HAND_OVER_RAD  # both measurable on the robot
            self.up_for = self.up_for + 0.02 if ready else 0.0
            if self.up_for > 0.5:
                self._switch(self.sit)
        elif self.duck.tilt() > 50:
            self.want_sit, self.up_for = False, 0.0
            self._switch(self.getup)
            self.clock.restart()
        if self.active is self.getup:
            tick(self.duck, self.getup, self.clock.command(self.duck))
        else:
            tick(self.duck, self.sit, SIT if self.want_sit else STAND)


def video(show: Show, path: str) -> None:
    import imageio.v2 as imageio

    m, d = show.duck.model, show.duck.data
    renderer, cam = mujoco.Renderer(m, 480, 640), mujoco.MjvCamera()
    cam.distance, cam.azimuth, cam.elevation = 0.8, 140, -14
    events = {7.0: "sit", 11.0: "stand", 15.0: "shove", 22.0: "drop", 29.0: "sit", 33.0: "stand"}
    with imageio.get_writer(path, fps=50, quality=8, macro_block_size=8) as out:
        for i in range(round(37.0 * 50)):
            event = events.get(round(i / 50, 2))
            if event in ("sit", "stand"):
                show.want_sit = event == "sit"
            elif event == "shove":
                show.shove(1.5)
            elif event == "drop":
                show.drop()
            show.tick()
            cam.lookat[:] = [*d.xpos[show.duck.trunk][:2], 0.1]
            renderer.update_scene(d, cam)
            out.append_data(renderer.render())
    renderer.close()
    print(f"video: {path}")


def view(show: Show) -> None:
    import mujoco.viewer

    def key(code: int) -> None:
        if code == ord("S"):
            show.want_sit = not show.want_sit
        elif code == ord("P"):
            show.shove(1.0)
        elif code == ord("F"):
            show.drop()

    with mujoco.viewer.launch_passive(show.duck.model, show.duck.data, key_callback=key) as viewer:
        viewer.cam.trackbodyid, viewer.cam.type = show.duck.trunk, mujoco.mjtCamera.mjCAMERA_TRACKING
        viewer.cam.distance = 0.9
        while viewer.is_running():
            start = time.time()
            with viewer.lock():
                show.tick()
            viewer.sync()
            time.sleep(max(0.0, 0.02 - (time.time() - start)))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--getup", metavar="POLICY", help="run folder or .onnx file (default: your newest, else policy/trained)")
    parser.add_argument("--sit", metavar="POLICY", help="run folder or .onnx file (default: your newest, else policy/trained)")
    parser.add_argument("--check", nargs="?", const="both", choices=("both", "sit", "getup"), help="randomized trials")
    parser.add_argument("--trials", type=int, default=200)
    parser.add_argument("--video", metavar="MP4", help="record a fall, getting up, sitting and a shove")
    args = parser.parse_args()
    if args.check:
        ok = True
        if args.check != "sit":
            ok &= check_getup(find_policy(args.getup, "GetUp"), args.trials)
        if args.check != "getup":
            ok &= check_sit(find_policy(args.sit, "Sit"), args.trials)
        if args.check == "both":
            ok &= check_hand_over(find_policy(args.getup, "GetUp"), find_policy(args.sit, "Sit"), args.trials)
        print("PASS" if ok else "FAIL", "(at least 95 % of the trials)")
        raise SystemExit(0 if ok else 1)
    show = Show(find_policy(args.getup, "GetUp"), find_policy(args.sit, "Sit"))
    video(show, args.video) if args.video else view(show)


if __name__ == "__main__":
    main()
