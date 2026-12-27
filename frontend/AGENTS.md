# 网站：给改 frontend/ 的 Agent 看

- 纯静态站。`frontend/` 是站点根目录。`tools/site.py` 把 `hardware/stl/` 挂到 `/stl/`、`hardware/wiring_diagram.svg` 挂到 `/docs/wiring_diagram.svg`，并把 `hardware/data/` 中的 bom、placement、electronics、harness 和 motor_routes 五份 JSON 挂到 `/data/`。配色和路线图仍在 `frontend/data/`。本地用 `python tools/site.py serve` 预览。推送到 `main` 后，`.github/workflows/pages.yml` 跑 `tools/site.py build`，发布到 `https://kaifanyu.github.io/microquack/`。
- 页面里不写 `../`：站点里的文件用 `stl/...`、`docs/...` 这样的相对路径；Markdown 和代码链接到 `https://github.com/kaifanyu/microquack/blob/main/...`，Pages 不渲染 Markdown。要挂新的仓库文件，加进 `tools/site.py` 的 `MOUNTS`。
- GitHub Pages 区分大小写，Windows 不区分。`tools/site.py build` 会检查链接的大小写，发布前跑一遍。
- `404.html` 可能出现在任何路径下，所以它用 `/microquack/` 开头的绝对路径；仓库改名时连同 `tools/site.py` 的 `BASE` 一起改。社交预览图 `og:image` 也写的完整地址。
- 页面：`index.html` 主页、`workbench.html` 装配工作台、`parts.html` STL 逐件检查、`roadmap.html` 路线图。检查页从清单加载打印用的二进制 STL，使用独立的 WebGL 2 查看器。
- `assets/viewer.js` 是压缩后的打包文件（含 three.js），仓库里没有源码。所有页面都用 `models/microquack-e5.glb`（由 `hardware/experimental/E5/make_site_model.py` 生成，别手改；它也是仿真模型的来源）。V5 模型不在网站里，它是 E5 脚本的输入，在 `hardware/experimental/E5/source/`。换了模型，就改里面的 `?v=` 日期和 `workbench.html` 里 `viewer.js?v=` 的日期。装配页的交互逻辑写在 `assets/engineering.js` 和 `assets/wiring.js`。
- 主页的两个 3D 区块是 iframe 嵌入的 `workbench.html?embed=sim` 和 `?embed=assembly`：`workbench.html` 头部的内联脚本给 `<html>` 设 `data-embed`，`viewer.css` 末尾按它隐藏页头和侧栏，`assets/embed.js` 在 sim 模式下等 `microquack:ready` 事件后用 `window.__viewer` 开始着地步态，在 assembly 模式下把拆开滑杆和零件卡片从侧栏搬到模型上。以后换成真正的房间仿真，改主页的 `iframe src` 就行。
- 工作台默认打开 Wiring 的整机视图（`?view=assembly` 直接进装配页）。零件分组在 `engineering.js` 的 `partGroup`，按节点名分；电线分组在 `wiring.js` 的 `GROUPS`。E5 加了新节点，看一下它落在哪组。
- 主页的 3D 区块盖着一层“点击后交互”的按钮，鼠标移出或滚出视野就盖回去，不然滚轮会被 3D 缩放吃掉、页面滚不动。
- 主页照片：把图放进 `assets/photos/`，用 `<img src="assets/photos/....jpg" alt="...">` 换掉对应 `.photo` 里的 `.photo__empty`；图按 4:5 裁切。
- 电子件和五金在 `hardware/data/bom.json` 手工维护。打印件和钢件由 `assets/home.js` 从站点的 `stl/manifest.json` 按材料计数。
- 改了 CSS 或 JS，同时把引用它的 HTML 里的 `?v=` 改成新日期，不然浏览器会用旧缓存。所有页面共用 `viewer.css`。
- 装配页在 761px 以上给 `body` 设了 `overflow: hidden`，整页不滚动；路线图页用 `body.roadmap-page`、主页用 `body.home-page` 覆盖。新页面要能滚动，也要这样覆盖。
- 颜色、字体和按钮都用 `viewer.css` 开头的变量，新样式不另起一套色值。
- 路线图页只读 `data/roadmap.json`；进度从每步的 `status` 计算，不要在页面里写死数字。
- 鸭子只有橡皮鸭一套配色，写在 `data/colors.json`：按耗材列出颜色和零件节点名（模型里 `part__` 后面的部分），由 `assets/engineering.js` 的 `applyColors` 涂上。GLB 里存的还是旧颜色，新增打印件要加进这个文件，不然会露出旧色。网站图标和 `assets/og.png` 用同一套颜色。
- 接线页的硬件卡片按 `wiring.js` 里每条线的 `ends` 列线。加线时两端写 `placement.json` 的 id 或 `motor:<ID>`；端点是坐标时要传 `options.ends`，漏了会报错。
