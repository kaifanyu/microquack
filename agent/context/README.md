# Microquack · 新 Agent 从这里开始

先判断你要改的是鸭子的身体、一个运动策略、实验环境，还是给鸭子发指令的上层。它们各有入口。E5 是当前硬件版本，还没打印、没装机；仿真已换成 E5 零件，现有策略没有重新训练，当前能直接操作的是 MuJoCo 里的鸭子。

## 现在的硬件和软件

**硬件是 E5，还没打印、没装机。** 尺寸和质量都来自模型、规格书或切片。实测值要改 `sim/glb_to_mjcf.py` 再重新生成。

| 部分 | 现在是什么 | 细节 |
| --- | --- | --- |
| 关节 | 14 个 STS3215 总线舵机。右腿 10–14，左腿 20–24，脖子和头 30–33。策略里的电机顺序是左腿、头颈、右腿，和舵机 ID 不同 | [电机顺序](../../policy/README.md#observation-and-action)、[舵机走线](../../hardware/data/motor_routes.json) |
| 主控 | 头里的 Raspberry Pi Zero 2 W，经 Waveshare 总线舵机转接板（UART）带舵机 | [Pi 设置](../../hardware/BUILD.md#pi-setup-for-the-bus-adapter-and-imu) |
| 姿态 | 躯干上的 BNO055，I2C。头上没有 IMU，脚底没有开关 | [IMU 安装](../../hardware/BUILD.md#imu-mounting) |
| 供电 | 2 节 18650（满电 8.4 V）、2S BMS、三个 WAGO、一个滑动开关。舵机直接用电池电压，UBEC 出 5 V 给 Pi、嘴和功放 | [接线](../../hardware/BUILD.md#wiring) |
| 头部外设 | Camera Module 2（倒装，画面转 180°）、SG92R 嘴部舵机（GPIO13）、MAX98357A 功放和 8 Ω 1 W 喇叭。没有麦克风 | [相机](../../hardware/BUILD.md#camera)、[音频](../../hardware/BUILD.md#head-audio) |
| 质量 | 整机约 1.67 kg，头约 378 g，都是估算。头部再加东西建议不超过 60 g | [仿真](../../docs/需求/仿真.md) |
| 打印 | 46 件、7 盘。先打三盘试打件，结果还没有 | [打印](../../hardware/BUILD.md#print-files)、[试打](../../hardware/BUILD.md#test-prints) |

| 软件 | 能用吗 | 细节 |
| --- | --- | --- |
| MuJoCo 模型 | 能用，已是 E5。不检查脖子碰 UBEC 托盘，嘴固定不动 | [仿真](../../docs/需求/仿真.md) |
| 五个策略 | 能在仿真里跑，但在旧的 V5 模型上练成，要全部重练。在 E5 上 Walk 站稳后右移和后退走不动 | [训练](../../docs/需求/训练.md) |
| Walk10D | 训练代码写好了，没有权重 | [训练说明](../../policy/README.md#walk10d-with-independent-head-control) |
| 训练 | Isaac Lab 3.0，要另一台 NVIDIA 电脑。开训前还有代码要改 | [训练准备](../claude/README.md#训练准备) |
| Astra 网页 | 能用。Walk、Sit、转头，两种视角 | [Astra](../astra/README.md) |
| 真机控制、摔倒自动起身、语音、麦克风 | 没有代码，只有设计 | [设计文档](../../docs/设计/软件策略和语音.md) |

**不能忽略的限制**　脖子后仰约 44° 会碰 UBEC 托盘，Sit 和 GetUp 都会超过，重练通过前不上真机。舵机力矩仿真里按 3.23 N·m，规格书约 1.91。全部电流都经过滑动开关，额定值还没核对。

## 先找负责人和事实来源

1. 读根目录的 [RULES.md](../../RULES.md)和 [STATUS.md](../../STATUS.md)，再读 [agent/AGENTS.md](../AGENTS.md) 和要改的分区规则。先检查 Git 工作区，保留已有改动。
2. 按任务选下面一份上下文。目录名表示维护范围。仓库里没有常驻的 Claude 或 Skydive 服务自动分发任务。训练器也不调用 Claude API。
3. 对照[需求](../../docs/需求/)查现在的行为，按 [roadmap.json](../../frontend/data/roadmap.json) 查项目进度。

| 工作 | 入口 | 交给下一环的内容 |
| --- | --- | --- |
| 在 Isaac Lab 训练和导出 | [Claude](../claude/README.md)，先看[训练准备](../claude/README.md#训练准备) | 同一次训练的 ONNX、规格和评估记录 |
| 在 MuJoCo 回放，检查起步、视角、动作切换 | [Astra](../astra/README.md) | 可操作的本地网页、测试任务和判定结果 |
| 操作网页，设计多模型对照实验 | [Skydive](../skydive/README.md) | 任务、可见信息、可用动作、通过条件。工具接口和实时语音是下一阶段设计 |
| 复核实体装配与传感器 | [硬件](../../hardware/BUILD.md) | 实测尺寸、质量、轴向、限位，交给模型生成和训练 |

## 仓库结构

```text
microquack/
├─ README.md · PRODUCT.md                 使用说明和网站定位
├─ RULES.md · STATUS.md                     项目规则与进度
├─ .github/workflows/pages.yml           推送 main 后构建、发布静态站
├─ .gitattributes · .gitignore           脚本换行、模型和本地文件约定
├─ agent/
│  ├─ AGENTS.md · context/README.md      分工和接手入口
│  ├─ setup.py · skills.json             工程技能安装与版本清单
│  ├─ claude/                            PPO、安装、启动、冒烟测试、队列和导出
│  ├─ astra/                             serve.py、duck.py、index.html、起步与控制台测试
│  └─ skydive/                           操作任务、工具接口和并行控制设计
├─ hardware/
│  ├─ AGENTS.md · BUILD.md · wiring_diagram.svg   硬件约定、装配、Pi、接线
│  ├─ data/                              BOM、板件位置、电子件、电机走线
│  ├─ stl/                               45 种 STL / 3MF 和 manifest.json
│  │  ├─ print_plate/                    46 件、7 盘的 Bambu 工程
│  │  └─ steel/                          DXF、STEP 和钢件切割清单
│  └─ make_bambu_plates.py
├─ frontend/
│  ├─ AGENTS.md · index.html · workbench.html · roadmap.html · 404.html
│  ├─ assets/ · fonts/                   网站交互、样式、字体
│  ├─ data/                              colors.json、roadmap.json
│  └─ models/                            microquack.glb（V5，E5 脚本的输入）、microquack-e5.glb（E5，网站显示和仿真来源）、walk_cycle.json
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
├─ docs/                                 需求/（现在的行为）、设计/（还没实现）和旧装配链接 BUILD.md
└─ .venv/ · _site/                        本地 Python 环境和静态站构建结果，Git 忽略
```

**模型来源**　[E5 装配 GLB](../../frontend/models/microquack-e5.glb) 经 [生成脚本](../../sim/glb_to_mjcf.py) 写出 MuJoCo 模型。仿真网格只用于仿真，打印看 [hardware/stl/](../../hardware/stl/)。训练由 Isaac Lab 加载机器人，导出的策略交给 MuJoCo 验证。外观、仿真和训练的坐标系、单位与关节顺序都要单独核对。

## 环境怎么搭

从仓库根目录选择需要的入口。以下命令供准备实验时使用。只测桌面助手和已有策略，准备第 2 项就够了。

| 环境 | 依赖和入口 | 可以测什么 |
| --- | --- | --- |
| 1 · 静态网站 | Python 标准库。`python tools/site.py serve`，打开 [8742](http://localhost:8742/) | 主页预录步态、3D 装配、物料、接线和路线图。由工具把硬件资源挂入站点 |
| 2 · 桌面仿真 | Python 3.12、桌面 OpenGL。`python -m pip install mujoco numpy onnxruntime zstandard pillow` 后用 `python agent/astra/serve.py` | [控制台](http://127.0.0.1:18743/#zh) 和 [仅头部](http://127.0.0.1:18743/head#zh) 共用同一只鸭子。六色平地、公园、Walk 和 Sit |
| 3 · 场景与策略 | 同一 MuJoCo 环境。`python sim/run.py --scene park`、`python sim/play_policy.py --scene park`、`python sim/play_posture.py --check` 分别用于不同测试 | 第一个看场景，第二个实际跑行走策略，第三个独立测坐站和跌倒起身。iTHOR 房间尚未接进 Astra 网页 |
| 4 · 训练机 | 另用 NVIDIA 主机，在 Linux Bash 或 Windows Git Bash 执行 `bash agent/claude/setup_server.sh`。详见 [训练说明](../../policy/README.md) | Isaac Lab 3.0、Isaac Sim 6.2、并行训练与导出。网页实验不需要重新训练已有 14D 策略 |
| 5 · 真机 | [装配说明](../../hardware/BUILD.md) 和 [IMU 工具](../../runtime/find_imu_remap.py) | 现有软件只覆盖部分标定工作。整机实时控制、实体相机与语音仍待接入 |

Windows 本地已有 `.venv` 时，可把第 2、3 项的 `python` 换成 `.\.venv\Scripts\python.exe`。新电脑可先用 `py -3.12 -m venv .venv` 建环境。训练机的 Isaac Lab 有自己的环境。

平地和程序生成的公园随仓库提供。另有 120 个 iTHOR 房间，用 `python sim/scenes.py fetch` 下载约 2.1 GB，解压约 6 GB，默认放在 `~/.cache/microquack`，可用 `MICROQUACK_ASSETS` 指定目录。历史场景检查验证了站立。房间导航、避障、同一任务换房间后能否完成，要分别评测。

## 两条路线与验收

### 方向二 · Skydive 对话控制（当前优先）

用户直接与 Skydive 对话 → Skydive 看 Astra 画面并选择动作 → 本机 PPO 策略执行 → Skydive 根据反馈继续、停下或回答。先用环境 2 和已有 Walk、Sit，按[首轮验收](../skydive/README.md#首轮验收)测找色、改口和停止。无需 D455、训练机或真机。后续可以用相同任务评测 [SuperMimic](../astra/README.md#移植-supermimic)，目前尚无鸭子版模型。

### 方向一 · real2sim2real

[路线图页](../../frontend/roadmap.html) 由网站服务加载，阶段和每一步的状态以 [数据](../../frontend/data/roadmap.json) 为准。下图和页面步数只覆盖房间导航路线，包含两条路线共用的装配和训练。

```mermaid
flowchart LR
  build["造鸭子<br/>实物独立站走"] --> deploy["回到真实房间<br/>连续三次完成"]
  scan["D455 扫描<br/>三处误差 ≤ 2 cm"] --> real["重建房间<br/>可碰撞且尺寸一致"] --> world["训练场<br/>随机训练与固定评测"]
  world --> train["对比策略<br/>同一组回合与指标"]
  variants["鸭子变体<br/>两套仿真均能站立"] --> train
  train --> agent["指令到技能<br/>检查桌面、汇报、回家"] --> deploy
```

**导航验收目标**　从标记起点出发，到达房间里五个指定位置，绕过挪动的椅子，返回起点。对比成功率、碰撞、每十分钟跌倒次数、成功耗时和仿真与真机的差距。

两条路线后续可以合并测试，例如让 Skydive 在重建房间中指挥鸭子完成导航任务。
