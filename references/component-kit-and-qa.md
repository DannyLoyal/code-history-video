# 代码视觉组件库（Kit First）与量化验收手册（v1.2）

## 一、10 大高转化可复用代码组件目录

所有组件统一消费项目根目录 `src/theme.ts`（见 `references/contracts.md`），禁止在单镜内硬编码孤立色值与字体。**不要在首片开工前一次性空写 10 个组件**——按当前选题挑选 3–5 个核心组件打磨落地，跑通后回流沉淀到 `<skill>/templates/`。

| # | 组件名 | 适用赛道 | 视觉与工程要点 | 典型叙事用途 |
| :-: | :--- | :-: | :--- | :--- |
| 1 | **`DivergenceSplitCard`**（史实 vs 架空浮动双卡） | B / C | 地图压暗 45%，左右并置双卡：左冷蓝 `史实线` vs 右赤金/猩红 `架空线`，带分岔时间徽标 | 历史分岔瞬间 1 秒讲清因果（如 1424 停航 vs 改制、1940 主战 vs 和谈） |
| 2 | **`EventLogTerminal`**（实时滚动终端日志） | B / C / D | 左下角半透明深色毛玻璃终端（避开底部 110px 安全区），等宽字体逐条吐出 `+1434 绕过好望角` | 零冗余交代支线时间节点，提升极客/指挥室质感 |
| 3 | **`DualTrackTechTree`**（多轨史实/架空科技树） | B | 2–3 条平行轨道（如 `兵/工/文`），白框标史实年份、亮红/金框标架空提前年份，节点间贝塞尔流光连线 | 解决“千年历史跨度抽象”与“科技凭空爆发”的质疑 |
| 4 | **`CrisisEscalationHUD`**（危机倒计时 / 升级阶梯） | B / C | 毫秒/分钟级红框倒计时 + 5 级阶梯亮灯（`DEFCON 5→1`）+ 过载红字（如 `118%`） | 制造窒息感、核危机或决定性战役高潮 |
| 5 | **`PolicyChecklistCard`**（制度/政策勾选清单） | B | 复古奏折或数据清单卡片，逐条触发绿/金勾动画与右侧财政/军力数字跳涨 | 化解评论区“无视制度与财政”的杠点 |
| 6 | **`TacticalMapHUD`**（动态相机倍率 + 比例尺） | A / B / C | 右上实时绑定相机插值显示 `缩放 ×1.84`，右下联动显示 `100 KM` 真实投影比例尺 + 经纬刻度 | 极低代码成本瞬间拉满“硬核战情指挥大屏”质感 |
| 7 | **`NatoUnitAndFrontline`**（APP-6 军标与动态战线） | B / C | 矢量 APP-6 兵牌（装甲/步兵/海军/雷达圈）+ 沿控制点平滑插值并被 `land-50m` 裁剪的发光战线与箭头 | 军事推演与战役态势高可读性呈现 |
| 8 | **`AudioWaveformBar`**（实时声波条 / 频谱仪） | A / B / C | 读取音轨振幅（或预设频谱数组），在安全区内渲染极细动态频谱或历史原声波形字幕盒 | 把静态地图变成“活的实时播报”，提升完播 |
| 9 | **`ArchivalPolaroidCard`**（拍立得史料/插画浮窗） | B / C | 倾斜 2°–4° 旧照片框 + 颗粒滤镜 + 日期打字机注脚，或扁平几何小剧场（如望远镜分划特写） | 打破纯矢量冰冷感，增加纪录片历史温度 |
| 10 | **`ImpactStampAndCitation`**（砸屏印章 + 史料底注） | A / B / C | 红/金双框方印 `1.7x → 1.0x` 砸下 + 6 帧微震动；底部安全区上方居中胶囊显示 `现实：……` 及小字文献角标 | 强节奏重音标点 + 学术可信度背书 |

---

## 二、底图与地理投影工程规范

