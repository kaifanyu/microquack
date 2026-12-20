# 训练与仿真入口

- 新机器先按 [README](../README.md#新电脑和新会话) 安装。`setup.py` 从 `skills.json` 读取来源，只把工具和技能装在项目内。中文 Workflow 负责文档检查。Multi-Hypo 使用独立入口，当前英文版不识别中文协作板和文档地图。讨论前手动看根目录的 `BOARD.md`。不要替用户启动付费讨论或发布仓库。

- 新会话先读 [context/README.md](context/README.md)。公共目录和搭建顺序写在这里。每个角色用自己的 `README.md` 说明任务边界和交接方式。新建上下文不会启动后台进程。
- [claude/](claude/README.md) 负责训练，[astra/](astra/README.md) 负责仿真控制台，[skydive/](skydive/README.md) 负责桌面操作任务和多模型实验设计。新增模型接入时共享动作协议，能力以运行中的策略为准。
- `claude/` 放 PPO 训练器、安装和运行脚本。`policy/` 下五个同名文件只转发，保留从 `policy/` 启动的旧命令。自写的训练脚本仍从 `policy/` 找，命令行里的相对检查点路径从调用目录算。
- 共享任务在 `policy/microquack_env/`，模型和规格在 `policy/trained/`。训练结果写进 `policy/runs/`，配置只读写 `policy/.server_env`。队列切到 `policy/` 再查找检查点。不要在两个目录各存一套模型。
- 改脚本后在 Git Bash 和服务器上检查新旧入口。用同一份检查点分别执行 `python agent/claude/claude_policy.py --export <文件>` 和 `python policy/claude_policy.py --export <文件>`，比较 ONNX 和规格。
- `astra/` 放本地仿真和实验方案。Astra 在 Multi-Hypo 的项目判断放在 `.hypo/thinking/astra.md`，保留英文小标题以便读取。项目的规则、状态和协作板由根目录统一维护。音频安装间距改在 `hardware/check_audio.py` 核算。
- 在根目录跑 `python -m unittest discover -s agent/astra` 和 `python agent/astra/serve.py`。在浏览器检查连续指令、两种视角、停止和复位。仿真控制频率来自 Walk 规格，渲染只取关节位置的副本。显示用的简化网格不能拿去做碰撞或测零件间距。
