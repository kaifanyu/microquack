# 训练与仿真入口

- `claude/` 放 PPO 训练器、安装和运行脚本。`policy/` 下五个同名文件只转发，保留从 `policy/` 启动的旧命令。自写的训练脚本仍从 `policy/` 找，命令行里的相对检查点路径从调用目录算。
- 共享任务在 `policy/microquack_env/`，模型和规格在 `policy/trained/`。训练结果写进 `policy/runs/`，配置只读写 `policy/.server_env`。队列切到 `policy/` 再查找检查点。不要在两个目录各存一套模型。
- 改脚本后在 Git Bash 和服务器上检查新旧入口。用同一份检查点分别执行 `python agent/claude/claude_policy.py --export <文件>` 和 `python policy/claude_policy.py --export <文件>`，比较 ONNX 和规格。
- `astra/` 放本地仿真和实验方案。Astra 在 Multi-Hypo 的项目判断放在 `.hypo/thinking/astra.md`，保留英文小标题以便读取。项目的规则、状态和协作板由根目录统一维护。
