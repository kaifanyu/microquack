# Microquack · 新 Agent 从这里开始

先判断你要改的是鸭子的身体、一个运动策略、实验环境，还是给鸭子发指令的上层。它们各有入口。V5 还没装机，当前能直接操作的是 MuJoCo 里的鸭子。

## 先找负责人和事实来源

1. 读根目录的 [AGENTS.md](../../AGENTS.md)、[RULES.md](../../RULES.md)、[STATUS.md](../../STATUS.md)、[BOARD.md](../../BOARD.md)，再读 [agent/AGENTS.md](../AGENTS.md) 和要改的分区规则。开工用 `hw status --as "工具名 月-日 时:分"`。动文件前在协作板认领目录，提交前用 `hw check --as "工具名 月-日 时:分"` 核对，提交后释放目录。
2. 按任务选下面一份上下文。目录名表示维护范围。仓库里没有常驻的 Claude 或 Skydive 服务自动分发任务。训练器也不调用 Claude API。
3. 对照[需求](../../docs/需求/)查现在的行为，按 [roadmap.json](../../frontend/data/roadmap.json) 查项目进度。Multi-Hypo 继续从 [.hypo/thinking/astra.md](../../.hypo/thinking/astra.md) 读 Astra 的判断。根目录的流程文件各保留一份。

| 工作 | 入口 | 交给下一环的内容 |
| --- | --- | --- |
| 在 Isaac Lab 训练和导出 | [Claude](../claude/README.md) | 同一次训练的 ONNX、规格和评估记录 |
| 在 MuJoCo 回放，检查起步、视角、动作切换 | [Astra](../astra/README.md) | 可操作的本地网页、测试任务和判定结果 |
| 操作网页，设计多模型对照实验 | [Skydive](../skydive/README.md) | 任务、可见信息、可用动作、通过条件。工具接口和实时语音是下一阶段设计 |
| 复核实体装配与传感器 | [硬件](../../hardware/BUILD.md) | 实测尺寸、质量、轴向、限位，交给模型生成和训练 |

## 仓库结构

```text
microquack/
├─ README.md · PRODUCT.md                 使用说明和网站定位
├─ AGENTS.md · RULES.md · STATUS.md · BOARD.md
├─ .hypo/thinking/astra.md               Multi-Hypo 读取的项目判断
├─ .github/workflows/pages.yml           推送 main 后构建、发布静态站
├─ .gitattributes · .gitignore           脚本换行、模型和本地文件约定
├─ agent/
│  ├─ AGENTS.md · context/README.md      分工和接手入口
│  ├─ claude/                            PPO、安装、启动、冒烟测试、队列和导出
│  ├─ astra/                             serve.py、duck.py、index.html、起步与控制台测试
│  └─ skydive/                           操作任务、工具接口和并行控制设计
├─ hardware/
│  ├─ AGENTS.md · BUILD.md · wiring_diagram.svg   硬件约定、装配、Pi、接线
│  ├─ data/                              BOM、板件位置、电子件、电机走线
│  ├─ stl/                               42 种 STL / 3MF 和 manifest.json
│  │  ├─ print_plate/                    43 件、7 盘的 Bambu 工程
│  │  └─ steel/                          DXF、STEP 和钢件切割清单
│  └─ make_bambu_plates.py · check_audio.py
├─ frontend/
│  ├─ AGENTS.md · index.html · workbench.html · roadmap.html · 404.html
│  ├─ assets/ · fonts/                   网站交互、样式、字体
│  ├─ data/                              colors.json、roadmap.json
│  └─ models/                            microquack.glb、walk_cycle.json
├─ sim/
│  ├─ glb_to_mjcf.py                     装配模型 → MuJoCo
│  ├─ microquack.xml · scene.xml · meshes/   生成的机器人、平地和 15 份网格
│  ├─ scenes.py · run.py                 场景与站立、悬空步态预览
│  └─ play_policy.py · play_posture.py   行走与坐站、跌倒起身回放
├─ policy/
│  ├─ README.md · test_walk10d.py        训练说明与独立头控检查
│  ├─ microquack_env/                    任务、奖励、观测、电机顺序、头部采样
│  ├─ trained/                           5 份 ONNX 和 5 份配套规格
│  ├─ runs/ · assets/usd/ · .server_env   训练机生成，Git 忽略
│  └─ 五个兼容入口                        转到 agent/claude/ 的同名脚本
├─ runtime/find_imu_remap.py             Pi 上的 BNO055 轴向标定工具
├─ tools/                                site.py 和旧排版命令
├─ docs/                                 需求/ 和旧装配链接 BUILD.md
└─ .venv/ · _site/                        本地 Python 环境和静态站构建结果，Git 忽略
```

