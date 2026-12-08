# C 轨 · 零依赖离线 Canvas + HTML 情报 HUD

双击 `index.html` 即可显示首帧。没有 npm、构建步骤、CDN、外部字体或网络请求；经典 `defer` 脚本支持 `file://`。页面固定为 1920×1080，小窗口等比缩放。手动预览可在浏览器控制台执行 `__SEEK__(4.5)`；页面不会自行播放，便于确定性抓帧。

以下命令从**仓库根目录**执行，需要 Node.js 22+、Chrome/Edge 和 FFmpeg（渲染器会自动发现，也可传 `--chrome` / `--ffmpeg`）：

```sh
node scripts/render_cdp.mjs --project templates/cdp-canvas-c-track --stills "1.0,4.5" --out out/stills
node scripts/render_cdp.mjs --project templates/cdp-canvas-c-track --workers 2 --out out/demo.mp4
python scripts/film_gate.py templates/cdp-canvas-c-track/out/demo.mp4 --track C --out templates/cdp-canvas-c-track/out/contact-sheet.jpg
```

如果当前就在**模板目录**，则使用：

```sh
node ../../scripts/render_cdp.mjs --project . --stills "1.0,4.5" --out out/stills
node ../../scripts/render_cdp.mjs --project . --workers 2 --out out/demo.mp4
python ../../scripts/film_gate.py out/demo.mp4 --track C --out out/contact-sheet.jpg
```

`--out` 相对 `--project`，所以上述两组命令输出到同一模板 `out/` 目录。要保持模板目录干净，可将 `--out` 改为系统临时目录的绝对路径，门禁输入路径也对应调整。并发视频为 8 秒、30fps、240 帧；`--workers 2` 会按整数帧分片拼接。

底层 Canvas 负责深海网格、示意海岸、陆地裁剪战线、补给线、APP-6 简化步兵/装甲军标与动态雷达圈；顶层 HTML 负责左栏情报、进度条、补给约束、右上相机倍率和比例尺、现实引用胶囊。比例尺由 Mercator 相机中心纬度和缩放计算，单位 km（球形地球半径 6371.0088 km）；不保证整个地图等距。军标只示范友方矩形/敌方菱形及兵种图形，不包含完整 APP-6 编码。

`src/theme.js` 字段与 `../../references/contracts.md` 的 `VideoTheme` 对齐。`src/engine.js` 暴露 `__SEEK__(t)`、`__DURATION__ = 8`、`__canvas`、`__ready` 和 `__bootFailed`。调用时刻支持乱序，非有限值会报错，其余值裁到 `[0,8]`；动画全部取决于秒数，没有计时器或随机数。

`__CAPTURE_MODE__ = 'auto'` 故意保留，用于验证渲染器识别可见 HTML 叠层并采用视口截图。成功时日志应包含 `detected HTML/SVG overlay HUD`；也可显式加 `--screenshot`。`--canvas-only` 会丢弃本模板的情报卡和引用胶囊，只适合调试画布层。

关键 HUD 由高度 970px 的容器约束，引用底边为 y=948px，底部 110px 留给平台界面。默认全片无音轨；可使用 `--audio soundtrack.wav`，音频路径同样相对模板目录。所有轮廓、推进距离和事件均为虚构技术示意，不可直接用于真实战役或历史疆界；正式制作请替换经核验的资料并审阅画面。
