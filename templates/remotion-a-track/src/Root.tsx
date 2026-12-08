import React from 'react';
import {Composition} from 'remotion';
import {theme} from './theme';
import {BEATS} from './beats';
import {S1Opening} from './scenes/S1Opening';

export const Root: React.FC = () => (
  <Composition
    id="Opening"
    component={S1Opening}
    durationInFrames={theme.canvas.fps * 10}
    fps={theme.canvas.fps}
    width={theme.canvas.width}
    height={theme.canvas.height}
    defaultProps={{
      sceneId: 'S1', durationInFrames: theme.canvas.fps * 10, fps: theme.canvas.fps,
      title: '若航线跨过太平洋', subtitle: 'A DIFFERENT HORIZON · SCHEMATIC DEMO',
      realityNote: '现实：本片仅为技术示意；轮廓与航线不代表历史疆界。',
      beatFrames: BEATS.filter(b => b.kind === 'drop' || b.kind === 'downbeat').map(b => b.frame),
    }}
  />
);
