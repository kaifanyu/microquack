# E5：当前硬件版本，还在改

后背装 Open Duck 的 2×18650 弹簧电池盒，按手绘图接线，一个滑动开关断开整只鸭子。装配步骤和接线看 [BUILD.md](../../BUILD.md)。这里是生成零件和检查的脚本。

## 外壳、让位和喇叭

- `source/left_shell.stl`、`source/right_shell.stl` 是磨平后的外壳，左右对称，直接当源文件用，没有生成脚本。
- `clearances.py` 切让位：右壳给 30 号的插头（脖子后仰 0–90°），踝件顶边给 14、24 号的插头，底板改成绕脚踝转轴的连续圆弧（半径 14.8 mm，和原版 Microduck 一样），给舵机下端让位（±77° 内离舵机至少 0.49 mm，离小腿 0.26 mm），头壳给嘴的铰链圆盘。插头按 8.9 × 3.9 mm 估算，量了实物改 `PLUG`。
- `screw_holes.py` 改头部的螺丝孔：头壳 7 个 M3 底孔缩到 2.5 mm，头顶 4 颗 M2 有平座面，Pi 托板改成 M2.5 自攻底孔，去掉 `face_part` 上 6 个没有零件用的孔。底孔直径要先打一小块试拧。
- `jaw_pivot.py` 改 `jaw` 右侧的转轴：轴 13.5 改成 9.5 mm，能插进 10×15×3 轴承；台阶 16.2 改成 12 mm，只碰内圈。从外往里是 M3×12、下巴、轴承、12 mm 垫片、M3 防松螺母。座孔中心比转轴高 0.24 mm，所以轴不做 9.8。
- `camera.py` 画 Camera Module 2 支架，并把眼圈开口加宽，不挡画面。孔位按官方图纸 RPI-CAM-V2_1。`source/ribbon_route.json` 是 200 mm 排线的估算路线，写进 `harness.json` 的 `ribbon`。装法见 [BUILD.md](../../BUILD.md#camera)。
- `speaker.py` 画下头壳的喇叭座、出音孔和 `speaker_amp_bracket`。喇叭和功放的尺寸在 `SPK` 和 `AMP`。装法见 [BUILD.md](../../BUILD.md#head-audio)。

还没解决（都没打印）：
- 脚踝插头伸出超过 5 mm 就会在转动时蹭踝件顶边。
- 下巴在模型里要蹭着下头壳才能装进去，检查对这一步放宽了限度（V5 头壳也一样），打印后先空装试。
- 喇叭和功放的实物尺寸没量过。
- 脖子后仰约 44° 起，30 号舵机碰 UBEC 托盘，47° 碰 UBEC，67° 碰底板。坐下途中到约 60°，起身也会超过 44°。`neck_limit/` 是只限制坐下时脖子角度的试验。
- 相机的板厚、镜头高度和排线折法是估计。
- 右壳支座最薄处小了约 18%，踝件底板从 9.1 变 7.2 mm，都没算强度。

## 舵机走线

`servo_access.py` 从 `hardware/data/motor_routes.json` 读取插槽坐标，切出 10、20 底板避让槽和两侧大腿各两个窗口。大腿外侧光滑，打印时朝下。外走线要另做固定。A/B 是模型局部标记。静态路径从插头尾部开始，工作台按插槽和路径端点生成插头。

主页 `frontend/models/e5-cables.bin` 是走线评审的快照（gzip JSON，网格、变换、线束采样和碰撞标记）。`make_site_model.py` 会换上最新零件；线的路径和碰撞标记不会重算，标记里的 30 → 10 还是按加让位槽之前的右壳算的。回放含零位和 725 帧，覆盖 10 段线，头颈其余 4 段只有静态路径。Ø3 mm 假设下 P2 → 20 和 30 → 10 坐下、起身仍有干涉。未做实物验证。

## 改一次尺寸

1. 量实物，改 `build_e5.py` 顶部的尺寸，电池盒是 `BOX` 和 `BOX_MAX`。
2. 在这个目录里依次运行：

```
python build_e5.py            # 试装规和线表；加 --export 把装配坐标的 STL/STEP 写进 out/（不进 git）
python check_e5.py            # 干涉、线隙、电池盒能不能抽出
python assembly_e5.py         # 按装配顺序逐件检查能不能装、螺丝刀够不够得到
python make_prints.py         # 写进 hardware/stl 和清单
python make_site_model.py     # 写网站模型、走线回放里的零件和 hardware/data/harness.json
python ../../../sim/glb_to_mjcf.py   # 从网站模型重新生成 MuJoCo 模型；另要 pygltflib、mujoco、fast_simplification
python check_servo_routes.py  # 核对模型、插槽、两条总线和回放零位
python ../../make_bambu_plates.py --slice
python make_test_prints.py    # 从正式件切出试打小样，写进 hardware/stl/test；检查表在 source/test_prints.json
python make_test_plates.py --slice
```

3. 网站模型变了，按 [frontend/AGENTS.md](../../../frontend/AGENTS.md) 改 `?v=`。

`assembly_e5.py` 最后一行要是 `BLOCKED: none`。上一次的结果在 `assembly-E5.txt` 和 `check-E5.txt`。

先打印 `fit_gauge.stl`，把电池盒插进去试。

需要 cadquery、trimesh、manifold3d、scipy 和 numpy，写 3MF 还要 lxml 和 networkx。`source/microquack-v5.glb` 是底子：没改过的零件、螺丝和关节轴都从它读，别删。`source/` 其余是 Codex 的 E4 里要用的零件和线路，以及各件的打印姿态。
