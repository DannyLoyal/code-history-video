import React from 'react';
import {interpolate, useCurrentFrame} from 'remotion';
import {theme} from '../theme';

export const ImpactStampAndCitation: React.FC<{impactFrame: number; stamp: string; realityNote: string}> = ({impactFrame, stamp, realityNote}) => {
  const local = useCurrentFrame() - impactFrame;
  const scale = interpolate(local, [0, 8], [1.7, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
  const shake = local >= 0 && local < 6 ? [8, -6, 4, -3, 2, -1][Math.floor(local)] : 0;
  const note = realityNote.startsWith('现实：') ? realityNote : `现实：${realityNote}`;
  return <>
    {local >= 0 && <div style={{position: 'absolute', right: 180, top: 650, padding: '20px 28px', border: `5px double ${theme.colors.accent}`, color: theme.colors.accent, fontFamily: theme.fonts.quote, fontWeight: 900, fontSize: 54, background: theme.colors.hudBg, transform: `translate(${shake}px, ${-shake / 2}px) rotate(-7deg) scale(${scale})`, transformOrigin: 'center'}}>{stamp}</div>}
    <div style={{position: 'absolute', bottom: theme.canvas.bottomSafePx + 22, left: theme.canvas.marginX, right: theme.canvas.marginX, display: 'flex', justifyContent: 'center'}}>
      <div style={{maxWidth: '100%', boxSizing: 'border-box', padding: '13px 28px', borderRadius: 40, border: `1px solid ${theme.colors.coastline}`, background: theme.colors.hudBg, color: theme.colors.textPrimary, fontFamily: theme.fonts.body, fontSize: theme.typeScale.realityPx, lineHeight: 1.4}}>{note}</div>
    </div>
  </>;
};
