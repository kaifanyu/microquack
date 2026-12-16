# 网站：给改 frontend/ 的 Agent 看

- 纯静态站，没有构建步骤。本地从仓库根目录 `python -m http.server 8742` 起服务；GitHub Pages 从 `main` 根目录部署，站点在 `/frontend/`。页面引用 `../docs/`、`../stl/`，所以服务必须从仓库根目录起。
- `assets/viewer.js` 是压缩后的打包文件（含 three.js），仓库里没有源码。装配页的交互逻辑写在 `assets/engineering.js` 和 `assets/wiring.js`。
- 改了 CSS 或 JS，同时把引用它的 HTML 里的 `?v=` 改成新日期，不然浏览器会用旧缓存。两个页面共用 `viewer.css`。
- 装配页在 761px 以上给 `body` 设了 `overflow: hidden`，整页不滚动；路线图页用 `body.roadmap-page` 覆盖。新页面要能滚动，也要这样覆盖。
- 颜色、字体和按钮都用 `viewer.css` 开头的变量，新样式不另起一套色值。
- 路线图页只读 `data/roadmap.json`；进度从每步的 `status` 计算，不要在页面里写死数字。