**模型来源**　[装配 GLB](../../frontend/models/microquack.glb) 经 [生成脚本](../../sim/glb_to_mjcf.py) 写出 MuJoCo 模型。仿真网格只用于仿真，打印看 [hardware/stl/](../../hardware/stl/)。训练由 Isaac Lab 加载机器人，导出的策略交给 MuJoCo 验证。外观、仿真和训练的坐标系、单位与关节顺序都要单独核对。

## 环境怎么搭

从仓库根目录选择需要的入口。以下命令供准备实验时使用。只测桌面助手和已有策略，准备第 2 项就够了。

| 环境 | 依赖和入口 | 可以测什么 |
| --- | --- | --- |
| 1 · 静态网站 | Python 标准库。`python tools/site.py serve`，打开 [8742](http://localhost:8742/) | 主页预录步态、3D 装配、物料、接线和路线图。由工具把硬件资源挂入站点 |
| 2 · 桌面仿真 | Python 3.12、桌面 OpenGL。`python -m pip install mujoco numpy onnxruntime zstandard pillow` 后用 `python agent/astra/serve.py` | [控制台](http://127.0.0.1:18743/#zh) 和 [仅头部](http://127.0.0.1:18743/head#zh) 共用同一只鸭子。平地、六色路标、Walk 和 Sit |
| 3 · 场景与策略 | 同一 MuJoCo 环境。`python sim/run.py --scene park`、`python sim/play_policy.py --scene park`、`python sim/play_posture.py --check` 分别用于不同测试 | 第一个看场景，第二个实际跑行走策略，第三个独立测坐站和跌倒起身。房间与公园选择尚未接进 Astra 网页 |
| 4 · 训练机 | 另用 NVIDIA 主机，在 Linux Bash 或 Windows Git Bash 执行 `bash agent/claude/setup_server.sh`。详见 [训练说明](../../policy/README.md) | Isaac Lab 3.0、Isaac Sim 6.2、并行训练与导出。网页实验不需要重新训练已有 14D 策略 |
| 5 · 真机 | [装配说明](../../hardware/BUILD.md) 和 [IMU 工具](../../runtime/find_imu_remap.py) | 现有软件只覆盖部分标定工作。整机实时控制、实体相机与语音仍待接入 |

Windows 本地已有 `.venv` 时，可把第 2、3 项的 `python` 换成 `.\.venv\Scripts\python.exe`。新电脑可先用 `py -3.12 -m venv .venv` 建环境。训练机的 Isaac Lab 有自己的环境。

平地和程序生成的公园随仓库提供。另有 120 个 iTHOR 房间，用 `python sim/scenes.py fetch` 下载约 2.1 GB，解压约 6 GB，默认放在 `~/.cache/microquack`，可用 `MICROQUACK_ASSETS` 指定目录。历史场景检查验证了站立。房间导航、避障、同一任务换房间后能否完成，要分别评测。

## 里程碑和判断标准

[路线图页](../../frontend/roadmap.html) 由网站服务加载，阶段和每一步的状态以 [数据](../../frontend/data/roadmap.json) 为准。下图按实际依赖排布，扫描、装配和控制台实验可以并行。

```mermaid
flowchart LR
  build["造鸭子<br/>实物独立站走"] --> deploy["回到真实房间<br/>连续三次完成"]
  scan["D455 扫描<br/>三处误差 ≤ 2 cm"] --> real["重建房间<br/>可碰撞且尺寸一致"] --> world["训练场<br/>随机训练与固定评测"]
  world --> train["对比策略<br/>同一组回合与指标"]
  variants["鸭子变体<br/>两套仿真均能站立"] --> train
  train --> agent["指令到技能<br/>检查桌面、汇报、回家"] --> deploy
```

**首个整机目标**　从标记起点出发，到达房间里五个指定位置，绕过挪动的椅子，返回起点。对比成功率、碰撞、每十分钟跌倒次数、成功耗时和仿真与真机的差距。

**最近可独立做的实验**　沿用平地六色路标，把同一任务交给桌面助手和模型工具调用，记录动作和画面。先用现有 Walk 和 Sit 做单通道基线，再评测独立头控、语音和身体动作的交接。详见[分阶段验收](../skydive/README.md#分阶段验收)。
