# 跨模型强类型数据与渲染契约（Contracts）

本文件是 **Antigravity（主脑）+ Claude CLI（审美/脚本）+ Codex（引擎/批量场景）** 并行协作的**唯一接口真相源**。开工建项目时，直接把以下结构落盘到项目根目录 `timeline.json` 与 `src/theme.ts`，严禁任何子代理私自改字段名。

---

## 一、`timeline.json` 契约（Phase 1 产出，`check_timeline.py` 强校验）

```json
{
  "project": "ming-maritime-1433",
  "title": "假如郑和舰队没有停航",
  "track": "B",
  "fps": 30,
  "width": 1920,
  "height": 1080,
  "themeLock": {
    "style": "深海暗金战术沙盘 + 高对比红印章叙事 HUD",
    "palette": ["#081422", "#1e2b3a", "#c9a43a", "#d7262e", "#e8eef5"]
  },
  "compliance": {
    "basemapSource": "aourednik/historical-basemaps (1492) + world-atlas land-50m clipPath",
    "modernBorderChecked": true,
    "disclaimerIncluded": true
  },
  "audio": {
    "mode": "procedural-synth",
    "source": "public/soundtrack.wav",
    "beatsFile": "src/beats.ts"
  },
  "scenes": [
    {
      "id": "S1",
      "chapter": "壹 · 永不停航",
      "startSec": 0.0,
      "endSec": 12.0,
      "type": "map",
      "subject": "明朝七下西洋航线与刘家港锚地",
      "action": "金色航线从南京沿马六甲向印度洋逐段点亮",
      "camera": "slow-push",
      "title": "1433 · 永不停航",
      "subtitle": "THE FLEET NEVER STOPPED",
      "realityNote": "现实：1433年郑和病逝古里，朝廷下令禁海拆船",
      "components": ["TacticalMapHUD", "ImpactStampAndCitation"],
      "beatFrames": [90, 240]
    }
  ]
}
```

### 字段枚举与强校验规则
- **`track`**：`"A" | "B" | "C" | "D"`
- **`audio.mode`**：`"bgm-beats" | "voiceover-whisper" | "procedural-synth" | "silent"`
- **`scenes[].type`**：
  - `"map"`（地图沙盘/战线/航线主镜头）
  - `"hud"`（分岔双卡/科技树/政策清单/倒计时主镜头）
  - `"illustration"`（拍立得史料/扁平几何小剧场）
  - `"ui"`（桌面 OS/终端/聊天框伪纪录片，D 轨主力）
  - `"title-card"`（纯文字转场卡，全片时长占比必须 `<= 30%`）
- **`scenes[].camera`**：
  - 静止/稳镜头：`"hold"`
  - 推近类（严禁连续 3 镜全部落在此组）：`"slow-push" | "fast-push" | "slam"`
  - 离开/切换类：`"pull-back" | "pan" | "cut"`
- **`scenes[].title`**：屏上主标题，有效字数（去除空格与标点）建议 **`<= 12` 字**。
- **`compliance.modernBorderChecked`**：A/B/C 轨必须为 `true`（D 轨纯无地图 UI 可省略或为 `true`）。

---

## 二、`src/theme.ts` 视觉锁定契约（Phase 2 产出，Claude 定调、Codex 严格消费）

```ts
export interface VideoTheme {
  track: 'A' | 'B' | 'C' | 'D';
  canvas: {
    width: 1920;
    height: 1080;
    fps: number;
    /** 底部安全区高度（px）：关键 HUD 与图表严禁侵入 y > height - bottomSafePx */
    bottomSafePx: 110;
    /** 四周通用内边距 */
    marginX: 72;
    marginY: 48;
  };
  colors: {
    ocean: string;        // 如 '#081422'（避开 Hue 235-300 紫蓝 AI 味）
    landBase: string;     // 如 '#1e2b3a'（与 ocean 保持 >=12% L* 亮度差）
    coastline: string;    // 如 '#415a75'
    primaryFaction: string;
    secondaryFaction: string;
    accent: string;       // 强调红/金（印章、高潮标题竖条）
    hudBg: string;        // 半透明毛玻璃底色
    textPrimary: string;
    textMuted: string;
  };
  fonts: {
    display: string;      // 主标题（思源宋体/中宋/粗黑）
    body: string;         // 正文与底部现实栏
    mono: string;         // 等宽数字（tabular-nums 防抖）
    quote: string;        // 帝王/人物台词或印章
  };
  typeScale: {
    titlePx: number;      // 48–64
    subtitlePx: number;   // 16–22
    realityPx: number;    // 22–26
    hudLabelPx: number;   // 18–22
  };
}
```

---

## 三、`src/beats.ts` 音频节拍契约（A 轨必填，B/C 轨可选）

```ts
export interface BeatMarker {
  frame: number;
  sec: number;
  kind: 'beat' | 'downbeat' | 'drop' | 'sfx-stamp' | 'sfx-ping' | 'tape-stop';
  label?: string;
}

export const BPM = 128;
export const BEATS: BeatMarker[] = [
  // 由音频分析脚本或程序化配乐脚本生成，所有转场与砸屏印章对齐此处 frame
];
```

---

## 四、通用 Scene 组件接口（Remotion A/B 轨）

所有场景组件放在 `src/scenes/<id>.tsx`，统一接收最小契约 props，内部完全依赖 `useCurrentFrame()` 与 `theme`：

```ts
export interface HistorySceneProps {
  sceneId: string;
  durationInFrames: number;
  fps: number;
  title?: string;
  subtitle?: string;
  realityNote?: string;
  beatFrames?: number[];
}
```

---

## 五、CDP 确定性帧渲染契约（Canvas 2D / MapLibre C 轨与 D 轨）

使用本 Skill 自带的 `scripts/render_cdp.mjs` 渲染 HTML5 Canvas / MapLibre 页面时，页面入口 `index.html` 必须向 `window` 暴露以下确定性接口：

```ts
declare global {
  interface Window {
    /** 资源（底图/字体/贴图）全部加载完毕后置为 true */
    __ready: boolean;
    /** 启动失败时的可读错误信息（非空会立刻中断渲染） */
    __bootFailed?: string;
    /** 视频总时长（秒） */
    __DURATION__: number;
    /** 确定性跳转并完成该时刻画面绘制（支持 async，如等待 MapLibre idle） */
    __SEEK__: (sec: number) => void | Promise<void>;
    /** 可选：指定直采的 Canvas 元素 */
    __canvas?: HTMLCanvasElement;
    /**
     * 可选：抓帧模式声明（默认 'auto'）
     * - 'auto'：检测到 Canvas 以外存在可见 HTML/SVG 叠层 HUD 时自动走 CDP 视口截图（防止丢 HUD），仅纯画布走 Canvas 直采
     * - 'screenshot'：强制走 CDP 完整视口截图（推荐 Canvas + HTML HUD / MapLibre 混合页）
     * - 'canvas'：强制走 Canvas 2D 直采 PNG（纯画布高速模式）
     */
    __CAPTURE_MODE__?: 'auto' | 'screenshot' | 'canvas';
  }
}
```

> **向后兼容**：`render_cdp.mjs` 同时兼容旧式 Canvas 引擎的 `window.__total` + `window.prepare(t)` + `window.renderFrame(t)`，但新项目一律实现上述精简版 `window.__SEEK__(t)` + `window.__DURATION__`。
