# code-history-video

> **代码历史 / 架空历史视频全流程 Agent Skill（v1.2.0）**  
> Deterministic programmatic video production skill for alternate-history, historical cartography, and HUD storytelling (Remotion 4 / HTML5 Canvas 2D / MapLibre GL).

把历史/架空历史视频当成**确定性软件工程 + 电影级数据叙事**来制作，而非黑盒文生视频拼贴。  
本 Skill 融合 32 部 B 站高播代码历史/架空历史作品的工程与节奏规律，内置 **2 套最小可跑 `templates/` 代码骨架**、**强类型数据契约**、**4 个开箱即用的音画门禁与并发渲染脚本**，以及**与模型版本解耦的分层协同剧本**。

---

## 核心特性

### 1. 3+1 爆款赛道与双引擎路由
| 赛道 | 时长目标 | 风格特征 | 推荐引擎 |
| :--- | :-: | :--- | :--- |
| **A 轨 · 极简霓虹卡点燃剪** | `2:15–2:45` | 深黑底图 + 发光霓虹疆域 + 鼓点逐拍推进，零配音、高 ROI（含系列快产通道） | Remotion 4 + `d3-geo` + `land-50m` `clipPath` + `beats.ts` |
| **B 轨 · 沙盘 + 叙事 HUD（主力）** | `3:00–5:30` | 真实地形/矢量地图 + 史实/架空分岔双卡 + 科技树/政策清单/倒计时 + 现实回旋镖收尾 | Remotion 4（HUD）+ 离屏 Canvas 2D / DEM 底图 |
| **C 轨 · 硬核长篇兵推 / 跨尺度航天** | `8:00–26:00` | 10m 河网/地形 + APP-6 军标 + 动态 `缩放 ×N` & 比例尺 + 频谱仪 + 超事件弹窗 | HTML5 Canvas 2D / MapLibre GL + `scripts/render_cdp.mjs --workers 4` |
| **D 轨 · 零地图软件 UI 伪纪录片** | `1:15–3:30` | 1:1 复刻 OS 桌面 / AI 聊天框 / 终端日志 / 数据公式崩溃 | Remotion 4 或 HTML/Canvas + `scripts/render_cdp.mjs` |

### 2. 三档工作流（按投入自由切换）
- **Demo 验证模式（10 分钟出 15–30s 样片）**：从 `templates/` 直接起步，跳过三方向静帧与独立盲审，快速验证脑洞。
- **A 轨系列快产通道**：模板锁定后的第 2 期起跳过 Phase 2/3，`audio_gate.py beats` + `timeline.json` 单路出片。
- **B / C / D 轨精品全流程**：完整 6 阶段门控 + 音画双门禁 + 独立盲审 + 封面终检 + 经验回流。

```mermaid
flowchart LR
    P0["Phase 0\n选题与史实考据"] --> P1["Phase 1\ntimeline.json + beats.ts\n(check_timeline / audio_gate)"]
    P1 --> P2["Phase 2\n三方向静帧定调\n锁死 theme.ts"]
    P2 --> P3["Phase 3\n基于 templates/ 扩建\n底图/相机底座与音轨"]
    P3 --> P4["Phase 4\n分层协同组装场景\n与并发渲染出片"]
    P4 --> P5["Phase 5\nfilm_gate + audio_gate\n4x3接触表 + 盲审 + 封面"]
    P5 --> P6["Phase 6\n交付与经验回流\n(LEARNINGS.md)"]
```

### 3. 内置 4 个零硬编码可执行脚本
- **`scripts/check_timeline.py`**（Python 3 标准库）：Phase 1 静态门禁，校验 `timeline.json` 契约、连续性、边界合规、防连推 3 镜、纯字卡占比（`<= 30%`）与标题字数（`<= 12` 字）。
- **`scripts/audio_gate.py`**（Python 3 + `numpy` + 本地 `ffmpeg`）：
  - `beats` 模式：自动分析 BGM 能量与频谱通量估算 BPM，生成符合 `contracts.md` 的 `src/beats.ts`；
  - `check` 模式：检测成片/音轨的 K-weighted 集成响度（LUFS）、True Peak 削波、中段异常死寂静音区间与 `8–16kHz` 高频啸叫占比（纯 PCM + `numpy` 计算，不依赖精简版 FFmpeg 缺失滤镜）。
- **`scripts/film_gate.py`**（Python 3 + `numpy` + `Pillow`）：Phase 5 流式量化门禁 + **4×3 高清（`22px`）时间码接触表**生成器。直接通过 `ffmpeg` 管道流式分块向量化计算（**零 GB 级临时文件落盘**），引入 `4×4` 网格局部活跃度 `active_ratio` 适配稳镜头地图，收紧 AI 紫蓝检测区间（Hue `235°–300°`）放行深海蓝底图。
- **`scripts/render_cdp.mjs`**（Node.js 22/24 原生 ESM，零 npm 依赖）：
  - **自动防丢 HTML HUD**：自动检测页面是否存在可见 HTML/SVG 叠层，有叠层默认走 `Page.captureScreenshot`，纯画布或显式 `--canvas-only` 才直采 Canvas；
  - **长片多进程并发**：支持 `--workers <N>` 自动切片并发渲染 + `ffmpeg -f concat -c copy` 无损拼接，另支持 `--settle-frames` 与 `--image-format png|jpeg`。

