/* Classic script on purpose: works under file:// without module/CORS or a CDN. */
(function () {
  'use strict';
  /** @typedef {{track:'A'|'B'|'C'|'D', canvas:{width:1920,height:1080,fps:number,bottomSafePx:110,marginX:72,marginY:48}, colors:{ocean:string,landBase:string,coastline:string,primaryFaction:string,secondaryFaction:string,accent:string,hudBg:string,textPrimary:string,textMuted:string}, fonts:{display:string,body:string,mono:string,quote:string}, typeScale:{titlePx:number,subtitlePx:number,realityPx:number,hudLabelPx:number}}} VideoTheme */
  /** @type {VideoTheme} */
  const theme = {
    track: 'C',
    canvas: {width: 1920, height: 1080, fps: 30, bottomSafePx: 110, marginX: 72, marginY: 48},
    colors: {
      ocean: '#081422', landBase: '#1e2b3a', coastline: '#415a75',
      primaryFaction: '#c9a43a', secondaryFaction: '#d7262e', accent: '#d7262e',
      hudBg: 'rgba(8,20,34,0.88)', textPrimary: '#e8eef5', textMuted: '#9cabb9',
    },
    fonts: {
      display: '"Noto Sans CJK SC", "Microsoft YaHei", sans-serif',
      body: '"Noto Sans CJK SC", "Microsoft YaHei", sans-serif',
      mono: '"DejaVu Sans Mono", Consolas, monospace',
      quote: '"Noto Serif CJK SC", "SimSun", serif',
    },
    typeScale: {titlePx: 60, subtitlePx: 20, realityPx: 24, hudLabelPx: 20},
  };
  Object.values(theme).forEach(value => {if (typeof value === 'object') Object.freeze(value);});
  window.videoTheme = Object.freeze(theme);
}());
