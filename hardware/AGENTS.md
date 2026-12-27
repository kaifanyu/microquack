# 硬件

- 装配从 [BUILD.md](BUILD.md) 开始。打印和钢件用 [stl/manifest.json](stl/manifest.json) 核对，排版在 [stl/print_plate/](stl/print_plate/)，切割清单在 [stl/steel/](stl/steel/)。打印用的 STL 和仿真用的 `sim/meshes/` 分开维护。
- 清单和物料表里的 `stl/…` 是站点路径。本地按 `hardware/` 解析。网站的 `/stl/`、`/docs/wiring_diagram.svg` 和五个硬件数据文件的 `/data/` 地址由 `tools/site.py` 统一映射。改路径后核对工作台下载、主页数量和接线视图。
- `data/placement.json` 使用装配图坐标，单位为毫米。间距由 `experimental/E5/check_e5.py` 在 E5 零件上核算。改接线时同时检查 `data/electronics.json`、`data/motor_routes.json` 和接线图。
- 当前版本是 E5，还在改。零件由 `experimental/E5/` 里的脚本从 `source/` 生成：改尺寸、查干涉、查装配顺序、写打印件和网站模型都按[那里的说明](experimental/E5/README.md)走。`source/microquack-v5.glb` 保持 V5，它是 E5 脚本的输入。仿真用 `microquack-e5.glb`，零件变了就在 `make_site_model.py` 之后重跑 `python sim/glb_to_mjcf.py`。
- 电源线和喇叭线的路径和试剪长度在 `data/harness.json`，由 `make_site_model.py` 写，不手改。喇叭线（A 开头）只是画出来的，来源是 `experimental/E5/source/speaker_wires.json`。`wiring.js` 的 `HARNESS` 写每条线接哪里。
- 从仓库根目录运行 `python hardware/make_bambu_plates.py`。原来的 `tools/make_bambu_plates.py` 只转发命令。排版命令会覆盖七盘工程。
- 嘴部的 SG92R 由 `python hardware/make_jaw_servo.py` 画进 `experimental/E5/source/microquack-v5.glb`（需要 cadquery 和 numpy），尺寸来自 TowerPro 官网。改完重跑 `make_site_model.py` 和 `python sim/glb_to_mjcf.py`，只有 `sim/meshes/head_roll.stl` 和 `sim/microquack.xml` 会变。
- 模型里的螺丝、垫圈和螺母由 `python hardware/make_screws.py` 画（需要 numpy 和 trimesh）：M3 按 ISO 7380-1 圆头内六角，PA 是盘头十字尖尾自攻，位置和长度沿用装配图，脚踝内盖的按物料表用 PA1.6×4。只改画法，不加新螺丝；加螺丝要先在 GLB 里加节点。改完重跑 `make_site_model.py` 和 `python sim/glb_to_mjcf.py`，螺丝所在部件的网格和惯量都会变。两个脚本共用 `glb.py` 读写模型。
- `data/motor_routes.json` 的 `power_from`、`data_from` 写上一站是谁，网站按 `data_from` 画总线顺序。嘴部舵机不在总线上，写在 `pwm_servos`。
