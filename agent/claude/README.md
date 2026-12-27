# Claude · 训练与导出

本目录维护 Isaac Lab 的安装、训练入口和参考 PPO。先读[共享上下文](../context/README.md)，再按 [policy/README.md](../../policy/README.md) 核对训练机、任务、奖励和观测。这里的 Claude 是训练脚本的作者标识。使用这些脚本无需语言模型密钥。

## 从哪里开始

| 脚本 | 职责 |
| --- | --- |
| [setup_server.sh](setup_server.sh) | 检查 NVIDIA 主机，准备 Isaac Lab 的 uv 环境，将本地路径记在被 Git 忽略的 `policy/.server_env` |
| [run.sh](run.sh) | 在对应环境启动脚本。自定义训练器仍可放在 `policy/` |
| [smoke_test.py](smoke_test.py) | 检查模型加载、站立、关节与动作，输出报告和可选视频 |
| [claude_policy.py](claude_policy.py) | PPO 训练、续训、回放、导出 ONNX 和与它匹配的规格 |
| [train_queue.sh](train_queue.sh) | 默认按 Walk → Rough → Run → Sit → GetUp 顺序执行。Rough 和 Run 分别从 Walk 初始化。`--walk10d` 只选独立头控实验 |

根目录的 `bash agent/claude/setup_server.sh` 和 `policy/` 下的 `bash setup_server.sh` 进入同一套安装流程。五个旧入口都保留。任务实现由 [microquack_env](../../policy/microquack_env/) 共享。每次训练写 `policy/runs/` 下的新目录。现有 [trained/](../../policy/trained/) 保留五对 14D 模型与规格，都是在旧的 V5 模型上练的。

## 训练准备

开训前按这个顺序做。第 1、2 步随时可以做。第 3 步要改训练代码，第 4 步要占用训练机，**都等用户说开始**。

### 1. 确认拿到的是 E5 模型

从仓库根目录运行，桌面 MuJoCo 环境就行：

```sh
python -c "import mujoco; m = mujoco.MjModel.from_xml_path('sim/scene.xml'); print(round(float(m.body_mass.sum()), 3), 'kg', m.nu, 'motors')"
python policy/microquack_env/motors.py      # 电机顺序、站姿、关节范围、增益和力矩上限
python sim/run.py --check
```

第一条要打印 `1.671 kg 14 motors`。1.48 到 1.50 kg 是旧的 V5 模型：先拿到 E5 的 `sim/`，再往下做。训练机上的仓库也要查一遍。

### 2. 确认训练机

