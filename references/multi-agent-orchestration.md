# 多模型分层协同调度剧本（v1.2）

本剧本定义**与具体模型版本解耦**的架构分层协作协议：正文全部按**能力角色**描述，末尾集中维护「当前默认模型映射表」与可选本地 CLI 调用模板。未来任意模型换代，只需修改末尾一张表即可。

---

## 一、能力角色分层矩阵（按架构层级切分，不按前后半段镜头切分）

| 能力角色 | 选型画像 | 独占职责与产出 | 禁止事项 |
| :--- | :--- | :--- | :--- |
| **`Orchestrator`（总控架构师）** | 主对话代理 | 选题定调、`contracts.md` 落地、档位选择（Demo / 快产 / 精品）、任务切片、写隔离裁决、门禁验收与局部微调 | 禁止自己手写数百行场景与引擎样板代码 |
| **`Creative & Review`（首席导演 / 主美 / 盲审）** | 审美、叙事与多模态识图最强模型 | 爆款脚本、`storyboard.md`、`timeline.json`、三方向静帧原型、**`src/theme.ts`**、电影级 HUD/小剧场 SVG 组件、**1–2 个高潮标杆镜**、封面构图与 **Phase 5 独立盲审** | 不写大规模 GIS 清洗、底层投影数学或长片 CDP 渲染脚手架 |
| **`Engineering`（首席工程 / 底座 / 全片组装）** | 长上下文工程稳定性最高模型 | 基于 `templates/` 搭建引擎底座、GeoJSON/DEM 投影与环绕修正、相机/战线插值、`beats.ts`/音效合成、**严格复用 `theme.ts` 与组件组装全片其余场景**、运行音画门禁与并发出片 | 禁止脱离 `src/theme.ts` 自行发明配色与排版 |
| **`Fact-Checker`（短命并发考据助理）** | 低延迟轻量模型（2–4 路只读并发） | 并发查史实年表、经纬度、部队番号、多音字表、B站标题与评论区互动梗 | 严禁并发写同一文件；不复用常驻会话 |

> **为什么坚持“分层切分”而非“工程写前半段 / 主美写后半段”？**
> 按镜头前后段切给不同模型，极易造成“前半片工程师图表风、后半片美术生卡片风”的割裂。由 `Creative` 定死 `theme.ts` + 视觉 HUD 组件 + 1–2 个高潮标杆镜，再由 `Engineering` 严格消费同一套组件组装全片，视觉一致性与代码稳健度同时拉满。

---

## 二、三档协作策略（避免小任务过度编排）

1. **Demo 快速验证模式（15–30s 样片）**：
   - **单代理直出**（直接拷贝 `templates/` 骨架改 1–2 个场景），不拆多模型、不跑 Phase 2 三方向静帧、不派独立盲审，仅跑 `film_gate.py` 抽 4×3 接触表快速确认方向。
2. **A 轨系列快产通道（已锁模板第 2 期起）**：
   - `Fact-Checker` 查史实坐标 → `Orchestrator` / `Creative` 写 `timeline.json` → `Engineering` 单路按现成模板出片 → `film_gate.py --track A` + `audio_gate.py check` 通过即交付。
3. **B / C / D 轨精品全流程**：
   - **Phase 2–3（并行写隔离）**：
     - `Creative` 独占：`docs/storyboard.md`、`timeline.json`、`src/theme.ts`、`src/kit/HudCards.*`、`src/kit/Illustrations.*`
     - `Engineering` 独占：`src/engine/*`、`src/data/*`、`src/kit/MapLayer.*`、`scripts/*`
   - **Phase 4（先标杆后批量，严格按文件隔离）**：
     - `Creative` 独占：1–2 个视觉高潮标杆镜（如 `src/scenes/S_Climax.*`、`src/scenes/S_Ending.*`）与 `qa/cover` 构图
     - `Engineering` 独占：其余所有数据驱动场景与 `src/Root.tsx` / `index.html` 汇总入口
   - **Phase 5（独立盲审）**：
     - 启用**全新只读会话**的 `Creative & Review` 代理，任务书中**只给绝对路径**（`<项目>/qa/contact-sheet.jpg`、`<项目>/qa/cover.jpg`、`<项目>/storyboard.md`、音画门禁输出），不给制作过程日志；要求先读两张图再按“六种做坏方式 + 地图边界合规 + 底部 110px 安全区 + 封面缩略图可读性”输出 P0/P1 清单至 `qa/review.md`。

