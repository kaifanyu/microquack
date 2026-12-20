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

根目录的 `bash agent/claude/setup_server.sh` 和 `policy/` 下的 `bash setup_server.sh` 进入同一套安装流程。五个旧入口都保留。任务实现由 [microquack_env](../../policy/microquack_env/) 共享。每次训练写 `policy/runs/` 下的新目录。现有 [trained/](../../policy/trained/) 保留五对 14D 模型与规格。

## 交接给 Astra

1. [Walk10D](../../policy/README.md#walk10d-with-independent-head-control) 从零训练。现有 Walk 和 Walk10D 的策略输入都是 51 维。前者末尾为上次 14 个动作，后者为上次 10 个腿动作加 4 个新头颈目标。输出分别为 14 和 10 维，两者不能混用检查点。
2. 对照 [头部采样](../../policy/microquack_env/head_control.py)、[电机映射](../../policy/microquack_env/motors.py) 和 [MuJoCo 播放器](../../sim/play_policy.py) 核对单位、关节名、动作缩放与限速。训练的四轴目标在站姿附近随机变化，每次保持 0.8–2.5 秒。
3. 交付同一次导出的 `.onnx`、`_spec.json` 和起步结果。用 [starts.py](../astra/starts.py) 在相同任务下比较固定头部和 `--sweep-head`，再用 [Astra 控制台](../astra/README.md#walk10d) 检查倒计时、转头和 Sit 切换。