1. **防锯齿与防溢色双层结构**：
   - 使用 `world-atlas/land-50m.json` 生成 `<clipPath id="land-clip">`，所有政区色块、战线多边形与发光内描边均放入 `clipPath` 内渲染；外层叠加 `1.0–1.2px` 锐利海岸线。
   - 加载 GeoJSON 时必须跑环绕方向校验（`d3.geoArea(feature) > 2 * Math.PI` 则反转环坐标），杜绝全屏反色涂海。
2. **跨太平洋无缝旋转**：
   - 严禁固定 `rotate([0, 0])` 横跨 `180°` 经线；使用 `geoMercator().rotate([-lon, 0]).center([0, lat])` 动态插值 `lon`，实现亚洲 → 太平洋 → 美洲丝滑无撕裂运镜。
3. **海陆明度与手机端 360p 可读性**：
   - 陆地与海洋亮度差保持 **12%–18% L* 差值**（例：海洋 `#081422`、普通陆地 `#1e2b3a`、海岸线 `#415a75`），避免小屏糊成一团。
   - 海洋深蓝色相建议控制在 **Hue `200°–222°`**（深海海军蓝），避开 `235°–300°` 的廉价 AI 紫蓝区间。
4. **电影级地形升级（B/C 轨高阶可选，借鉴 `mappie-toolkit`）**：
   - 聚焦单一战区或国家时，优先采用 **预渲染高清暗色山体浮雕贴图 + `basemap.meta.json`（记录精确边界框与投影参数）** 作为 Canvas 底图层，上层叠加 10m 高亮河网与动态战线。
5. **字体与安全区（1920×1080）**：
   - 主标题 `48–64px`（中宋/思源宋体粗或无衬线超粗），英文副标 `16–22px`（全大写，字距 `0.18–0.22em`），正文/底部 `现实：` 栏 `22–26px`，数据数字必须用等宽字体（`tabular-nums`）防抖动。
   - **安全区约束**：画面底部预留 `110px`（`y >= 970px`）给 B 站进度条与外挂字幕，所有核心 HUD 与坐标标签必须控制在 `y <= 970px` 内。
   - *(注：不再使用 `huashu-art-motion/scripts/subzone_gate.py`，因其仅统计灰度 `<95` 深色像素，只适用白板浅底，对暗色地图会 100% 误报；改由 `theme.ts` 坐标约束 + Phase 5 抽帧盲审把关。)*

---

## 三、全流程量化门禁标准（全部配有自带可执行脚本）

### 1. Phase 1 开工前门禁（`scripts/check_timeline.py`）
运行：
```powershell
python <skill>/scripts/check_timeline.py timeline.json
```
自动检查项：
- [ ] **结构与契约**：顶层必填字段齐全，`themeLock.palette` 含 3–8 色，A/B/C 轨 `compliance.modernBorderChecked === true`。
- [ ] **时间轴连续性**：从 `0s` 起连续递增，相邻镜头无重叠、无空隙（容差 `0.02s`）。
- [ ] **防 PPT 与运镜红线**：无连续 3 镜推近（`slow-push / fast-push / slam`）；`title-card` 时长占比 `<= 30%`。
- [ ] **可视物与克制字数**：每镜必填 `subject`（名词）与 `action`（动词）；主标题 `title` 有效字数 `<= 12` 字（超限黄灯）；最后一镜为纯黑 `title-card` 给黄灯提醒。

### 2. 音频节拍提取与音轨门禁（`scripts/audio_gate.py`）
- **A 轨 BGM 鼓点提取（Phase 1）**：
  ```powershell
  python <skill>/scripts/audio_gate.py beats assets/bgm.mp3 --fps 30 --out src/beats.ts
  # 电音 / Phonk 卡点建议加 --min-bpm 105 --max-bpm 165 缩窄区间，避免锁到 0.5x / 2x 倍频
  ```
  自动基于短时能量与频谱通量估算 BPM，生成符合 `contracts.md` 的 `src/beats.ts`（含 `beat` / `downbeat` / `drop` 帧号与秒数）。