---

## 三、任务书精简契约与异常处理

- **任务书四要素**：① 明确独占可写文件清单；② 指向 `references/contracts.md`（或项目 `src/theme.ts`、`timeline.json`）；③ 明确自检命令（`npx tsc --noEmit`、`check_timeline.py` 或 `--stills` 单帧抽查）；④ 精简回报格式。
- **超时与异常处理**：子代理超时或失败时先读日志定位卡点，将大任务拆小重派，不未经确认由主模型接管手写全部大段代码；开启下一部新片前适时执行 `/compact` 或开新对话控制上下文体积。

---

## 四、当前默认模型映射表与本地脚本适配（模型升级只需改此节）

> 以下为当前参考映射（适用于配备 `antigravity-codex-dsh-desk` 插件的 Windows PowerShell 5.1 环境；在原生 Claude Code / Codex / Cursor 等环境中，可按同等角色映射直接调用各自子代理）。

| 能力角色 | 默认后端脚本 | 默认模型参数（可按需替换） | 备注 |
| :--- | :--- | :--- | :--- |
| **`Creative & Review`** | `run-claude-agent.ps1` | `-Model "claude-opus-5-5[1m]" -ReasoningEffort "high"` | 盲审时切 `-Mode "read-only"` 且不传 `-SessionId` |
| **`Engineering`** | `run-codex-sol.ps1` | `-Model "gpt-6.1-sol" -ReasoningEffort "high" -SkipGitRepoCheck` | 显式传 `-Model` 防止漂移；`-SkipGitRepoCheck` 兼容非 Git 新项目 |
| **`Fact-Checker`** | `run-dsh-agent.ps1` | `-Model "deepseek-v4.1-flash" -ReasoningEffort "medium" -Mode "read-only"` | 传 `medium` 覆盖默认 `xhigh` 提速；即用即消 |

### PowerShell 5.1 调用模板（脚本目录：`$HOME\.gemini\config\plugins\antigravity-codex-dsh-desk\scripts\`）

```powershell
# Creative & Review（脚本 / theme.ts & HUD / 标杆镜 / 盲审）
powershell -ExecutionPolicy Bypass -File (Join-Path $HOME ".gemini/config/plugins/antigravity-codex-dsh-desk/scripts/run-claude-agent.ps1") `
  -WorkDir "<项目根目录>" -Model "claude-opus-5-5[1m]" -ReasoningEffort "high" `
  -Mode "workspace-write" -TimeoutSec 300 -PromptFile "<任务书.md>" -OutputFile "<回报.md>"

# Engineering（引擎底座 / GIS / 音频 / 全片组装）
powershell -ExecutionPolicy Bypass -File (Join-Path $HOME ".gemini/config/plugins/antigravity-codex-dsh-desk/scripts/run-codex-sol.ps1") `
  -WorkDir "<项目根目录>" -Model "gpt-6.1-sol" -ReasoningEffort "high" `
  -Mode "workspace-write" -SkipGitRepoCheck -TimeoutSec 300 -PromptFile "<任务书.md>" -OutputFile "<回报.md>"

# Fact-Checker（并发只读考据）
powershell -ExecutionPolicy Bypass -File (Join-Path $HOME ".gemini/config/plugins/antigravity-codex-dsh-desk/scripts/run-dsh-agent.ps1") `
  -WorkDir "<项目根目录>" -Model "deepseek-v4.1-flash" -ReasoningEffort "medium" `
  -Mode "read-only" -TimeoutSec 180 -PromptFile "<考据任务.md>" -OutputFile "<结果.md>"
```
