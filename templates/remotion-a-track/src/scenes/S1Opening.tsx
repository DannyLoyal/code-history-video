import React from 'react';
import {AbsoluteFill, interpolate, useCurrentFrame} from 'remotion';
import {theme} from '../theme';
import {BEATS, BPM} from '../beats';
import type {HistorySceneProps} from '../types';
import {MapLayer, type MapCamera} from '../kit/MapLayer';
import {TacticalMapHUD} from '../kit/TacticalMapHUD';
import {ImpactStampAndCitation} from '../kit/ImpactStampAndCitation';

export const S1Opening: React.FC<HistorySceneProps> = ({sceneId, durationInFrames, fps, title = '若航线跨过太平洋', subtitle = 'A DIFFERENT HORIZON', realityNote = '现实：示意轮廓与航线不代表历史疆界。', beatFrames}) => {
  const frame = useCurrentFrame();
  // sec is authoritative when reusing a beats file at another output fps.
  const markers = beatFrames?.length ? beatFrames : BEATS.map(b => Math.round(b.sec * fps));
  const previousBeat = [...markers].reverse().find(f => f <= frame) ?? -fps;
  const pulse = Math.max(0, 1 - (frame - previousBeat) / (fps * 0.18));
  const progress = Math.min(1, Math.max(0, frame / Math.max(1, durationInFrames - 1)));
  const camera: MapCamera = {lon: 155 + progress * 35, lat: 32, zoom: 1 + progress * 0.28};
  const impactFrame = beatFrames?.find(f => f > 0) ?? Math.round((BEATS.find(b => b.kind === 'drop')?.sec ?? 2) * fps);
  return <AbsoluteFill style={{background: theme.colors.ocean, overflow: 'hidden'}}>
    <MapLayer camera={camera} progress={progress} pulse={pulse}/>
    <TacticalMapHUD chapter={`${sceneId} · 跨洋设想`} camera={camera}/>
    <div style={{position: 'absolute', top: 210, left: theme.canvas.marginX, maxWidth: 960, color: theme.colors.textPrimary, fontFamily: theme.fonts.display, opacity: interpolate(frame, [0, 10], [0.7, 1], {extrapolateRight: 'clamp'}), borderLeft: `6px solid ${theme.colors.accent}`, paddingLeft: 26}}>
      <div style={{fontSize: theme.typeScale.titlePx, fontWeight: 900, lineHeight: 1.3}}>{title}</div>
      <div style={{fontSize: theme.typeScale.subtitlePx, letterSpacing: '0.18em', marginTop: 16, color: theme.colors.textMuted}}>{subtitle}</div>
      <div style={{fontSize: 18, fontFamily: theme.fonts.mono, marginTop: 22, color: theme.colors.primaryFaction}}>DEMO / {BPM} BPM / {(frame / fps).toFixed(2)} s</div>
    </div>
    <ImpactStampAndCitation impactFrame={impactFrame} stamp="跨洋设想" realityNote={realityNote}/>
  </AbsoluteFill>;
};
