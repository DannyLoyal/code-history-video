import React from 'react';
import {theme} from '../theme';
import {mapScaleBar, type MapCamera} from './MapLayer';

export const TacticalMapHUD: React.FC<{chapter: string; camera: MapCamera}> = ({chapter, camera}) => {
  const bar = mapScaleBar(camera);
  return <div style={{position: 'absolute', inset: 0, bottom: theme.canvas.bottomSafePx, color: theme.colors.textPrimary, fontFamily: theme.fonts.body, pointerEvents: 'none'}}>
    <div style={{position: 'absolute', top: theme.canvas.marginY, left: theme.canvas.marginX, borderLeft: `4px solid ${theme.colors.primaryFaction}`, padding: '12px 18px', background: theme.colors.hudBg, fontSize: theme.typeScale.hudLabelPx}}>
      {theme.track} 轨 · {chapter}
      <div style={{marginTop: 8, color: theme.colors.textMuted, fontSize: 16}}>无国界示意底图 / SCHEMATIC</div>
    </div>
    <div style={{position: 'absolute', right: theme.canvas.marginX, top: theme.canvas.marginY, padding: '16px 20px', background: theme.colors.hudBg, fontFamily: theme.fonts.mono, fontVariantNumeric: 'tabular-nums', textAlign: 'right'}}>
      <div style={{fontSize: 24}}>缩放 ×{camera.zoom.toFixed(2)}</div>
      <div style={{fontSize: 16, color: theme.colors.textMuted, marginTop: 12}}>中心纬度 {camera.lat.toFixed(1)}° · {bar.km.toLocaleString('en-US')} KM</div>
      <div style={{marginTop: 8, marginLeft: 'auto', width: bar.px, height: 9, border: `2px solid ${theme.colors.textPrimary}`, borderTop: 0}}/>
    </div>
  </div>;
};
