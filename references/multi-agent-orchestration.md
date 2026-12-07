# 多模型分层协同调度剧本（v1.1）

本剧本适配本地 `antigravity-codex-dsh-desk` 插件脚本（位于 `$HOME\.gemini\config\plugins\antigravity-codex-dsh-desk\scripts\`），在 Windows PowerShell 5.1 下直接调用。

---

## 一、角色分层矩阵（按架构层级分工，不按前后半段镜头切分）

| 代理 | 推荐模型参数 | 独占职责与产出 | 禁止事项 |
| :--- | :--- | :--- | :--- |
| **Antigravity（主脑）** | 当前主对话模型 | 选题定调、`contracts.md` 落地、任务切片、写隔离裁决、门禁验收与最终局部微调 | 禁止自己手写数百行场景与引擎样板代码 |
| **Claude CLI（首席导演 / 主美 / 盲审）** | `-Model claude-opus-5-5[1m] -ReasoningEffort high` | 爆款脚本、`storyboard.md`、`timeline.json`、三方向静帧原型、**`src/theme.ts`**、电影级 HUD/小剧场 SVG 组件、**1–2 个高潮标杆镜**、封面构图与 **Phase 5 独立盲审** | 不写大规模 GIS 清洗、底层投影数学或长片 CDP 渲染脚手架 |
| **Codex（首席工程 / 底座 / 全片组装）** | `-Model gpt-6.1-sol -ReasoningEffort high -SkipGitRepoCheck` *(显式覆盖面板默认 `gpt-6.2-sol`，并兼容非 Git 新项目目录)* | Remotion/Canvas/MapLibre 引擎底座、GeoJSON/DEM 投影与环绕修正、相机/战线插值、`beats.ts`/音效合成、**严格复用 Claude 的 `theme.ts` 与组件组装全片其余场景**、运行门禁与出片 | 禁止脱离 `src/theme.ts` 自行发明配色与排版 |
| **DSH（短命并行考据助理）** | `-Model deepseek-v4.1-flash -ReasoningEffort medium -Mode read-only` *(覆盖面板 `xhigh`，提速省时)* | 2–4 路并发查史实年表、经纬度、部队番号、多音字表、B站标题与评论区互动梗 | 严禁并发写同一文件；不传 `-SessionId` 复用常驻 |

> **为什么改为“分层切分”而非“Codex 写 S1..S4 / Claude 写 S5..S8”？**
> 按时间前后半段切给不同模型，极易造成“前半片工程师图表风、后半片美术生卡片风”的割裂。由 Claude 定死 `theme.ts` + 视觉 HUD 组件 + 1–2 个高潮标杆镜，再由 Codex 严格消费同一套组件组装全片，视觉一致性与代码稳健度同时拉满。

---

## 二、标准 PowerShell 5.1 调用模板

### 1. 派发 Claude CLI `opus5.5`（脚本 / 美术原型 / `theme.ts` & HUD / 标杆镜 / 盲审）
```powershell
powershell -ExecutionPolicy Bypass -File (Join-Path $HOME ".gemini/config/plugins/antigravity-codex-dsh-desk/scripts/run-claude-agent.ps1") `
  -WorkDir "<项目根目录>" `
  -Model "claude-opus-5-5[1m]" `
  -ReasoningEffort "high" `
  -Mode "workspace-write" `
  -TimeoutSec 300 `
  -PromptFile "<任务书.md>" `
  -OutputFile "<回报文件.md>"
```
> **Phase 5 独立盲审模式**：
> - 把 `-Mode` 改为 `"read-only"`，不传 `-SessionId`（确保全新盲审视角）；
> - 任务书中**只提供绝对路径**：`<项目>/qa/contact-sheet.jpg`、`<项目>/qa/cover.jpg`、`<项目>/storyboard.md` 与 `film_gate.py` 输出，不提供制作过程日志；
> - 要求必须先读取两张图片，再按“六种做坏方式 + 地图边界合规 + 底部 110px 安全区 + 封面缩略图可读性”打分并列出“必须修（P0）/ 建议修（P1）”（明确写出接触表里的 `#编号` 与秒数），回报由主脑写入 `<项目>/qa/review.md`。

### 2. 派发 Codex `gpt-6.1-sol-high`（引擎底座 / GIS / 音频 / 全片组装）
```powershell
powershell -ExecutionPolicy Bypass -File (Join-Path $HOME ".gemini/config/plugins/antigravity-codex-dsh-desk/scripts/run-codex-sol.ps1") `
  -WorkDir "<项目根目录>" `
  -Model "gpt-6.1-sol" `
  -ReasoningEffort "high" `
  -Mode "workspace-write" `
  -SkipGitRepoCheck `
  -TimeoutSec 300 `
  -PromptFile "<任务书.md>" `
  -OutputFile "<回报文件.md>"
```

### 3. 派发 DSH（只读并发考据 / 文本辅助）
```powershell
powershell -ExecutionPolicy Bypass -File (Join-Path $HOME ".gemini/config/plugins/antigravity-codex-dsh-desk/scripts/run-dsh-agent.ps1") `
  -WorkDir "<项目根目录>" `
  -Model "deepseek-v4.1-flash" `
  -ReasoningEffort "medium" `
  -Mode "read-only" `
  -TimeoutSec 180 `
  -PromptFile "<考据任务.md>" `
  -OutputFile "<考据结果.md>"
```

---

## 三、并发写隔离与防卡死规范

1. **阶段内写隔离边界**：
   - **Phase 2–3（可并行提速）**：
     - `Claude` 独占：`docs/storyboard.md`、`timeline.json`、`src/theme.ts`、`src/kit/HudCards.*`、`src/kit/Illustrations.*`
     - `Codex` 独占：`src/engine/*`、`src/data/*`、`src/kit/MapLayer.*`、`scripts/*`
   - **Phase 4（先标杆后批量，或严格按文件隔离）**：
     - `Claude` 独占：1–2 个视觉高潮标杆镜（如 `src/scenes/S_Climax.*`、`src/scenes/S_Ending.*`）与 `qa/cover` 构图
     - `Codex` 独占：其余所有数据驱动场景与 `src/Root.tsx` / `index.html` 汇总入口
   - 任何同时运行的代理**绝不触碰同一个文件**。
2. **A 轨快产单路模式**：
   - 同系列第 2 期起的 A 轨霓虹卡点片，跳过多模型重度编排：DSH 核查史实坐标 → 主脑/Claude 定 `timeline.json` → Codex 单路按现成模板出片 → `film_gate.py --track A` 门禁通过即交付。
3. **任务书精简契约（四要素缺一不可）**：
   - ① 明确独占可写文件清单；
   - ② 指向 `references/contracts.md`（或项目 `src/theme.ts`、`timeline.json`）；
   - ③ 明确自检命令（`npx tsc --noEmit`、`python .../check_timeline.py` 或 `--stills` 单帧抽查）；
   - ④ 精简回报格式（改动文件、校验结果、未决风险）。
4. **超时与上下文卫生**：
   - 子代理超时或失败时先读输出日志定位卡点，拆小任务重派，不未经确认由主模型接管手写全部大段代码；
   - 主对话若已累计较多截图或多轮长输出，在开启下一部新片前提醒用户执行 `/compact` 或新开对话。
