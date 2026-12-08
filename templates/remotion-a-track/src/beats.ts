export interface BeatMarker {
  frame: number;
  sec: number;
  kind: 'beat' | 'downbeat' | 'drop' | 'sfx-stamp' | 'sfx-ping' | 'tape-stop';
  label?: string;
}

// Demonstration only: 120 BPM at 30 fps; replace using audio_gate.py beats.
export const BPM = 120;
export const BEATS: BeatMarker[] = Array.from({length: 20}, (_, i) => ({
  frame: i * 15,
  sec: i * 0.5,
  kind: i === 4 ? 'drop' : i % 4 === 0 ? 'downbeat' : 'beat',
  ...(i === 4 ? {label: '跨洋设想'} : {}),
}));
