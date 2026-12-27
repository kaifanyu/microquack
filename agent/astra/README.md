# Microquack 的动作训练和 Skydive 接入

这个目录维护本地 MuJoCo 控制台、动作交接和起步测试。先看[仓库与环境](../context/README.md)。训练入口见 [Claude](../claude/README.md)，桌面操作和模型接口的分工见 [Skydive 实验方案](../skydive/README.md)。

当前优先支持 [Skydive 对话控制](../skydive/README.md#首轮验收)。用六色平地和现有 PPO 策略 Walk、Sit 即可开始。D455 房间重建属于独立的 real2sim2real 路线。

默认的 Walk 控制全身。要边走边转头，先核对 [Walk10D](#walk10d) 的输入、输出和训练步骤。两种模式共用一个网页。

## Astra V1

两页都能切换六色平地与公园。切换会丢弃未执行动作、回到起点并影响所有窗口。只有平地可以换一局和按颜色判定。公园的花与蘑菇是无碰撞的视觉目标，地面、树干、长椅和石头有碰撞。Walk 在坡地可能摔倒。先试「向左看」「看前方」「小步前进」。任务栏只给人和读屏助手看，动作框才会发指令。

外部画面支持拖动环绕、滚轮缩放和跟随、侧面、俯视预设。调试镜头以鸭子为中心，多个页面共享角度。头部相机只能随头运动。做视觉实验只开 /head。可以对桌面助手说「先数眼前的红蘑菇，向左看，描述花的颜色，再看前方」。每次等状态变成已结束再观察。

### 本机接口

- GET `/capabilities` 返回后端、场景、控制频率、独立头控和可选动作。目前只有 sim。
- POST `/command` 每次发送一个 JSON 对象。工具适配层可以从动作列表选 `{"action":"小步前进"}`。保留 `{"text":"前进两秒，再坐下"}` 和 Walk10D 的 head。收到 accepted 和 action_id 后轮询 GET `/eyes`，等待同一编号的 phase 变为 finished 或 failed。编号被后续请求替换时不要重发旧动作。编号只在服务进程内有效，表示最新请求，不能按编号查询历史。结束只表示控制周期结束，实际移动仍要复看画面。
- `/eyes` 的 jpeg 是 Base64 JPEG。frame_id 是状态版本，sim_time 是仿真秒数，复位会归零。不要向盲测模型提供调试路由。严格盲测还要移除平地评分 result。
- 调试请求 `{"scene":"park"}`、`{"scene":"flat"}` 或 `{"orbit":[46,-22,1.02]}`。环绕参数依次为相对方位角、仰角和距离，单位为度、度、米。调镜头不会开启动作。
- Simulation.command、observe 和 capabilities 负责仿真指令与状态。将来接真机时还要提供带时间戳的相机采集、本地控制和失联停稳。不要将现有仿真服务暴露到局域网。

## 试一次语音控制

在仓库根目录运行，使用 Python 3.12 和支持桌面 OpenGL 的环境。

```sh
python -m pip install mujoco numpy onnxruntime zstandard pillow
python agent/astra/serve.py
```

打开[本地控制台](http://127.0.0.1:18743/)。如果端口被占用，加 `--port 0`，打开终端打印的网址。服务和浏览器在同一台电脑上运行。

右上角的「中文」和「English」可以随时切换，不会复位或中断当前动作。浏览器会记住选择。也可以直接打开[英文控制台](http://127.0.0.1:18743/#en)或[英文仅头部测试](http://127.0.0.1:18743/head#en)。把链接末尾改成 `#zh` 就能直接打开中文版。

两种界面都能输入中英文动作。例如 `Walk forward for two seconds, then sit down` 和「前进两秒，再坐下」效果相同。英文指令用逗号、`then` 或 `and` 连接。网页会先翻译英文动作，再把整句交给仿真检查。

在 Windows 或 Mac 上打开 ChatGPT 桌面应用，点击侧栏底部的 Skydive，按提示完成设置。先把控制台放在前台，打字试一次。要用语音时，允许 Skydive 使用电脑麦克风。找不到入口时，按[官方设置说明](https://help.openai.com/en/articles/20001745-using-skydive-on-mac-and-windows)核对账号权限并更新应用。

### 第一轮，两个视角找颜色

[双视角](http://127.0.0.1:18743/)同时显示同一时刻的外部画面和头部镜头。场内红、橙、黄、绿、蓝、紫各有一个路标。告诉 Skydive 想找的颜色，让它自己看画面、操作按钮。第一轮可以这样说。

> 帮我控制 Microquack 走到紫色路标前，正对它坐下。先看清路标，找不到就转身。每次走完看一下两幅画面。快到时用微调，坐稳后读出页面的判定。如果坐错了，站起来再试。

控制台的动作指令框只收动作，例如“前进两秒，再坐下”。找什么颜色、往哪里走由操作页面的人或 Skydive 决定。程序在坐稳后才比较躯干与路标的水平距离和朝向。相距 30–65 厘米、正面与目标方向相差不超过 20° 时，页面会显示“已坐在紫色目标前”这样的结果。核对显示的颜色和你要求的颜色。路标没有碰撞，走过头后要转身重新找。

### 第二轮，只用头部相机

切到[仅头部测试](http://127.0.0.1:18743/head)，把其他显示仿真的窗口收起来。这页只取头部图像和动作状态，隐藏外部画面、位置、角度和视角切换。两个网页共用一只鸭子。点“换一局”回到起点并打乱所有颜色。“复位”只让鸭子回到起点，可以在相同布局下重试。

> 只看当前页的头部相机，找到绿色路标，走过去并正对它坐下。不要离开这页或换局。一次执行一个动作，停稳再看。看不到目标时转动身体搜索。对准后再前进，接近时用小步前进。坐下后告诉我页面显示的颜色。

| 操作 | 鸭子的反应 |
| --- | --- |
| 前进、后退、左移、右移 | 默认两秒。站稳后后退可能走不动。 |
| 左转、右转 | 默认一秒，约转 45°。 |
| 微左转、微右转、小步前进 | 转 0.3 秒或走 0.5 秒。从静止起步约转 7–11° 或走 8 厘米。 |
| 向左看、看前方、向右看 | 默认 Walk 先站稳再转头，起步前回正。Walk10D 可以在行走中改变头部目标。 |
| 坐下、站起 | 坐下时躯干还会向前移约 8 厘米。坐着发出移动指令会自动站起。 |
| 停止或 Esc | 取消后续动作。坐下、站起途中会先完成当前姿势。 |

动作框可以组合最多四段，普通移动能指定一到五秒。要中断已发出的动作，请点控制台的“停止”。结束 [Skydive](https://openai.com/index/meet-skydive/) 会话不会撤回已经交给仿真的指令。控制台没有连接真机、调用云端接口或读取照片。

## Walk10D

这条实验路径需要单独训练。仓库里原有五个 14 维策略继续保留。先看 [训练、检查点和导出步骤](../../policy/README.md#walk10d-with-independent-head-control)。Walk10D 和 Walk 都接收 51 个数，最后 14 个数含义不同，加载时还要核对关节顺序、任务名和 ONNX 输出维度。

| 核对位置 | 预期结果 |
| --- | --- |
| [训练环境](../../policy/microquack_env/env.py) | 输入包含 14 个关节的反馈、上一帧 10 个腿部动作和当前 4 个头颈目标。只有腿部由 PPO 决定。 |
| [导出规格](../../policy/microquack_env/motors.py) | `action_joint_names` 是左右腿各五个关节，`head_joint_names` 是颈俯仰、头俯仰、偏航、侧倾。 |
| [MuJoCo 播放器](../../sim/play_policy.py) | 每 20 毫秒根据名字把腿和头颈目标填回 14 个电机位置。头颈目标每步最多变化 0.032 弧度。 |
| [网页调度](duck.py) | 单独修改头部时保留当前行走速度、剩余时间和队列。坐下前停稳、回正，再把全身交给原来的 Sit。 |

有权重后，从根目录运行以下命令。把路径中的日期换成训练输出的目录名，旁边保留同名的 `_spec.json`。

```sh
python agent/astra/serve.py --walk10d "policy/runs/Microquack-Walk10D-v0_<date>/model_1500.onnx"
```

转头区显示 **Walk 10D** 才能独立控制。默认启动的 **Walk 14D** 仍使用原来的转头流程。两个入口都能看到头颈指令的目标角度，只有普通控制台能看到实际偏转和位置。

给 Skydive 的检查任务可以这样说。

> 在动作框输入“前进五秒，再左转一秒”。开始走后马上点“向左看”，再点“向右看”。确认前进倒计时没有重启，鸭子在五秒结束后仍然执行左转。

- 同时起步和转头可以输入“前进五秒，同时向左看”或 `Forward 5s while looking left`。用“再”或 `then` 仍按顺序执行。
- 行走中单独输入“抬头”“低头”“向左看”“向右看”，只改变对应的轴。“看前方”让四轴回正。“头颈目标角度”里的滑块可分别调节四轴。转头后目标保持到下次改动。
- 本机接口 `POST /command` 接收 JSON。先发 `{"text":"前进五秒"}`，再发 `{"head":{"head_yaw":25,"head_pitch":-10}}`。头部角度以站姿为零点，单位为度。颈部 `neck_pitch`、俯仰 `head_pitch`、偏航 `head_yaw`、侧倾 `head_roll` 的范围分别是 ±10、±15、±35、±12。超出范围会拒绝整条指令。
- 停止清空行走队列，头部保持当前控制目标。复位恢复站姿。坐下、已坐下、站起和坐下前回正期间，单独的头控请求会被拒绝。站起后可继续控制。

## 现有策略能做到什么

[Claude 的 PPO](../claude/claude_policy.py) 在 [Isaac Lab 任务](../../policy/microquack_env/)里直接试动作。Walk 从随机权重学，Rough 和 Run 分别从 Walk 检查点继续。Sit 和 GetUp 先模仿搜索出的动作，再用 PPO 学受扰后的反应。现有导出规格都是 50 Hz、51 输入、14 输出，行走三个任务的动作缩放为 0.25，姿态两个任务为 0.5。Sit 的指令表示坐或站，GetUp 的指令包含起身进度和倒地方向。切换策略时要同时切换指令含义、动作缩放和时钟，清理上一段动作的状态。

[控制台](serve.py) 默认读取 [Walk.onnx](../../policy/trained/Walk.onnx)、[Sit.onnx](../../policy/trained/Sit.onnx) 和各自的规格，使用 [Policy.act](../../sim/play_policy.py)。Walk 同时输出两腿十个关节、颈俯仰和头部三个关节的目标。默认模式只在站稳后转头，起步前先回正。输入“前进两秒，再坐下”，鸭子会先停稳再交给 Sit。坐着点“前进”会先站起。坐下或站起途中点“停止”，鸭子会完成当前坐站动作，取消后续动作。

### 一条会被常规回放漏掉的指令

从根目录运行。第二条命令也能传单个新策略的 ONNX 路径或导出目录。加入观测历史或改变动作布局后，需要先适配播放器。

```sh
python sim/play_policy.py policy/trained/Walk.onnx --check
python agent/astra/starts.py
```

常规回放里，Walk 从前行切到 −0.10 m/s 时能走出约 −0.09 m/s。单独测起步时，在 MuJoCo 平地重置到同一站姿，分别静置 2 到 4 秒，均匀取 24 个时长。每次发两秒指令，最后一秒的平均速度同向且达到目标的一半，全程没摔才算成功。下表是现有策略在 E5 模型上的结果，括号里是这 24 次的速度中位数。这里只改变静置时间，不能据此推算真机成功率。

| 指令 | Walk | Rough |
|---|---:|---:|
| 前进 0.20 m/s | 24/24（0.198） | 24/24（0.230） |
| 后退 −0.10 m/s | 0/24（约 0） | 0/24（约 0） |
| 左移 0.10 m/s | 24/24（0.095） | 0/24（约 0） |
| 右移 −0.10 m/s | 2/24（约 0） | 0/24（约 0） |
| 左转 0.80 rad/s | 24/24（0.869） | 0/24（约 0） |
| 右转 −0.80 rad/s | 24/24（−0.844） | 0/24（−0.002） |

288 次都没有摔倒。右移在旧的 V5 模型上是 23/24 到 24/24，换成 E5 后才走不动。[线速度奖励](../../policy/microquack_env/env.py)是 `exp(−误差² / 0.05)`。要求走 0.10 m/s 时，保持静止也能拿到这项满分的 81.9%。抬脚还要付出动作变化、打滑等代价。这解释了为什么值得先做奖励对照实验。Rough 转向失败还需单独检查角速度奖励和静止到运动的采样比例。

## 哪些模型值得试

按对这只鸭子的用途排序。项目和代码查看日期为 2026 年 12 月 19 日。论文里的 G1、A3、数据集、硬件和成功标准不同，训练用时只作各自实验的背景。

| 优先级和方法 | 适合解决的问题 | 实现和迁移成本 |
|---|---|---|
| 先跑鸭子自己的参考步态 + PPO | [Open Duck Playground](https://github.com/apirrone/Open_Duck_Playground) 已有摇杆指令和模仿奖励。[Placo 生成器](https://github.com/apirrone/Open_Duck_reference_motion_generator)提供参数化步态思路。[AWD](https://github.com/rimim/AWD) 在 Open Duck 上把速度任务和 AMP 风格奖励结合，能学一类步态，无须每步跟固定帧。 | 成本最低。先复用现有 Isaac Lab 和导出器，只在训练期计算参考奖励。AWD 是 2025 年的 Isaac Gym 路线，采用 [NVIDIA License](https://github.com/rimim/AWD/blob/main/LICENSE.txt)。前两个项目未见明确的仓库许可，用作设计参考。 |
| 后续候选方案 [SuperMimic](https://arxiv.org/abs/2610.28480) | 想让走、跑、停、转头、坐下和恢复共享身体动力学时优先。动作编码器和速度编码器共享动作解码器。论文第 4.5 节的 672 组速度阶跃里，直接用速度奖励训练的编码器有 650 组稳态误差更低。 | [官方实现](https://github.com/HybridRobotics/supermimic)与 [mjlab_research](https://github.com/HybridRobotics/mjlab_research) 都为 Apache-2.0。12 月仍有更新。开箱任务是 G1 平地的广义坐标版和最大坐标版。论文单 H100 三小时是其基准结果，鸭子的训练时间要重测。 |
| 先验证一张消费卡能否快速迭代，选 [BlinkMimic](https://arxiv.org/abs/2611.16422) | 对部署条件下反复失败的片段增加起点采样。可借来反复练刚站稳、换脚和刚起身的时刻。论文用一张 RTX 4090 训练 G1 跟踪 40 条 LAFAN1 片段，连续三次检查达到回报阈值且无失败约 3.4 分钟。 | [研究代码](https://github.com/fuyichen0725/blinkmimic)为 MIT，PyTorch 路线。要换骨架、接触体、动作库和评估器。先借采样办法，减少整套重写。 |
| 专攻 Rough，用 [XSoma](https://github.com/nico-bohlinger/xsoma) 对照 [XMimic](https://github.com/nico-bohlinger/xmimic) | [同一篇论文](https://arxiv.org/abs/2611.20452)里，XMimic 做动作跟踪，XSoma 做崎岖地面速度控制。后者只学身体动力学，脚下高度直接查询地形，和 Rough 更接近。 | 两套代码均为 MIT，12 月可见 v3，使用 JAX 和 MuJoCo Warp。需另建训练环境。仓库的秒级基准依赖 H100 和特定评估任务。 |
| 做精确动作跟踪的对照，用 [BeyondMimic](https://arxiv.org/abs/2508.08241) | 把坐下、站起或一段转身先练成一个可跟踪的动作。对照组能区分收益来自动作数据还是世界模型。 | [旧仓库](https://github.com/HybridRobotics/whole_body_tracking)为 MIT，已停止维护，跟踪实现迁到 [mjlab](https://github.com/mujocolab/mjlab)（Apache-2.0）。跟踪代码只覆盖论文的一部分。 |

三项近期工作更适合后续的具体问题。

- [DynaMimic](https://arxiv.org/abs/2611.32944) 预测接触力与力矩及残余广义力，再用动力学方程求下一状态。若普通模型在换脚、头撑地、翻身时误差集中，优先比较这条路线。先测舵机和脚底参数，否则物理部分也会带入误差。
- [SuperSafe](https://arxiv.org/abs/2612.22962) 在可微世界模型上优化安全约束和跟踪质量。鸭子最值得先量化的是起身时的头部撞击、关节限位和站稳后抖动。论文的安全结果不能直接转移到这套舵机上。
- [Super Visual Mimic](https://arxiv.org/abs/2612.23596) 把地形信息加入世界模型，让有仿真特权信息的跟踪策略和读深度图的视觉策略共用动作解码器。适合看台阶、选落脚点。论文展示的是跨仿真器迁移。头部 M12 镜头没有给出深度输入，见人打招呼另走人脸识别。

## 具体怎么训练

### 先在现有环境隔离两个变量

1. **保留基线。** 从 `policy/` 按[现有命令](../../policy/README.md)训练，保留 `.pt`、归一化参数和导出规格。仓库只随附推理模型。只有 ONNX 时可以生成示范，不能把它交给 `--init` 当训练检查点。所有新实验留在独立运行目录。
2. **只改起步。** 在新任务配置里单列连续静置 2–4 秒再给非零指令的回合，六个方向均衡。先比较现有 0.05 和小速度段 0.01 两种分母。后者在误差 0.10 m/s 时给静止的分值降至约 37%。保留零指令站立、脚滑和限位项。再单独比较按有符号的速度进度奖励起步效果。训练和评估都包含转向。
3. **再加动作示范。** 用同样的速度采样和种子做第三组，只增加模仿奖励。先按支撑脚和步态相位匹配，奖励躯干朝向、相对脚位、关节角速度和触地时序，惩罚支撑脚滑动。Rough 的脚底朝向参考局部地形法线。先让训练环境读取示范，保持现有 51 维部署输入。若需要严格跟随指定时间点，再给独立的跟踪策略加入相位或未来参考帧。
4. **比较而后合并。** 每组建议三个种子。先用 `starts.py` 看每轴的起步、反向、稳态误差，再跑连续变向、停止距离、脚滑、头部角速度和摔倒率。保留成功起步的同时，对比同速正侧面视频里的步宽、换脚和头部晃动。建议每个方向至少 23/24、零指令能站住，再进公园、随机摩擦和推扰试验。原有 Sit、GetUp 单独保留，直到新策略在同一批随机摔倒和站起交接中达到基线。

### 准备这只鸭子的动作数据

- [网站步态](../../frontend/models/walk_cycle.json)是 50 Hz、2.84 秒的一个周期，根部前进漂移已去掉。按 `tracks[].joint` 重排，先修正站姿和脚底，不能从原地循环推回真实世界位移。鸭子没有独立踝滚转，旧动作双髋外滚约 5° 的站姿会让脚底只压外沿。
- 从原策略在仿真里录成功的起步、制动、走跑转换、坐站和趴倒或仰倒后的起身，补上 [sit_path 和 recovery_path](../../policy/microquack_env/motors.py)。把起不来的后退、横移和转头片段用落脚点规划与逆运动学生成或手调，再用动力学回放筛选。失败记录可训练动力学和恢复能力，别当作理想步态。
- 每条参考保留时间戳、根位置与四元数、线角速度、14 个关节角与角速度、左右脚和头的位姿、接触标志及目标速度。坐标统一成米、弧度，X 前、Y 左、Z 上。以 [Walk 规格](../../policy/trained/Walk_spec.json)的关节名做映射。按完整片段划分训练和验证，专门留出未见的切换。参考片段和训练世界模型所需的状态转移分开存。

### 移植 SuperMimic

当前 PPO 每轮在物理引擎里收集新轨迹，通过回报更新演员和评论家。SuperMimic 还训练一个可微的下一状态预测器，让不同动作共用。更新策略时暂时固定预测器参数，沿预测出来的多步动作反向传播，评论家估算后续回报。部署时可以只带策略。共享动力学并不要求所有指令都塞进同一个三维向量。

1. **先跑通上游的一个任务。** 在独立 GPU 工作区并排放官方两个仓库。下面的命令对应上游已注册的 G1 任务，需要一份已转到 G1 骨架的有效参考文件。它用来确认训练工具链能工作。

   ```sh
   git clone https://github.com/HybridRobotics/supermimic.git
   git clone https://github.com/HybridRobotics/mjlab_research.git
   cd supermimic
   uv run src/supermimic/scripts/train.py SuperMimic-GenCoord-G1 --motion-file /path/to/g1-motion.npz
   ```

2. **单独注册鸭子任务。** 从 [任务注册](https://github.com/HybridRobotics/supermimic/blob/main/src/supermimic/tasks/__init__.py)和[环境配置](https://github.com/HybridRobotics/supermimic/blob/main/src/supermimic/tasks/env_cfgs.py)分出一套配置。先用广义坐标，读取本仓库的 MJCF，以 `trunk` 为根，两脚、头部设为跟踪体，移除人的手臂、手腕和骨盆假设。保留 2 ms 物理步、每 10 步一次控制、位置目标和约 4.72 rad/s 的变化上限。先回放静止和一个完整步态周期，逐关节对齐左右方向、零位和限幅。
3. **采样并拟合世界模型。** 并行采集旧策略、当前策略及带扰动的回放。记录 `状态、实际下发的目标、下一状态、终止、物理参数`。把上次限速后的目标纳入状态，覆盖摩擦、质量、力矩、延迟和不同支撑脚。跨重置边界的帧不拼接。先验证单步、8 步和 32 步的脚位、根速度、落地时刻和摔倒判断，尤其检查换脚时的误差。
4. **训练两个入口。** 动作编码器读未来参考序列，速度编码器读机体坐标系的 `vx, vy, yaw_rate` 和观测历史，共享动作解码器。原论文用 10 帧参考和 32 步想象展开，按本项目频率分别约 0.20 秒和 0.64 秒。先从短展开试起。每轮都把新策略放回物理仿真补样，跟踪损失好看而实际脚滑时缩短展开并补接触样本。
5. **区分速度接口和速度奖励。** 上游 [task_spec.py](https://github.com/HybridRobotics/supermimic/blob/main/src/supermimic/tasks/task_spec.py) 从参考动作投影出速度，[world_model_env.py](https://github.com/HybridRobotics/supermimic/blob/main/src/supermimic/envs/world_model_env.py) 使用动作跟踪奖励。要做论文第 4.5 节的速度强化学习对照，需要单独采样目标速度，按实际速度算回报。按附录 B，速度回报只更新速度编码器，解码器由动作跟踪训练。尤其要加入示范库缺少的静止起步和低速转向。
6. **导出和实测。** [官方导出器](https://github.com/HybridRobotics/supermimic/blob/main/src/supermimic/runners/exporter.py) 的速度策略会打包历史观测，按观测项排列。新接口单独命名和写规格，并配套新的回放器。若要继续使用现有播放器，把教师蒸馏成相同接口的小策略，再做速度强化学习微调。先比 PyTorch 和 ONNX 的逐帧输出，再到 MuJoCo 比实际动作。Pi Zero 2 W 上要量从传感器读取到舵机写出的完整 20 ms 周期，包括相机和音频同时工作时的延迟。

## 从桌面接到鸭子

### 指令与抬头看人

电脑端把口语变成有时限的动作。Pi 端由单一控制循环负责 BNO055、舵机反馈、策略推理和写总线。只接受速度、持续时间、看向、停止等有范围的指令。超时或失联时本地切回零速度，保留独立停机手段。网页的“停止”只取消仿真动作。真机控制循环仍需实现，[现有 runtime](../../runtime/)只有 IMU 轴向标定工具。

M12 镜头随头部转动，没有独立云台。当前 Walk 会主动把颈部和头拉回默认姿势。第一版先站稳再看人。要边走边看，参考 [Open Duck Mini 10D](https://github.com/RXLiao/OpenDuckMini-MicroDuck-Locomotion-Training) 的思路。该项目有 2026 年的训练和实机示例，输入 101 维、输出十维，仓库未标明许可。在本项目另训一个腿部策略，观测里保留四个头颈关节的位置、速度和目标，在训练中随机改变注视方向与头部负载。由独立的限速控制器跟踪人脸中心，起身时交还头颈控制权给 GetUp。不能直接截断现有模型的四个输出。

桌面语音用电脑麦克风。要脱离桌面说话，需要另装麦克风或麦克风阵列并处理回声。可在电脑上用 [Realtime API 的音频与工具调用](https://developers.openai.com/api/docs/guides/realtime-conversations)连接同一组动作。它是独立的服务方案，需要单独配置 API 凭据与用量。局域网相机、音频和指令通道需要单独做设备配对，保持仿真面板只监听本机。

### 几张照片决定一句问候

1. 让参与者自愿提供正面、侧转和不同光照下的 3–5 张照片，另留一组现场照片做验证。在电脑本地登记名字和允许播放的问候语，每张只保留一张清晰人脸。模板和原片放在仓库外，可随时删除。
2. 用 Pi 的 CSI 摄像头取画面，电脑端用 OpenCV [YuNet](https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet) 检测脸并找关键点，按眼鼻位置对齐，用 [SFace](https://github.com/opencv/opencv_zoo/tree/main/models/face_recognition_sface) 提取归一化特征。两者来自维护中的 OpenCV Zoo，目录许可分别为 [MIT](https://github.com/opencv/opencv_zoo/blob/main/models/face_detection_yunet/LICENSE) 和 [Apache-2.0](https://github.com/opencv/opencv_zoo/blob/main/models/face_recognition_sface/LICENSE)。几张照片就能建立模板，无须重训识别网络。
3. 用[余弦相似度](https://docs.opencv.org/4.x/d0/dd4/tutorial_dnn_face.html)比较模板。用这台相机拍到的本人和未登记者校准阈值与前两名差距。连续多帧一致才叫名字。多人同框、低分、模糊或候选接近时只说“你好”。同一个人停留时只问候一次。照片也可能触发识别，这个结果只用于问候。
4. 先把几句问候录成音频放在 Pi 上，让电脑只传音频编号。这样测试时不用等语音合成。先试两位登记者、一位陌生人、两人同框、逆光和遮挡。记录叫错名字、漏认和重复问候次数。安装功放和扬声器见[装配说明](../../hardware/BUILD.md#head-audio)。

## Astra 的工作方式

训练和仿真共用一份规格。每次修改前先保存同条件的基线，修改后在面板和仿真中检查实际动作，最后更新[训练](../../docs/需求/训练.md)、[仿真](../../docs/需求/仿真.md)或[接线](../../docs/需求/接线.md)里受影响的条目。

从仓库根目录复查本次入口。

```sh
python -m unittest discover -s agent/astra
python agent/astra/starts.py
python sim/play_policy.py policy/trained/Walk.onnx --check
```
