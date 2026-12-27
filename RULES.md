# 项目规则：给本项目的 Agent 和用户看

## 项目一句话

Microquack 是一只用 14 个 STS3215 舵机的小型双足鸭子机器人：仓库里有打印件、装配与接线网站、MuJoCo 仿真和 Isaac Lab 训练环境，当前优先让用户直接和 Skydive 对话，由它看画面、控制鸭子并汇报结果。

## 两个方向

- 方向一 · real2sim2real：用 D455 扫描房间，在 MuJoCo 重建、训练和评测导航，再回到真房间验证。分步进度见 [路线图](frontend/data/roadmap.json)。
- 方向二 · [Skydive 对话控制](agent/skydive/README.md)（当前优先）：先在 Astra 里用现有 PPO 策略 Walk 和 Sit，后续评估 SuperMimic。真机接入要等装配和标定，仿真对话实验无需扫描房间。

## 用户是谁

项目作者本人：自己打印、装配、训练这只鸭子，懂机器人、强化学习和前端。网站也给想复刻的人看装配和接线。

## 构建与测试

都在仓库根目录跑，训练除外。

| 做什么 | 命令 |
| --- | --- |
| 看网站 | `python tools/site.py serve`，打开 `http://localhost:8742/`（主页）、`/workbench.html` 和 `/roadmap.html` |
| 检查网站能否发布 | `python tools/site.py build`：拼出 `_site/`，有坏链接或大小写不符就报错 |
| 检查仿真 | `pip install mujoco`，`python sim/run.py --check` |
| 从网站模型重新生成仿真 | `pip install trimesh numpy scipy pygltflib mujoco fast_simplification`，`python sim/glb_to_mjcf.py` |
| 重建打印排版 | `python hardware/make_bambu_plates.py`（需要 Bambu Studio 和 numpy） |
| 检查训练环境 | 在 GPU 服务器上 `cd policy`，`./run.sh smoke_test.py --video` |

## 文档地图

| 放什么 | 在哪 | 怎么写 |
| --- | --- | --- |
| 给用户看的说明 | `README.md` | 是什么、怎么打印、怎么跑网站和仿真 |
| 硬件目录和网站路径约定 | `hardware/AGENTS.md` | 实物源文件、单位、发布路径和旧命令 |
| 装配、电源、接线和 Pi 设置 | `hardware/BUILD.md` | 照着能装起来的步骤和尺寸 |
| 装配旧链接 | `docs/BUILD.md` | 仅指向硬件目录里的现行说明 |
| 接线图 | `hardware/wiring_diagram.svg` | 线缆两端的接线端子 |
| 电子件布局与走线 | `hardware/data/` | 板件坐标、接线和电机走线 |
| Agent 分工 | `agent/AGENTS.md` | 上下文位置、共享目录和兼容入口 |
| 新 Agent 接手 | `agent/context/README.md` | 仓库树、搭建顺序、任务分工和里程碑来源 |
| 项目技能来源 | `agent/skills.json` | 工具版本、技能清单和可选客户端能力 |
| Claude 训练入口 | `agent/claude/README.md` | 训练准备、环境、队列、产物与交接 |
| Skydive 与多模型实验 | `agent/skydive/README.md` | 区分现有网页操作和拟议的工具调用、并行动作与验收场景 |
| Astra 仿真控制台和模仿学习 | `agent/astra/README.md` | 当前操作、复现实验和验收条件 |
| 训练说明 | `policy/README.md` | 服务器要求、命令、观测和动作布局 |
| 钢件切割清单 | `hardware/stl/steel/README.md` | 零件、厚度、数量 |
| 产品现在的样子 | `docs/需求/<功能>.md` | 见 `docs/需求/AGENTS.md` |
| 还没实现的设计 | `docs/设计/<主题>.md` | 要做成什么样、为什么、怎样算通过，写明哪些等用户决定。做好后把结果写进需求文件 |
| real2sim2real 每一步的进度 | `frontend/data/roadmap.json` | 改步骤的 `status` 和 `updated`，路线图页据此计数 |
| 物料清单 | `hardware/data/bom.json` | 电子件和五金，打印件和钢件从 `hardware/stl/manifest.json` 计数 |
| 整体进度 | `STATUS.md` | 只写走到哪、下一步、卡在哪；对话验收看 Skydive 文档，导航分步进度看 `roadmap.json` |
| 网站代码的做法 | `frontend/AGENTS.md` | 这个目录的约定和踩过的坑 |
| 网站设计用的产品背景 | `PRODUCT.md` | 用户、定位、语气和能做的承诺；impeccable 设计时读它 |

## 审核分级

| 级别 | 通用定义 | 本项目的例子 | 阻塞吗 |
| --- | --- | --- | --- |
| P0 | 会造成查不出来的错误：不报错、测试照样过，结果却是错的，等发现时已造成损失（如数据被悄悄覆盖、算错不提示、密钥泄露）。 | 改了电机顺序或动作缩放，`policy/README.md` 和导出的 `*_spec.json` 没跟上：仿真照样训练，上机后指令发到错的舵机；`hardware/stl/manifest.json` 漏了零件，排版照样生成，打印少一件；服务器地址或密钥进了仓库。 | 阻塞，马上修。 |
| P1 | 会造成明显的错误：用户在入口上一用就发现（崩溃、按钮没反应、页面打不开）。 | 网站 3D 模型加载不出来、标签页切换没反应；`roadmap.json` 写坏，路线图页打不开；`python sim/run.py --check` 报 FAIL；`smoke_test.py` 崩溃。 | 阻塞，这一轮修完。 |
| P2 | 现在没错，但会带来代价：不管它迟早有人多花功夫，或慢慢变成 P0/P1（重复逻辑、“不能坏”缺测试、性能隐患）。 | 改了网站模型却没重新生成 `sim/`；README 和 `policy/README.md` 的命令对不上；改了 CSS 或 JS 没改 `?v=`，浏览器还用旧缓存。 | 不阻塞。 |
| P3 | 只是可以更好，永远不改也没后果（命名、写法偏好）。 | 样式写法、变量命名、文案措辞。 | 不阻塞。 |

不改，会不会有一天出问题或让人多花功夫？会就是 P2。

## 汇报格式

先说结论，在对话里讲清楚，不只给文件路径。

## 红线

- 绝不手改 `sim/microquack.xml`、`sim/scene.xml` 和 `sim/meshes/`：它们由 `sim/glb_to_mjcf.py` 生成，E5 零件先按 `hardware/experimental/E5/README.md` 写进 `frontend/models/microquack-e5.glb`，再重新生成。
- 改 `hardware/stl/` 里的打印件之前，必须同步改 `hardware/stl/manifest.json`，改完重跑 `hardware/make_bambu_plates.py`。脚本会在排版和清单对不上时报错退出。
- 改策略的观测、动作、电机顺序或缩放之前，必须同步改 `policy/README.md` 里的表和导出的 `*_spec.json`：机器人运行时照这些数执行。
- 绝不把服务器地址、密钥和 `policy/.server_env` 写进仓库。

## 不需要描述

- `frontend/assets/viewer.js`：压缩后的打包文件，仓库里没有源码。
- `frontend/models/`、`frontend/fonts/`：模型、步态数据和字体文件。
- `sim/meshes/`、`sim/microquack.xml`、`sim/scene.xml`：生成文件。
- `hardware/stl/`：打印和切割文件。
- `policy/trained/`：导出的策略，五个任务各留最好的一个。
- `policy/runs/`、`policy/assets/usd/`：训练服务器上生成，git 忽略。
- `_site/`：`tools/site.py build` 生成，git 忽略。