- **成片/音轨质检（Phase 5，含中文配音或 BGM 均必过）**：
  ```powershell
  python <skill>/scripts/audio_gate.py check out/final.mp4
  ```
  - **响度与峰值**：K-weighted 集成响度目标 `-14 LUFS ~ -16 LUFS`（`-18 ~ -11 LUFS` 可接受，超出给黄/红灯），True Peak `<= -0.5 dBFS`（防削波爆音）。
  - **死寂静音检查**：检测中段连续 `>= 2.0s` 低于 `-55 dBFS` 的异常静音区间并报起止时间码。
  - **高频啸叫检查**：检测 `8kHz–16kHz` 高频能量异常占比（拦截劣质 AI TTS 刺耳啸叫）。
- **中文口播额外核对**：战国/古地名/将领多音字提前在 TTS 文本层映射；Whisper 词级时间戳对齐切点误差 `< 0.25s`；有人声段 BGM ducking `-14 dB ~ -18 dB`。

### 3. Phase 5 成片视觉量化门禁（`scripts/film_gate.py`）
运行：
```powershell
python <skill>/scripts/film_gate.py out/final.mp4 --track B --out qa/contact-sheet.jpg
```
> **长片性能优化**：`film_gate.py` 使用 `ffmpeg` `stdout` 管道流式分块 + 纯 `numpy` 向量化计算（**零 GB 级临时文件落盘**，26 分钟长片也能在数十秒内低内存扫完），并在 4×3 接触表上渲染 `22px` 高清等宽时间码水印。

按赛道采用差异化标尺（同时测量全屏大幅动感 `fast_ratio` 与适配稳镜头地图的局部有效变化 `active_ratio`）：
- **Gate 1（动感与活跃度）**：
  - **A 轨（强卡点燃剪）**：`fast_ratio >= 0.045` 或 `active_ratio >= 0.55` 绿灯；`fast_ratio < 0.015` 且 `active_ratio < 0.25` 红灯。
  - **B / C 轨（沙盘与兵推）**：`active_ratio >= 0.35` 或 `fast_ratio >= 0.030` 绿灯；`active_ratio < 0.15` 且 `fast_ratio < 0.010` 红灯。
  - **D 轨（软件 UI 伪纪录片）**：`active_ratio >= 0.25` 绿灯；`active_ratio < 0.10` 红灯。
- **Gate 2（中段连续空画面 `blank_run_s`）**：全赛道 `< 0.30s` 绿灯；`>= 0.30s` 红灯并打印具体起止时间码。
- **Gate 3（AI 味紫蓝占比 `blue_purple_share`）**：仅检测高饱和紫蓝区间（Hue `235°–300°`, `Sat >= 0.35`, `Val 0.10–0.90`，自动放行深海海军蓝底图）。`< 0.15` 绿灯，`0.15–0.35` 黄灯，`>= 0.35` 红灯（科幻/星空题材可传 `--allow-blue-purple "<理由>"` 降为黄灯）。
- **Gate 4（4×3 高清时间码接触表 + 16:9 封面验收 + 独立盲审）**：
  - `film_gate.py` 自动读取视频真实总时长，在 `[3%, 97%]` 区间等分 12 帧并叠加 `22px` 高清时间码生成 `qa/contact-sheet.jpg`；
  - 同步导出 1 张 `1920×1080` 封面图 `qa/cover.jpg`，检验缩略图缩小到手机列表尺寸（`320px` 宽）时，**主标题 `<= 8` 字大号高亮 + 核心视觉冲突物（地图/箭头/印章）是否一眼可读**；
  - 将接触表、封面图（均用绝对路径）、`storyboard.md` 与音画门禁输出交给独立盲审代理写入 `qa/review.md`。

### 4. 长片渲染提速指南（C 轨 `scripts/render_cdp.mjs`）
- **防丢 HUD 默认保护**：自动探测页面除 `<canvas>` 外是否有可见 HTML/SVG 叠层；若有叠层自动走 `Page.captureScreenshot`（纯画布可加 `--canvas-only` 开启最高速直采）。
- **多进程分片并行**：8–26 分钟长片加 `--workers 4`（按本机 CPU 核心数选 2–6），自动切片并发编码后再 `ffmpeg -f concat -c copy` 无损合并并混音；可配合 `--settle-frames 1`（纯同步 Canvas 可设 `0`）与 `--image-format jpeg`（高速预览版）进一步提速。
