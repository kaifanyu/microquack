# Microquack

A small walking duck robot: the Microduck layout with 14 Feetech STS3215 servos, a Raspberry Pi Zero 2 W and bus servo adapter in the head, and a 2S 18650 pack in the back. It reuses the parts of an Open Duck Mini v2.

Status: designed, not yet built or tested on hardware.

## 新电脑和新会话

### 新会话提示词

在 Microquack 仓库里打开新聊天，贴上这一段。

> 请先只读接手 Microquack。按顺序读根目录 AGENTS.md、RULES.md、STATUS.md、BOARD.md，再读 agent/AGENTS.md、agent/context/README.md 和 .hypo/thinking/astra.md。看 git status、最近五次提交和 frontend/data/roadmap.json，对照需要的分区规则、需求、源码和模型规格核实进度。用 hw status 查看占用，如果没有全局中文 hw，用 python agent/setup.py hw status。分清本机、训练机和真机，分清已经验证、写好待测、还在设计的功能。用中文简短告诉我项目目标、当前可用能力、最近改了什么、未解决的问题、建议下一步和其他 Agent 在改什么。列出不一致或缺失的信息。先等我提问，不要自动接着旧任务做，不改文件，不安装、不训练、不启动服务、不调用其他 Agent。

### 第一次安装

准备 Git 和 Python 3.12。在仓库根目录运行一次。克隆仓库本身不会执行安装代码。

```sh
python agent/setup.py
```

需要在同一次安装中准备桌面 MuJoCo 控制台依赖时，改用 `python agent/setup.py --sim`。它把依赖装到项目的 `.venv`。GPU 训练另按 [Isaac Lab 说明](policy/README.md) 设置。安装后重新打开聊天，让客户端发现技能。

[技能清单](agent/skills.json) 和 [安装器](agent/setup.py) 随仓库保存。安装器把工具放在 `.agent-tools/`，把技能分别放在项目的 `.agents/skills/` 和 `.claude/skills/`。再次运行会保留已有技能目录。全局 `hw` 保持原样。

