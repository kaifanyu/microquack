# 网站：给改 frontend/ 的 Agent 看

- 纯静态站。`frontend/` 是站点根目录，`tools/site.py` 再把 `stl/` 挂到 `/stl/`、`docs/wiring_diagram.svg` 挂到 `/docs/wiring_diagram.svg`。本地用 `python tools/site.py serve` 预览；推送到 `main` 后，`.github/workflows/pages.yml` 跑 `tools/site.py build`，发布到 `https://kaifanyu.github.io/microquack/`。
- 页面里不写 `../`：站点里的文件用 `stl/...`、`docs/...` 这样的相对路径；Markdown 和代码链接到 `https://github.com/kaifanyu/microquack/blob/main/...`，Pages 不渲染 Markdown。要挂新的仓库文件，加进 `tools/site.py` 的 `MOUNTS`。
- GitHub Pages 区分大小写，Windows 不区分。`tools/site.py build` 会检查链接的大小写，发布前跑一遍。
- `404.html` 可能出现在任何路径下，所以它用 `/microquack/` 开头的绝对路径；仓库改名时连同 `tools/site.py` 的 `BASE` 一起改。社交预览图 `og:image` 也写的完整地址。
- `assets/viewer.js` 是压缩后的打包文件（含 three.js），仓库里没有源码。装配页的交互逻辑写在 `assets/engineering.js` 和 `assets/wiring.js`。
- 改了 CSS 或 JS，同时把引用它的 HTML 里的 `?v=` 改成新日期，不然浏览器会用旧缓存。两个页面共用 `viewer.css`。
- 装配页在 761px 以上给 `body` 设了 `overflow: hidden`，整页不滚动；路线图页用 `body.roadmap-page` 覆盖。新页面要能滚动，也要这样覆盖。
- 颜色、字体和按钮都用 `viewer.css` 开头的变量，新样式不另起一套色值。
- 路线图页只读 `data/roadmap.json`；进度从每步的 `status` 计算，不要在页面里写死数字。