### 4. 开箱即用 Starter 骨架（`templates/`）
- **`templates/remotion-a-track/`**：Remotion 4 + `d3-geo` 霓虹卡点最小骨架（含 `land-clip`、环绕方向修正、跨太平洋投影、`theme.ts`、`beats.ts` 与核心组件 `MapLayer`、`TacticalMapHUD`、`ImpactStampAndCitation`）。
- **`templates/cdp-canvas-c-track/`**：零依赖 Canvas 2D 暗海战术沙盘 + HTML/CSS 左侧情报卡 HUD 骨架，直接对接 `scripts/render_cdp.mjs` 抽帧与出片。

---

## 快速安装

### 方式一：通过 `skills` CLI 安装（推荐）
```bash
npx skills add DannyLoyal/code-history-video
```

### 方式二：手动克隆到全局 Skills 目录
```bash
git clone https://github.com/DannyLoyal/code-history-video.git ~/.agents/skills/code-history-video
```

---

## 工具脚本与骨架快速体验

```bash
# 1. 验证示例时间轴（纯 Python 标准库）
python scripts/check_timeline.py examples/sample-timeline.json

# 2. 自动提取 BGM 鼓点生成 src/beats.ts，或对成片跑音频响度/静音/啸叫门禁
python scripts/audio_gate.py beats path/to/bgm.mp3 --fps 30 --out src/beats.ts
python scripts/audio_gate.py check path/to/video.mp4

# 3. 对成片跑流式视觉门禁并生成 4x3 高清时间码接触表
python scripts/film_gate.py path/to/video.mp4 --track B --out qa/contact-sheet.jpg

# 4. 直接用自带 C 轨骨架测试 CDP 渲染器（自动保留 HTML HUD + 支持多进程分片）
node scripts/render_cdp.mjs --project templates/cdp-canvas-c-track --stills "1.0,4.5" --out qa/stills
node scripts/render_cdp.mjs --project templates/cdp-canvas-c-track --out out/demo.mp4 --fps 30 --workers 2
```

---

## 目录结构

```text
code-history-video/
├── SKILL.md                               # 总控调度协议（赛道路由 / 红线 / 三档流水线）
├── LEARNINGS.md                           # Phase 6 片后经验与组件回流日志
├── LICENSE                                # MIT License
├── README.md
├── examples/
│   └── sample-timeline.json               # 符合契约的可运行示例 timeline.json
├── references/
│   ├── contracts.md                       # 跨模型唯一数据契约（timeline / theme / beats / CDP）
│   ├── component-kit-and-qa.md            # 10 大代码组件规范、底图投影铁律与音画量化门禁
│   └── multi-agent-orchestration.md       # 按能力角色解耦的分层协同剧本 + 可替换模型映射表
├── scripts/
│   ├── check_timeline.py                  # Phase 1 时间轴静态校验脚本
│   ├── audio_gate.py                      # 音频节拍提取（beats.ts）+ 响度/静音/啸叫门禁
│   ├── film_gate.py                       # Phase 5 流式视觉门禁 + 4x3 高清时间码接触表
│   └── render_cdp.mjs                     # 防丢 HUD + 多进程分片并发 CDP 渲染器
└── templates/
    ├── remotion-a-track/                  # Remotion 4 + d3-geo 霓虹卡点最小骨架
    └── cdp-canvas-c-track/                # 零依赖 Canvas 2D + HTML HUD 沙盘骨架
```

---

## 致谢与灵感来源

本 Skill 在导演方法论、地图合规与工程门禁上吸收、蒸馏或借鉴了以下优秀开源项目与社区实践：
- [alchaincyf/huashu-art-motion](https://github.com/alchaincyf/huashu-art-motion)（镜头语言、六种做坏方式、量化门禁与独立盲审思路）
- [win4r/video-director](https://github.com/win4r/video-director)（分阶段低成本门控流程）
- [remotion-dev/skills](https://github.com/remotion-dev/skills)（Remotion 最佳实践与地图动画规范）
- [dsyze/mappie-toolkit](https://github.com/dsyze/mappie-toolkit)（DEM 地形底图与中文配音质检思路）
- [hopechen067/MapStage](https://github.com/hopechen067/MapStage)（MapLibre GL 历史叙事舞台与 `seek(t)` 确定性渲染）

## License

[MIT](./LICENSE)
