# Policy training (Isaac Lab)

Everything here runs either on a Linux GPU server over SSH or on a Windows PC with an NVIDIA GPU
(from Git Bash). The steps and commands are the same on both; only the setup checks differ. The robot
comes straight from `sim/microquack.xml`, so the MuJoCo sim and Isaac Lab always use the same model and
the same servo parameters.

| File | What it is |
|---|---|
| `setup_server.sh` | One-time setup on a server or PC: checks the machine, installs uv, Isaac Lab 3.0 and Isaac Sim 6.2. |
| `run.sh` | Runs any Python script inside Isaac Lab's environment, headless. Use it for everything. |
| `smoke_test.py` | Checks the robot in Isaac Lab (motors, contacts, standing, random actions) and can record an MP4. |
| `train_queue.sh` | Trains every policy from scratch in one unattended run: smoke test, walk, rough ground, run, exports, videos. |
| `claude_policy.py` | Reference PPO trainer, player and ONNX exporter: how I would train this robot. |
| `microquack_env/` | The Isaac Lab tasks `Microquack-Walk-v0`, `Microquack-Rough-v0` and `Microquack-Run-v0`. Your trainer imports this. |
| `microquack_env/motors.py` | Motor order, standing pose, joint ranges and STS3215 values, read from the MJCF. No Isaac Lab needed. |
| `microquack_env/robot.py` | The Isaac Lab articulation: MJCF spawn and the servo model. |
| `microquack_env/env_cfg.py` | Task settings: observations, commands, reward weights, randomization, terminations. |
| `microquack_env/env.py` | The environment itself (Isaac Lab direct workflow). |
| `microquack_env/launch.py` | Shared CLI flags and headless MP4 recording. |

Generated on the server and ignored by git: `assets/usd/` (the converted robot), `runs/` (checkpoints,
logs, videos) and `.server_env` (where Isaac Lab is installed).

## Requirements