训练要 NVIDIA 显卡，版本要求见 [policy/README.md](../../policy/README.md#requirements)。五个策略是在一台 RTX 3080 Ti（12 GB）的 Windows 电脑上练的。用户的日常开发机只有 Intel 核显，没有装 Isaac Lab，只能跑 MuJoCo。训练机怎么连不写进仓库，问用户。

在训练机的 `policy/` 里：

```sh
bash setup_server.sh                 # 装过的步骤会跳过
python test_walk10d.py               # 需要 torch，不启动仿真
./run.sh smoke_test.py --video       # 全部 PASS 才往下
```

MJCF 变了，Isaac Lab 会重新转换 USD，E5 的第一次启动要多等几分钟。

### 3. 开训前要改的代码

现在的训练代码还是练 V5 那一版，直接跑队列会把下面的问题带进新策略。

| 改什么 | 状态 | 在哪里 |
| --- | --- | --- |
| 脖子后仰目标不超过约 37° | 用户已定，没写代码 | 训练在 `env.py` 的 `_pre_physics_step` 截断目标，范围来自 `_q_hi`。MuJoCo 播放器从模型读关节范围（`sim/play_policy.py`），`*_spec.json` 里没有关节限制。训练、播放器和规格要一起改，否则真机不知道这个限制 |
| Sit 和 GetUp 的参考动作不超过 37° | 上一条的前提，没做 | `motors.py` 的 `_SIT_KNOTS` 和 `_RECOVERY_KNOTS`。现在坐下和仰着起身到 62°，趴着起身到 85°。只加上限，策略会被要求模仿做不到的动作。GetUp 能不能找到这样的动作还不知道 |
| 慢速后退、横移时走起来要更划算 | 在下一步里，写法没定 | `env.py` 的 `_get_rewards` 和 `env_cfg.py` 的 `RewardCfg`。0.1 m/s 的指令，站着不动也有 82% 的速度分。建议加一项按完成指令速度的比例给分，并增加“先站 2–4 秒再起步”的回合 |
| 力矩上限 3.23 降到 1.91 N·m | 建议，等用户同意 | `sim/glb_to_mjcf.py` 的 `STS`，改完重新生成，训练自动跟着变。1.91 是规格书的堵转力矩，还没实测 |
| 随机控制延迟 0–40 ms | 建议，等用户同意 | 训练里现在没有延迟，要在 `env.py` 新加 |

改观测、动作或缩放时，同步改 [policy/README.md](../../policy/README.md#observation-and-action) 的表和导出规格。

### 4. 训练顺序

用户决定五个策略都用 E5 重练。[设计文档](../../docs/设计/软件策略和语音.md#要训练哪些-policy)建议第一批练 Walk10D、Sit 和 GetUp，Rough 和跳舞放第二批，Run 暂时不练，用 14 维 Walk 作对照。在 `policy/` 里：

```sh
./train_queue.sh --walk10d                                   # Walk10D，不需要改脖子和参考动作
ROUGH_ITERS=0 RUN_ITERS=0 SIT_ITERS=0 GETUP_ITERS=0 ./train_queue.sh   # 14 维 Walk 对照
WALK_ITERS=0 ROUGH_ITERS=0 RUN_ITERS=0 ./train_queue.sh      # Sit 和 GetUp，等参考动作换好再跑
```

3080 Ti 上 Walk 约 19 分钟、Sit 26 分钟、GetUp 32 分钟一次。显存小于 12 GB 时加 `NUM_ENVS=2048`。

### 5. 怎样算练好

| 策略 | 检查 | 通过 |
| --- | --- | --- |
| Walk、Walk10D | `python agent/astra/starts.py <模型.onnx>`，Walk10D 再加 `--sweep-head` | 六个方向各至少 23/24，不摔 |
| Sit | `python sim/play_posture.py --check sit --sit <模型.onnx> --trials 1000` | 至少 95%，脖子实际角度始终小于 44° |
| GetUp | `python sim/play_posture.py --check getup --getup <模型.onnx> --trials 1000` | 趴、仰、侧各至少 95% |

这些标准来自设计文档。脖子角度现在的检查不会报告，要另外量。通过后把 ONNX 和同名规格一起换进 `policy/trained/`，更新[训练](../../docs/需求/训练.md)里的数字。Sit 和 GetUp 通过之前不上真机。

## 交接给 Astra

1. [Walk10D](../../policy/README.md#walk10d-with-independent-head-control) 从零训练。现有 Walk 和 Walk10D 的策略输入都是 51 维。前者末尾为上次 14 个动作，后者为上次 10 个腿动作加 4 个新头颈目标。输出分别为 14 和 10 维，两者不能混用检查点。
2. 对照 [头部采样](../../policy/microquack_env/head_control.py)、[电机映射](../../policy/microquack_env/motors.py) 和 [MuJoCo 播放器](../../sim/play_policy.py) 核对单位、关节名、动作缩放与限速。训练的四轴目标在站姿附近随机变化，每次保持 0.8–2.5 秒。
3. 交付同一次导出的 `.onnx`、`_spec.json` 和起步结果。用 [starts.py](../astra/starts.py) 在相同任务下比较固定头部和 `--sweep-head`，再用 [Astra 控制台](../astra/README.md#walk10d) 检查倒计时、转头和 Sit 切换。
