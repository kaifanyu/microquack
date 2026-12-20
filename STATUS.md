# 项目进度：给用户和 Agent 看

只写项目走到哪；产品现在的样子写在需求文件里，这里最多放链接。每节覆盖写，不往下追加。

## 现在

[新会话和安装入口](README.md#新电脑和新会话)区分中文 Workflow 与 Multi-Hypo。当前可从同级源码进入讨论工具。新电脑可用同级源码或已发布的分支。多 Agent 讨论按需发起。

[新 Agent 接手入口](agent/context/README.md)列出目录、各环境和分工。实物打印、钢件、物料、接线和装配说明集中在 [hardware/](hardware/BUILD.md)。静态站保持原下载地址。桌面助手和不同模型共用同一仿真任务的方案在 [Skydive 实验设计](agent/skydive/README.md)。

V5 设计完成，打印文件、排版、接线图和网站都齐了，还没打印、没上机。MuJoCo 仿真能站立和播放步态，有平地、公园和 120 个 iTHOR 房间可选，鸭子在全部 122 个场景里都能站住（[仿真](docs/需求/仿真.md)）。Isaac Lab 在 RTX 3080 Ti 的 Windows 训练机上通过了冒烟测试。Walk、Rough、Run 用“脚底放平着地”的奖励和随机的脚底抓地力从零训练，回放 8 秒都没摔；Walk 在 MuJoCo 里走出的速度和 Isaac Lab 一致，脚底打滑时也基本不偏，但站稳后不肯后退；Sit 和 GetUp 能按指令坐下、站起，摔倒后自己起来，在 MuJoCo 里各 1000 次随机试验全部成功（[训练](docs/需求/训练.md)）；五个任务最好的策略都在 `policy/trained/`；从零训练一遍约 2 小时；服务器上照同一套步骤跑。网站有主页（仿真预览、照片占位、3D 装配、物料清单）、装配工作台和路线图页，已发布在 `https://kaifanyu.github.io/microquack/`，每次推到 `main` 由 GitHub Actions 重新发布；路线图分 8 个阶段，59 步里完成 11 步，逐步进度在 `frontend/data/roadmap.json`。

[本地仿真控制台](agent/astra/README.md)和仅头部测试页都能切换中英文。用中文或英文指令控制 Walk 行走、转头和 Sit 坐站。已在双视角和仅头部相机两种模式下走到指定颜色前坐下。Claude 训练脚本在 `agent/claude/`，共享环境、模型和运行记录仍在 `policy/`。下一次用 Skydive 操作这个页面，换一局后只看头部镜头找颜色。实物摄像头、按人问候和真机控制仍在方案阶段。[Astra 的项目判断](.hypo/thinking/astra.md)由 Multi-Hypo 读取。

[Walk10D 训练流程](policy/README.md#walk10d-with-independent-head-control)和[网页独立头控](agent/astra/README.md#walk10d)已写入仓库，等核对后再训练。当前没有 Walk10D 权重，网页默认使用原来的 14 维 Walk。

## 下一步

- 核对[分阶段验收](agent/skydive/README.md#分阶段验收)。优先用已有 Walk 和 Sit 做同一个找色任务，再按固定布局、相机权限和策略对比不同模型。工具调用、异步播报、舞步和摆胯目前都在设计阶段。
- 改速度奖励，再重新训练 Walk 和 Rough：站稳后 Walk 不肯后退，Rough 只肯向前；走起来后 Rough 也不后退、几乎不横移（[训练](docs/需求/训练.md)）。向后或横移 0.1 m/s 时，站着不动也能拿到 82% 的速度分，要让走起来更划算。练完要从站稳起步测，只测走动中换指令会漏掉这个问题。
- 核对 Walk10D 的训练配置和输入输出，训练后用同一份权重对比 `starts.py` 固定头部和 `--sweep-head` 转头起步，再检查网页里的边走边看和坐站交接。
- 按[头部音频试装位置](hardware/BUILD.md#optional-head-audio)量功放、喇叭和引线，装入后称重再检查起身。
- 装好后实测舵机力矩、各零件质量和脚踝、脖子的活动范围，填进模型再跑一次 `python sim/play_posture.py --check`：起身很依赖这几个数，力矩只有 1.9 N·m 时 28% 的摔倒起不来。
- 脚底打印出来后实测扭转摩擦，替换仿真里的估计值 0.02。
- 打印 43 个零件，切钢件；装好后拍三张照片放进主页。
- 用 D455 扫描房间：装 librealsense 和 RTAB-Map，先扫一个角落试量程。

## 卡在哪

- 红线要不要加一条：新策略第一次上真机时，必须架空或有人扶着。
- 审核分级里的例子是按代码起草的，等用户确认。
- 物料清单把 M12 镜头摄像头放在“要买的”里；如果是从 Open Duck 上拿来的，要挪到那一组。

## 以后

- P2：`roadmap.json` 没有格式校验，写错时路线图页只显示加载失败，不指出哪一行。
- P2：`sim/microquack.xml` 里的质量、舵机增益和几个关节范围是估计值，等称重和实测后替换。
- P2：GetUp 站稳后关节还有约 0.34 rad/s 的抖动，真机上会发热、有响声；交给 Sit 后降到约 0.12。
- P2：没人推时，GetUp 交给 Sit 的过程里 2% 会再倒一次，随后能自己起来。
- P3：网站正文用 Inter，impeccable 判为常见字体；现有风格保留。