| 类型 | 名称 | 来源 |
| --- | --- | --- |
| 文档与协作检查 | Hypo Workflow 3.3.0，附 hypo-workflow-init、hypo-workflow-cleanup、hypo-workflow-experience | 固定 Git 版本，使用 `python agent/setup.py hw status` |
| 中文写作与汇报 | hypo-exp 1.3.0 | 自动安装 |
| 机械设计与运动装配 | [CADSmith](https://github.com/JonFermin/cadsmith) · 4 项 | 自动安装，含 `make-model`、`make-mechanism` |
| 尺寸、公差与工程验证 | [BaratiLab Mechanical Engineering Skills](https://github.com/BaratiLab/mechanical-engineering-skills) · 33 项 | 自动安装，含 `tolerance-stackup`、`cadsmith-text-to-cad` |
| 电子件与机械装配 | [OpenAI Physical Engineering](https://github.com/openai/community-plugins/tree/main/plugins/physical-engineering) · 3 项 | 自动安装，含 `engineer-subsystem`、`verify-engineering-design`、`prepare-engineering-handoff` |
| 多 Agent 讨论 | hypo-init、hypo-cleanup、hypo-rebuttal、hypo-tryout | 有 Multi-Hypo 源码时自动安装 |
| 会话可视化 | visualize | 由聊天客户端提供 |
| 可选工具 | computer-use、impeccable | 需要浏览器验收或网站设计时，按客户端能力另行配置 |

每次运行安装器都会补齐缺少的工程技能。三套工具的源码版本固定在清单里。首次建模或检查电路板时，按所选技能的说明准备 CAD 运行环境或 KiCad。

### Multi-Hypo 讨论

安装器优先读取同级的 `../multi-hypo/`。没有这个目录时，检查 `kaifanyu/Hypo-Workflow` 的 `multi-hypo` 分支。分支尚未发布时会提示跳过讨论组件，基础工具仍可用。也可将另一份 Multi-Hypo 仓库克隆到同级目录，再执行安装。若改用其他远程仓库或分支，同步修改清单里的 `multi.repo` 和 `multi.ref`。远程源码按首次取得的版本缓存。

以下命令从 Microquack 根目录运行。本机已有同级源码时可直接使用讨论入口。

```sh
python agent/setup.py multi agents
python agent/setup.py multi ui
python agent/setup.py multi debate
```

先用 `agents` 确认参与者可用。Astra 使用 Codex，Claude 使用 Claude Code，Gemini 使用 Antigravity CLI 或 Gemini CLI。各自安装并登录。打开页面的 **Rebuttals** 发起讨论，或在两位参与者都就绪后执行以下示例。实际讨论会使用各自账号的额度。

```sh
python agent/setup.py multi ask "Walk10D 如何验证边走边看时的稳定性？" --agents astra,claude --rounds 2
```

首轮各自回答，下一轮就分歧互相回应。在页面记录决定。无法直接调用的参与者可在自己的客户端用页面给出的参与提示，把提示中的 `hw debate` 替换成 `python agent/setup.py multi debate`。项目判断保存在 `.hypo/thinking/`，讨论保存在 `.hypo/debates/`。提交或公开前检查这些内容。

中文项目保留根目录的 `AGENTS.md`、`RULES.md`、`STATUS.md` 和 `BOARD.md`。当前 Multi-Hypo 按英文标题读取文档地图和协作板，目录占用和文档检查用中文 Workflow 核对。`PRODUCT.md` 提供网站设计背景，迁移时要同步更新规则中的文档地图。

## What's here

| Folder | Contents |
|---|---|
| [`hardware/`](hardware/BUILD.md) | Assembly, power, Pi setup, [wiring diagram](hardware/wiring_diagram.svg), [bill of materials](hardware/data/bom.json), placement data, print layout and audio clearance tools. |
| `hardware/stl/` | Every part to print: 42 files as STL and 3MF (43 pieces). `manifest.json` lists each one with its material, count and size. |
| `hardware/stl/print_plate/` | `microquack_plates.3mf`: all 43 pieces on 7 Bambu Studio plates. |
| `hardware/stl/steel/` | DXF and STEP files for the 4 steel bearing caps and 2 shims, with a cut list. |
| `frontend/` | The interactive 3D assembly website and the project roadmap. |
| [`docs/需求/`](docs/需求/) | Current behavior and checks for each feature. |
| `sim/` | The MuJoCo simulation model, generated from the website model. |
| [`agent/context/`](agent/context/README.md) | Start here for the repository map, setup, agent roles and milestone criteria. |
| [`agent/claude/`](agent/claude/) | PPO trainer, Isaac Lab setup, smoke test, training queue, MP4 recording and ONNX export. |
| [`agent/astra/`](agent/astra/) | Local MuJoCo controls for a desktop assistant, a simulated head camera and a test for starting from rest. |
| [`agent/skydive/`](agent/skydive/README.md) | Desktop test tasks and the proposed multi-model tool interface. |
| [`policy/`](policy/) | Shared Isaac Lab tasks, trained models and their specifications, plus the original training commands. |
| `runtime/` | `find_imu_remap.py`: run it on the Pi to find the BNO055 axis remap. |
| `tools/` | Site preview and build tools. The original `make_bambu_plates.py` command forwards to `hardware/`. |

## Print

Open `hardware/stl/print_plate/microquack_plates.3mf` in Bambu Studio. Plates 1–6 are PLA; plate 7 is TPU (soles and mouth). It is set up for a P2S; change the printer in Bambu Studio if you have another one. All seven plates take about 31 hours.

To rebuild the plates (needs Bambu Studio and numpy): `python hardware/make_bambu_plates.py`.

## Website

The site is published at <https://kaifanyu.github.io/microquack/>. Its pages are in `frontend/`. The site tool mounts print files, the wiring diagram and four hardware data files from `hardware/` at their original URLs. To preview it, use the Python standard library from the repo root.

```sh
python tools/site.py serve      # http://localhost:8742/
```

To publish, push to `main`: `.github/workflows/pages.yml` runs `python tools/site.py build`, which assembles the site in `_site/`, checks every local link, and deploys it. Before the first deploy, set the repo's **Settings → Pages → Build and deployment → Source** to **GitHub Actions**. Links to Markdown and code open the files on GitHub.

The home page (`index.html`) shows the duck walking in a sim preview, photos, the 3D assembly and the bill of materials (`hardware/data/bom.json`; printed and steel parts are counted from `hardware/stl/manifest.json`). The workbench is `workbench.html`. The Roadmap page (`roadmap.html`) tracks the pipeline from the room scan to the agent. It reads `frontend/data/roadmap.json`: to record progress, set a step's `status` to `done`, `doing` or `todo` and change `updated`. Stage and overall progress are counted from the steps.

## Simulation

### Drive the duck from a browser

Run these commands from the repository root in a Python 3.12 environment with desktop OpenGL.

```sh
python -m pip install mujoco numpy onnxruntime zstandard pillow
python agent/astra/serve.py
```

Open the control panel in [English](http://127.0.0.1:18743/#en) or [中文](http://127.0.0.1:18743/#zh).
The language switch in the top right preserves the current view, position and queued actions.
The browser remembers your selection. A link with a language specified takes precedence.

Select **Forward** to walk for two seconds or enter `Forward 2s, then sit` in **Command** and select **Run**.
Try `Turn left for one second, then look right` or `前进两秒，再坐下`. Both languages work in either view.
Use **Stand up** to stand. **Stop** or Escape cancels the remaining actions. **Reset** returns to the start.
Use `--port 0` for a free port and open the URL printed by the server. Ctrl+C stops the server.

**Both cameras** shows the outside and head cameras together. Ask Skydive to find a color, walk up to the matching
marker and sit facing it. The panel names the marker only after the duck sits 30–65 cm away and faces within
20° of it. Try **Slight left**, **Slight right** and **Short step** for small corrections.

Open the [head-only test](http://127.0.0.1:18743/head#en) and hide other simulator windows to test visual search
without coordinates or an outside view. Both pages control the same duck. **New round** restarts with shuffled colors.
**Reset** keeps the layout. [Example prompts](agent/astra/README.md) explain how to run both trials.

Skydive handles voice input on the same computer. The page defaults to the bundled Walk and Sit models.
It has no access to a microphone, a physical camera or the motors.

For independent head control, [train and export Walk10D](policy/README.md#walk10d-with-independent-head-control)
and pass the resulting file to `python agent/astra/serve.py --walk10d PATH_TO_MODEL.onnx`.
No Walk10D weights are bundled. In **Walk 10D**, try `Forward 5s while looking left` and click
**Look right** while walking. The original timer keeps counting down.

### Stand and inspect the walk cycle

Needs Python 3.10+ and MuJoCo. From the repo root:

```sh
pip install mujoco zstandard
python sim/run.py           # stands on the floor; drag parts with the mouse
python sim/run.py --walk    # plays the walk cycle with the trunk held in the air
python sim/run.py --check   # no window: checks standing and walking, prints the results
```

No balance controller is included, so the walk cycle plays on a held trunk, as in the website's Floating mode.

### Scenes

Until the room scan exists, the duck can stand in ready-made rooms and a park:

```sh
python sim/scenes.py fetch                       # once: 120 AI2-THOR rooms, 2.1 GB download, 6 GB unpacked
python sim/scenes.py list                        # flat, park, ithor/FloorPlan1 ... ithor/FloorPlan430
python sim/run.py --scene park                   # uneven grass, a hill, a 2 cm curb, trees, a bench
python sim/run.py --scene ithor/FloorPlan201     # a living room; 1-30 kitchens, 201-230 living rooms,
                                                 # 301-330 bedrooms, 401-430 bathrooms
python sim/run.py --scene park --snapshot park.png   # no window: save a picture of the start
python sim/scenes.py check all                   # stand the duck in every scene: about 5 minutes
```

The rooms come from [MolmoSpaces](https://github.com/allenai/molmospaces) (AI2-THOR scenes tuned for MuJoCo; CC BY 4.0) and are unpacked to `~/.cache/microquack`, outside the repository; set `MICROQUACK_ASSETS` to put them elsewhere. In every scene the duck starts at the origin facing +x; in a room, the room is moved so that its most open patch of floor is under the duck.

Files the simulation uses:

| File | What it is |
|---|---|
| `sim/scene.xml` | Floor, lights and the `home` standing pose. Load this one, for example in your own MuJoCo code. |
| `sim/microquack.xml` | The robot: 15 bodies, 14 STS3215 position actuators, an IMU site on the BNO055 chip, and foot contact sensors. |
| `sim/meshes/*.stl` | One mesh per body. |
| `sim/run.py` | The launcher above. |
| `sim/scenes.py` | Downloads the rooms, builds the park and puts the duck into any scene. |
| `sim/play_policy.py` | Runs a policy trained in `policy/` from its ONNX file and `*_spec.json`. |
| `sim/play_posture.py` | Runs the sitting and fall-recovery policies, with self-collision on. |
| `frontend/models/walk_cycle.json` | The walk cycle `--walk` plays (14 joints, 50 Hz). |
| `sim/glb_to_mjcf.py` | Regenerates the three model files from `frontend/models/microquack.glb`. |

Masses, servo parameters and the hip-yaw, ankle, neck and head ranges are estimates; the XML marks the placeholders. After changing the website model, regenerate:

```sh
pip install trimesh numpy scipy pygltflib mujoco fast_simplification
python sim/glb_to_mjcf.py
```

## Training

[policy/README.md](policy/README.md) sets up Isaac Lab 3.0 and trains walking, rough-ground, running, sitting and fall-recovery policies on the same model as `sim/`. It runs the same way on a headless Linux GPU server (over SSH) and on a Windows PC with an NVIDIA GPU (in Git Bash):

```sh
bash agent/claude/setup_server.sh
agent/claude/run.sh smoke_test.py --video
agent/claude/train_queue.sh
```

The original commands from `policy/` still work. Both entry points use `policy/.server_env` and write to `policy/runs/`. On an RTX 3080 Ti the whole queue takes about 2 hours.

[`policy/trained/`](policy/trained) holds the best policy of each task, ready to run: `Walk`, `Rough`, `Run`, `Sit` and `GetUp`. To play one in MuJoCo, with only the inputs the robot itself will have:

```sh
pip install mujoco zstandard onnxruntime imageio imageio-ffmpeg
python sim/play_policy.py                        # the Walk policy in a window; arrow keys steer, space stops
python sim/play_policy.py --check --video walk.mp4   # no window: a fixed list of commands, prints how it tracks
python sim/play_policy.py policy/trained/Rough.onnx --scene park     # the rough-ground policy in the park
```

Without a file name, the players use your own newest run in `policy/runs/` if you have trained one.

To watch it fall, get up and sit down:

```sh
python sim/play_posture.py                       # a window: S sits or stands, P shoves, F drops the duck
python sim/play_posture.py --check               # no window: 200 random falls and 200 rounds of sitting with shoves
python sim/play_posture.py --video getup.mp4     # fall, get up, sit, stand, shove, get up again
```

## Build

[hardware/BUILD.md](hardware/BUILD.md) covers the Open Duck Mini v2 parts to reuse, the parts to buy, power and wiring, Pi setup and the runtime changes.

## Credits

Microquack started from [Papaduck](https://github.com/rafaelcaricio/papaduck_interactive) by Rafael Carício. It builds on [Open Duck Mini v2](https://github.com/apirrone/Open_Duck_Mini) by Antoine Pirrone and the Microduck layout.
