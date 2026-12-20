# 硬件

- 装配从 [BUILD.md](BUILD.md) 开始。打印和钢件用 [stl/manifest.json](stl/manifest.json) 核对，排版在 [stl/print_plate/](stl/print_plate/)，切割清单在 [stl/steel/](stl/steel/)。打印用的 STL 和仿真用的 `sim/meshes/` 分开维护。
- 清单和物料表里的 `stl/…` 是站点路径。本地按 `hardware/` 解析。网站的 `/stl/`、`/docs/wiring_diagram.svg` 和四个硬件数据文件的 `/data/` 地址由 `tools/site.py` 统一映射。改路径后核对工作台下载、主页数量和接线视图。
- `data/placement.json` 和 `check_audio.py` 使用装配图坐标，单位为毫米。间距用 `frontend/models/microquack.glb` 原始装配网格核算。改接线时同时检查 `data/electronics.json`、`data/motor_routes.json` 和接线图。
- 从仓库根目录运行 `python hardware/make_bambu_plates.py` 或 `python hardware/check_audio.py`。原来的 `tools/make_bambu_plates.py` 和 `agent/astra/check_audio.py` 只转发命令。排版命令会覆盖七盘工程。
