# code-history-video

> **代码历史 / 架空历史视频全流程 Agent Skill（v1.1.0）**  
> Deterministic programmatic video production skill for alternate-history, historical cartography, and HUD storytelling (Remotion 4 / HTML5 Canvas 2D / MapLibre GL).

把历史/架空历史视频当成**确定性软件工程 + 电影级数据叙事**来制作，而非黑盒文生视频拼贴。  
本 Skill 汇总了 32 部 B 站高播代码历史/架空历史作品的工程与节奏规律，内置**强类型数据契约**、**3 个开箱即用的门禁/渲染脚本**与**多模型分层协同剧本**。

---

## 核心特性

### 1. 3+1 爆款赛道与双引擎路由
| 赛道 | 时长目标 | 风格特征 | 推荐引擎 |
| :--- | :-: | :--- | :--- |
| **A 轨 · 极简霓虹卡点燃剪** | `2:15–2:45` | 深黑底图 + 发光霓虹疆域 + 鼓点逐拍推进，零配音、高 ROI（含系列快产通道） | Remotion 4 + `d3-geo` + `land-50m` `clipPath` + `beats.ts` |
| **B 轨 · 沙盘 + 叙事 HUD（主力）** | `3:00–5:30` | 真实地形/矢量地图 + 史实/架空分岔双卡 + 科技树/政策清单/倒计时 + 现实回旋镖收尾 | Remotion 4（HUD）+ 离屏 Canvas 2D / DEM 底图 |
| **C 轨 · 硬核长篇兵推 / 跨尺度航天** | `8:00–26:00` | 10m 河网/地形 + APP-6 军标 + 动态 `缩放 ×N` & 比例尺 + 频谱仪 + 超事件弹窗 | HTML5 Canvas 2D / MapLibre GL + `scripts/render_cdp.mjs` |
| **D 轨 · 零地图软件 UI 伪纪录片** | `1:15–3:30` | 1:1 复刻 OS 桌面 / AI 聊天框 / 终端日志 / 数据公式崩溃 | Remotion 4 或 HTML/Canvas + `scripts/render_cdp.mjs` |

### 2. 门控生产流水线

```mermaid
flowchart LR
    P0["Phase 0\n选题与史实考据"] --> P1["Phase 1\n分镜 + timeline.json\n(check_timeline.py)"]
    P1 --> P2["Phase 2\n三方向静帧定调\n锁死 theme.ts"]
    P2 --> P3["Phase 3\n地图/相机底座\n与音轨节拍"]
    P3 --> P4["Phase 4\n分层协同组装场景\n与成片渲染"]
    P4 --> P5["Phase 5\n量化门禁 (film_gate.py)\n4x3 接触表 + 盲审 + 封面"]
    P5 --> P6["Phase 6\n交付与经验回流\n(LEARNINGS.md)"]
```

### 3. 内置 3 个独立可执行工具（零硬编码路径）
- **`scripts/check_timeline.py`**（纯 Python 3 标准库）：Phase 1 静态门禁，校验 `timeline.json` 契约完整性、时间轴连续性、地图边界合规声明、防连续 3 镜推近、纯字卡时长占比（`<= 30%`）与主标题字数（`<= 12` 字）。
- **`scripts/film_gate.py`**（Python 3 + `numpy` + `Pillow`）：Phase 5 成片量化门禁 + **4×3 带时间码水印接触表**生成器。无需 `ffprobe`，自动多级探测 `ffmpeg`，引入 `4×4` 网格局部活跃度指标 `active_ratio`（适配稳镜头地图动画，不误杀沙盘片），按 `--track A|B|C|D` 差异化判定，并收紧高饱和紫蓝检测（Hue `235°–300°`）放行深海海军蓝底图。
- **`scripts/render_cdp.mjs`**（Node.js 22/24 原生 ESM，零 npm 依赖）：免下载浏览器的 CDP 逐帧高速渲染器，支持 `--project`、`--stills`、`--audio`、`--screenshot`（适配 MapLibre GL / WebGL / DOM 混合页），自动探测本地 `chrome-headless-shell` 与 `ffmpeg`。

---

## 快速安装

### 方式一：通过 `skills` CLI 安装（推荐）
```bash
npx skills add DannyLoyal/code-history-video
```

### 方式二：手动克隆到全局 Skills 目录
```bash
# Antigravity / Claude Code / Codex 通用目录
git clone https://github.com/DannyLoyal/code-history-video.git ~/.agents/skills/code-history-video
```

安装完成后，在任意支持 Agent Skills 的编程代理（Antigravity、Claude Code、Codex、Cursor 等）中直接发起对话即可触发，例如：
> 「用 `code-history-video` 按 B 轨制作一条 3 分半的《假如郑和舰队没有停航》」

---

## 工具脚本快速体验

```bash
# 1. 验证自带示例时间轴（无需第三方依赖）
python scripts/check_timeline.py examples/sample-timeline.json

# 2. 对已有成片跑量化门禁并生成 4x3 带时间码接触表（需 numpy + Pillow + ffmpeg）
python scripts/film_gate.py path/to/video.mp4 --track B --out qa/contact-sheet.jpg

# 3. 用 CDP 渲染器对实现 window.__SEEK__(t) 的网页项目抽帧或出片（需 Node 22+）
node scripts/render_cdp.mjs --project path/to/project --stills "1.0,5.5" --out qa/stills
node scripts/render_cdp.mjs --project path/to/project --out out/final.mp4 --fps 30 --audio out/score.wav
```

---

## 目录结构

```text
code-history-video/
├── SKILL.md                               # 总控调度协议（赛道路由 / 红线 / 门控流水线）
├── LEARNINGS.md                           # Phase 6 片后经验与组件回流日志
├── LICENSE                                # MIT License
├── README.md
├── examples/
│   └── sample-timeline.json               # 符合契约的可运行示例 timeline.json
├── references/
│   ├── contracts.md                       # 跨模型唯一数据契约（timeline / theme / beats / CDP）
│   ├── component-kit-and-qa.md            # 10 大代码组件规范、底图投影铁律与量化门禁标尺
│   └── multi-agent-orchestration.md       # Antigravity + Claude + Codex + DSH 分层协同剧本
└── scripts/
    ├── check_timeline.py                  # Phase 1 时间轴静态校验脚本
    ├── film_gate.py                       # Phase 5 成片量化门禁 + 4x3 接触表生成器
    └── render_cdp.mjs                     # 通用 CDP 高速逐帧渲染器（Canvas / MapLibre / DOM）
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
