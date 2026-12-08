# Remotion A 轨 · 10 秒跨洋地图骨架

以下命令全部在本模板目录执行，即先从仓库根目录运行 `cd templates/remotion-a-track`。需要 Node.js 22+、npm，门禁另需 Python、NumPy、Pillow 与 FFmpeg。

1. 安装并启动：

   ```sh
   npm install
   npm run typecheck
   npm run studio
   ```

2. 素材与节拍：无需任何素材即可预览内置示意 GeoJSON；它不是历史地图，不可作为史实底图。正式制作时将经核验的历史 GeoJSON 导入 `MapLayer.tsx` 并传入 `land`；海岸线 TopoJSON 可通过 `topojson-client` 的 `feature()` 转换为 FeatureCollection 后传入。不要使用现代国界替代历史疆界。可把本地配乐放在 `public/bgm.wav`，生成节拍：

   ```sh
   python ../../scripts/audio_gate.py beats public/bgm.wav --fps 30 --out src/beats.ts
   ```

   内置节拍是 120 BPM 示范表，默认开场无音轨。需要配乐时，在 `S1Opening.tsx` 的 `AbsoluteFill` 内添加 Remotion 的 `<Audio src={staticFile('bgm.wav')} />`，并从 `remotion` 导入 `Audio, staticFile`。`Root.tsx` 从节拍表传入落点；音频换 fps 后需按相同 fps 重新提取。仅抽节拍不会自动加入音轨。

3. 渲染与门禁：

   ```sh
   npm run still
   npm run render
   python ../../scripts/film_gate.py out/opening.mp4 --track A --out out/contact-sheet.jpg
   ```

输出均相对本模板：`out/opening.png`、`out/opening.mp4`、`out/contact-sheet.jpg`。从仓库根目录启动可使用 `npm --prefix templates/remotion-a-track run studio`（render/still 同理）；根目录门禁命令为 `python scripts/film_gate.py templates/remotion-a-track/out/opening.mp4 --track A --out templates/remotion-a-track/out/contact-sheet.jpg`。

`theme.ts`、`types.ts`、`beats.ts` 对齐 `../../references/contracts.md`。所有动画由帧号驱动，支持乱序逐帧渲染；没有计时器、CSS 动画或随机数。投影以相机经度旋转跨日界线；比例尺表示相机中心纬度的 Mercator 水平距离，球形地球半径 6371.0088 km，并非全图任意位置的等距保证。`fixPolygonWinding()` 独立处理 Polygon/MultiPolygon 及洞，`land-clip` 只裁剪陆上着色，海上航线不裁剪。多实例需传不同 `clipId`。

现实底注底边为 y=948px；HUD 和印章均在 y=970px 以上。示例提供 1.7→1 的砸屏与落点后 6 帧震动。系统字体无网络依赖；跨设备逐像素复现应安装并统一同一字体。10 秒演示只用于验证组件，正式成片仍需实际音轨、历史底图和逐镜审阅；门禁结果不预设通过。