| | Linux server | Windows PC |
|---|---|---|
| System | x86_64, Ubuntu 22.04 or newer (glibc 2.35+) | Windows 10 or 11, [Git for Windows](https://git-scm.com/download/win) for Git Bash |
| NVIDIA driver | 580.65.06 or newer | 580.88 or newer |
| Disk, memory | about 60 GB free, 32 GB RAM | the same |

- Isaac Lab 3.0 uses PyTorch with CUDA 13, hence the driver versions. uv provides Python 3.12.
- **For MP4s, a GPU with RT cores**: any GeForce RTX, L40S, L4, A10, A40, RTX 6000 Ada and similar.
  A100, H100 and other GPUs without RT cores can train but cannot render, because Isaac Sim's
  renderer is RTX-only.
- GPU memory decides how many robots run at once: 4096 used 5-6 GB on an RTX 3080 Ti; with an 8 GB
  card, set `NUM_ENVS=2048` or `--num_envs 2048`.
- In Docker, give the container `--gpus all -e NVIDIA_DRIVER_CAPABILITIES=all`, or rendering finds no Vulkan driver.

## Setup (once)

On the server in an SSH shell, on Windows in Git Bash:

```sh
git clone https://github.com/kaifanyu/microquack.git
cd microquack/policy
bash setup_server.sh                 # Isaac Lab goes to ~/IsaacLab; set ISAACLAB_DIR to change it
```

The first install downloads tens of GB. On Windows, if it stops with `failed to rename file ... being
used by another process`, the virus scanner was still reading a download: run the script again, and
finished downloads are reused.

Isaac Sim asks you to accept NVIDIA's Omniverse License Agreement the first time it starts. Read
it, then either answer the prompt or add `OMNI_KIT_ACCEPT_EULA=YES` to `policy/.server_env`.

## 1. Check the robot

```sh
./run.sh smoke_test.py --video
```

The first start takes several minutes: Isaac Sim compiles shaders and converts the MJCF to USD
(cached in `assets/usd/`). The test prints PASS/FAIL lines, writes `runs/smoke/report.json` with
the joint and body names as Isaac Lab sees them, and saves `runs/smoke/videos/*.mp4`: 3 s
standing with zero action, then 5 s of random actions. Fetch it from your computer with:

```sh
scp server:microquack/policy/runs/smoke/videos/*.mp4 .
```

## 2. Train everything in one go

```sh
./train_queue.sh                     # smoke test, walk, rough ground, run: exports and videos for each
NUM_ENVS=2048 ./train_queue.sh       # GPUs with less than 12 GB
WALK_ITERS=300 ROUGH_ITERS=0 RUN_ITERS=0 ./train_queue.sh    # a quick walk only; 0 skips a job
```

The walker trains from random weights. The rough-ground and run jobs then each start a new run from the
finished walker's weights (`--init`), so they learn their ground or speed instead of learning to stand
again. Each job writes its usual `runs/<task>_<date>/` folder, and the whole queue logs to
`runs/queue_<date>.log`. Start it inside `tmux` (server) or leave the Git Bash window open (Windows).

How long it takes, measured on a Windows PC with an RTX 3080 Ti (12 GB), 4096 robots per job:

| Job | Iterations | Speed | Time |
|---|---|---|---|
| smoke test | | | 1 min (the very first start adds a few minutes of shader compiling) |
| Walk | 1500 | 120,000-140,000 steps/s | 19 min |
| Rough | 1500 | 100,000 steps/s (terrain contacts cost more) | 25 min |
| Run | 1000 | 125,000 steps/s | 14 min |
| export + video | | | under 1 min per job |
| whole queue | | | 61 min |

Each job used about 5-6 GB of GPU memory. Time scales with the `fps` column the trainer prints every
iteration, so on another GPU, read it from the first iterations: a server GPU twice as fast halves
every row.

## 3. Train one task with the reference PPO

```sh
./run.sh claude_policy.py --task Microquack-Walk-v0                    # 4096 envs, 1500 iterations
./run.sh claude_policy.py --task Microquack-Walk-v0 --video            # plus a clip every 250 iterations
./run.sh claude_policy.py --resume runs/<run>/model_1500.pt --iterations 1000
./run.sh claude_policy.py --task Microquack-Rough-v0 --init runs/<walk run>/model_1500.pt   # new run, walk weights
```

Each run gets a folder `runs/<task>_<date>/` with `model_<iteration>.pt` every 100 iterations,
`progress.jsonl` (one line per iteration), `policy_spec.json`, TensorBoard events and `videos/`.
Keep training alive after you log out with `tmux` or `nohup ... &`. To watch TensorBoard from your
computer:

```sh
ssh -L 6006:localhost:6006 server
./run.sh -m tensorboard.main --logdir runs --port 6006    # then open http://localhost:6006
```

Then make videos of a trained policy and export it:

```sh
./run.sh claude_policy.py --play runs/<run>/model_1500.pt --video                     # random commands
./run.sh claude_policy.py --play runs/<run>/model_1500.pt --video --command 0.2 0 0   # 0.2 m/s forward
python claude_policy.py --export runs/<run>/model_1500.pt     # any Python with torch; no Isaac Lab needed
```

The export writes `model_1500.onnx` (observation normalization included), a TorchScript copy and
`model_1500_spec.json`, which tells the robot how to build the observation and use the output.

## 4. Write your own trainer

Your script only has to follow Isaac Lab 3.0's launch order. Run it with `./run.sh my_ppo.py`.

```python
import argparse, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # the policy/ folder
import microquack_env                                  # registers the tasks; safe before launch
from microquack_env import launch
from isaaclab.app import add_launcher_args, launch_simulation

parser = argparse.ArgumentParser()
launch.add_args(parser)                                # --task --num_envs --seed --video ...
add_launcher_args(parser)                              # --device, ...
args = parser.parse_args()

env_cfg = microquack_env.load_env_cfg(args.task)       # change rewards, commands, ... here
launch.prepare(env_cfg, args, run_dir="runs/mine")     # must come before launch (it sets up video)

with launch_simulation(env_cfg, args):
    import gymnasium as gym, torch
    env = gym.make(args.task, cfg=env_cfg)
    obs, _ = env.reset()                               # {"policy": (N, 51), "critic": (N, 57)}
    for _ in range(1000):
        actions = torch.zeros(env.unwrapped.num_envs, 14, device=env.unwrapped.device)
        obs, reward, terminated, truncated, extras = env.step(actions)   # all torch tensors on the GPU
    env.close()
    sys.exit(0)        # closing Isaac Sim ends the process, so finish everything inside the block
```

- `terminated` means the robot fell; `truncated` means the 20 s episode ran out (bootstrap it).
  Environments reset themselves.
- `extras["log"]` holds per-term episode rewards and termination counts, refreshed when episodes end.
- With `--video`, the env records env 0 by itself; you don't call anything.
- Rewards, commands and randomization are fields of `env_cfg` (see `env_cfg.py`), so most
  experiments need no change to `env.py`.

## Observation and action

The policy runs at 50 Hz. Everything is in motor order:

| # | Joint | # | Joint |
|---|---|---|---|
| 0 | left_hip_yaw | 7 | head_yaw |
| 1 | left_hip_roll | 8 | head_roll |
| 2 | left_hip_pitch | 9 | right_hip_yaw |
| 3 | left_knee | 10 | right_hip_roll |
| 4 | left_ankle | 11 | right_hip_pitch |
| 5 | neck_pitch | 12 | right_knee |
| 6 | head_pitch | 13 | right_ankle |

**Policy observation (51 values), all measurable on the robot:**

| Index | Term | On the robot |
|---|---|---|
| 0–2 | gyro × 0.25 | BNO055 angular velocity [rad/s] in the IMU frame: x forward, y left, z up |
| 3–5 | gravity direction | the accelerometer reading at rest, normalized and negated: (0, 0, −1) upright |
| 6–8 | command | vx, vy [m/s], yaw rate [rad/s] |
| 9–22 | joint position − standing pose | servo positions [rad] |
| 23–36 | joint velocity × 0.05 | servo speeds [rad/s] |
| 37–50 | last action | the previous network output, clipped |

The critic also gets the trunk's linear velocity (3), its height (1) and two foot-contact flags
(57 values in all). Training adds noise to the policy observation only.

**Action (14 values):** `target = standing pose + 0.25 × clip(action, −4, 4)`, clipped to the
joint limits, and moved at most 4.7 rad/s (the STS3215's no-load speed at 7.4 V) from the previous
target. The robot runtime must apply exactly this; `*_spec.json` holds the numbers.

## Tasks

| | Walk | Rough | Run |
|---|---|---|---|
| ground | flat | 3 m tiles in 10 difficulty rows: flat, bumps to 1.5 cm, slopes to 10°, blocks to 2 cm, steps to 2.5 cm | flat |
| forward speed | −0.15 to 0.3 m/s | as Walk | 0.2 to 0.6 m/s |
| sideways speed | ±0.15 m/s | as Walk | ±0.1 m/s |
| turn rate | ±1.0 rad/s | as Walk | ±0.5 rad/s |
| zero commands | 10 % | as Walk | none |

Rough is the walk task on ground scaled to the duck, for the park scene, rugs and door sills. It keeps
the same observation and action, so the duck feels the ground through its joints and IMU and does
not see it; trunk height is measured above the lower foot instead of above flat ground, and the tilt
penalty is lighter because slopes tilt the trunk on purpose.

The run speeds are a guess for a 17 cm robot; tune them once walking works. Commands change every
4–8 s. Episodes last 20 s and end early if the trunk or head touches the floor, the trunk drops
below 9 cm or tilts past 60°.

Rewards (weights in `RewardCfg`): velocity tracking, single-stance foot air time, a stand-still
penalty for zero commands, and penalties on vertical speed, roll and pitch rates, tilt, trunk height,
torque, joint acceleration, action changes, joint limits, splayed hips, head motion, foot sliding, tilted soles (not
on Rough), non-foot contacts and falling. Randomization (`EventCfg`): friction 0.5–1.2, every body's mass
±15 %, servo gains ±20 % at each reset, how well each sole resists twisting, and pushes every 5–10 s.

PhysX lets any part of a foot within the contact offset of the ground grip, so a foot on one corner would
behave like a whole sole. The ground's offset is therefore 0.1 mm, and each foot gets its own offset between
0.1 mm (pivots freely) and 3 mm (full grip). Keep this when changing the terrain.

## Before trusting a policy on the robot

- **Run so far on one Windows PC (RTX 3080 Ti) only, not yet on a Linux server.** The smoke test
  passes there and all three tasks train. On a new machine run the smoke test first; if something
  breaks, `report.json` and the traceback show where.
- Play it in MuJoCo first: `python sim/play_policy.py policy/runs/<run folder> --check` from the repo root uses only
  the ONNX file and `*_spec.json`, as the robot will. The Walk policy matches its Isaac Lab speeds there.
  Use Rough, not Walk, on uneven ground: Walk falls in the park scene.
- Soles that resist twisting still matter. Without any twisting friction in MuJoCo (the model uses 0.02, an
  estimate), Walk does 0.17 for a 0.2 m/s command, Rough 0.09 with a drift to one side, and Run 0.26 for 0.6.
  Measure the printed soles.
- Rough mostly stands still when told to walk backward at 0.1 m/s.
- Reward weights are starting points, not tuned values.
- Masses, servo gains and several joint ranges are estimates (see the comments in
  `sim/microquack.xml`). Measure them, regenerate the sim, and the env follows.
- Check the IMU on the robot with `runtime/find_imu_remap.py --show ...`: standing upright, the
  accelerometer should read about (0, 0, +9.8) m/s², which becomes the gravity term (0, 0, −1).
- Open Duck's runtime lays out its observation differently, so its policy loop needs adapting to
  the layout above before it can run these policies.

## Adding a camera (vision)

Isaac Lab 3.0 renders cameras as scene sensors. Add a `CameraCfg` (from `isaaclab.sensors`) to
`MicroquackSceneCfg`, parented to the `head_roll` body, read it in `_get_observations` from
`self.scene["head_camera"].data.output["rgb"].torch`, and keep the image small (for example 64×48)
so thousands of environments still fit on the GPU. Cameras need the same RTX GPU as videos.
