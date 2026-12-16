# 项目进度：给用户和 Agent 看

只写项目走到哪；产品现在的样子写在需求文件里，这里最多放链接。每节覆盖写，不往下追加。

## 现在

V5 设计完成，打印文件、排版、接线图和网站都齐了，还没打印、没上机。MuJoCo 仿真能站立和播放步态；Isaac Lab 的行走和奔跑任务已写好，还没在服务器上跑过。网站有主页（仿真预览、照片占位、3D 装配、物料清单）、装配工作台和路线图页，推到 `main` 后由 GitHub Actions 发布到 `https://kaifanyu.github.io/microquack/`；路线图分 8 个阶段，56 步里完成 5 步，逐步进度在 `frontend/data/roadmap.json`。

## 下一步

- 发布网站：仓库 Settings → Pages 的来源改成 GitHub Actions，再把这个分支合进 `main` 推上去。
- 打印 43 个零件，切钢件；装好后拍三张照片放进主页。
- 在 GPU 服务器上跑 `policy/smoke_test.py --video`。
- 用 D455 扫描房间：装 librealsense 和 RTAB-Map，先扫一个角落试量程。

## 卡在哪

- 红线要不要加一条：新策略第一次上真机时，必须架空或有人扶着。
- 审核分级里的例子是按代码起草的，等用户确认。
- 物料清单把 M12 镜头摄像头放在“要买的”里；如果是从 Open Duck 上拿来的，要挪到那一组。

## 以后

- P2：`roadmap.json` 没有格式校验，写错时路线图页只显示加载失败，不指出哪一行。
- P2：`sim/microquack.xml` 里的质量、舵机增益和几个关节范围是估计值，等称重和实测后替换。
- P3：网站正文用 Inter，impeccable 判为常见字体；现有风格保留。
