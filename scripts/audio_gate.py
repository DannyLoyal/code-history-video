#!/usr/bin/env python3
"""Extract beat markers or check audio with FFmpeg and NumPy only.

No ffprobe or FFmpeg loudness filters are used. Check reads bounded PCM chunks;
beats keeps mono 22050 Hz audio in memory. Full FFmpeg uses float PCM; stripped
Remotion builds can fall back to streamed 24-bit WAV without temporary files.
LUFS is an approximation (stereo downmix, no channel layout / true-peak meter).
Beat/downbeat/drop labels are deterministic musical heuristics, not annotations.
"""

import argparse
from collections import deque
import json
import math
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import threading

try:
    import numpy as np
except ImportError:
    np = None


CHECK_RATE = 48000
BEAT_RATE = 22050
HOP = 512
WINDOW = 1024
PCM_CHUNK = 38400
CLIP_LEVEL = 1.0 - 1.0 / 32768.0


class NoAudioError(RuntimeError):
    """A valid input has no selected audio stream."""


def search_roots(source):
    seen = set()
    for origin in (Path(source).resolve().parent, Path.cwd(), Path(__file__).resolve().parent):
        for root in (origin, *origin.parents):
            key = os.path.normcase(str(root))
            if key not in seen:
                seen.add(key)
                yield root


def discover_ffmpeg(explicit, source):
    """CLI > environment > ancestor shared bins > PATH > Remotion packages."""
    def resolve(candidate):
        if not candidate:
            return None
        path = Path(candidate).expanduser()
        if path.is_file():
            return str(path.resolve())
        return shutil.which(str(candidate))

    for name, candidate in (("--ffmpeg", explicit), ("FFMPEG_PATH", os.environ.get("FFMPEG_PATH"))):
        if candidate is not None:
            found = resolve(candidate)
            if found:
                return found
            raise FileNotFoundError(f"{name} 指定的 ffmpeg 不存在：{candidate}")
    executable = "ffmpeg.exe" if os.name == "nt" else "ffmpeg"
    roots = list(search_roots(source))
    for root in roots:
        found = resolve(root / "_shared" / "bin" / executable)
        if found:
            return found
    found = shutil.which("ffmpeg")
    if found:
        return found
    patterns = (f"node_modules/@remotion/compositor-*/{executable}",
                f"node_modules/.pnpm/@remotion+compositor-*/node_modules/@remotion/compositor-*/{executable}")
    for root in roots:
        for pattern in patterns:
            for found in sorted(root.glob(pattern)):
                if found.is_file():
                    return str(found.resolve())
        # Bounded to sibling project packages; never recursively scan a drive.
        try:
            children = sorted(root.iterdir(), key=lambda path: str(path).casefold())
            for child in children:
                if child.is_dir() and child.name not in {"node_modules", ".git"}:
                    for pattern in patterns:
                        for found in sorted(child.glob(pattern)):
                            if found.is_file():
                                return str(found.resolve())
        except OSError:
            continue
    raise FileNotFoundError("找不到 ffmpeg；请用 --ffmpeg、FFMPEG_PATH、祖先 _shared/bin/、PATH 或 Remotion 缓存。")


def pcm_output(ffmpeg):
    """Prefer lossless float; trimmed compositor builds may only encode integer PCM."""
    def listing(flag):
        result = subprocess.run([ffmpeg, "-hide_banner", flag], capture_output=True, check=False)
        if result.returncode:
            raise RuntimeError("无法查询 ffmpeg 能力：" + result.stderr.decode("utf-8", "replace")[-2000:])
        return result.stdout.decode("utf-8", "replace")

    encoders, muxers = listing("-encoders"), listing("-muxers")
    if re.search(r"\bpcm_f32le\b", encoders) and re.search(r"\bf32le\b", muxers):
        return "pcm_f32le", "f32le"
    if not re.search(r"\bwav\b", muxers):
        raise RuntimeError("ffmpeg 缺少 f32le 和 WAV 输出，请提供带 PCM 输出的构建。")
    for encoder in ("pcm_s24le", "pcm_s16le"):
        if re.search(r"\b" + encoder + r"\b", encoders):
            return encoder, "wav"
    raise RuntimeError("ffmpeg 缺少可用的 PCM 音频编码器。")


def read_exact(stream, count):
    pieces = []
    remaining = count
    while remaining:
        piece = stream.read(remaining)
        if not piece:
            break
        pieces.append(piece)
        remaining -= len(piece)
    return b"".join(pieces)


def read_wav_header(stream, rate, channels):
    """Read RIFF/WAVE chunks on a pipe, including extensible PCM and unknown sizes."""
    header = read_exact(stream, 12)
    if len(header) != 12 or header[:4] not in (b"RIFF", b"RF64") or header[8:] != b"WAVE":
        raise RuntimeError("ffmpeg 未输出有效 WAV 流。")
    fmt = None
    while True:
        header = read_exact(stream, 8)
        if len(header) != 8:
            raise RuntimeError("WAV 缺少音频数据。")
        tag, size = struct.unpack("<4sI", header)
        if tag == b"data":
            if fmt is None:
                raise RuntimeError("WAV data 之前缺少 fmt 块。")
            return (*fmt, None if size == 0xFFFFFFFF else size)
        if size > 16 * 1024 * 1024:
            raise RuntimeError("异常 WAV 头块大小。")
        data = read_exact(stream, size + (size & 1))
        if len(data) != size + (size & 1):
            raise RuntimeError("WAV 头不完整。")
        if tag == b"fmt ":
            if size < 16:
                raise RuntimeError("WAV fmt 块不完整。")
            kind, actual_channels, actual_rate, _, align, bits = struct.unpack("<HHIIHH", data[:16])
            if kind == 0xFFFE and size >= 40:
                kind = struct.unpack("<H", data[24:26])[0]
            if actual_channels != channels or actual_rate != rate or align != channels * (bits // 8):
                raise RuntimeError("ffmpeg 输出的 PCM 采样率/声道数不符。")
            if (kind, bits) not in {(1, 16), (1, 24), (1, 32), (3, 32)}:
                raise RuntimeError(f"不支持的 WAV PCM 格式：{kind}/{bits}")
            fmt = (kind, bits)


def pcm_array(raw, bits, kind, channels):
    if kind == 3:
        values = np.frombuffer(raw, dtype="<f4")
    elif bits == 24:
        octets = np.frombuffer(raw, dtype=np.uint8).reshape(-1, 3).astype(np.int32)
        integers = octets[:, 0] | (octets[:, 1] << 8) | (octets[:, 2] << 16)
        values = ((integers ^ 0x800000) - 0x800000).astype(np.float32) / 8388608.0
    else:
        values = np.frombuffer(raw, dtype="<i2" if bits == 16 else "<i4").astype(np.float32)
        values /= float(2 ** (bits - 1))
    if not np.isfinite(values).all():
        raise RuntimeError("音轨包含 NaN/Infinity PCM 样本。")
    return values.reshape(-1, channels)


def decode_pcm(ffmpeg, source, rate, channels, chunk_frames=PCM_CHUNK, output=None):
    """Yield float32 chunks. Drain stderr concurrently; always reap the child."""
    codec, container = output or pcm_output(ffmpeg)
    command = [ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-i", str(source),
               "-map", "0:a:0", "-vn", "-sn", "-dn", "-ac", str(channels), "-ar", str(rate),
               "-c:a", codec, "-f", container, "pipe:1"]
    process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    errors = deque(maxlen=32)

    def drain():
        while True:
            part = process.stderr.read(2048)
            if not part:
                return
            errors.append(part)

    reader = threading.Thread(target=drain, daemon=True)
    reader.start()
    emitted = 0
    try:
        parse_error = None
        try:
            kind, bits, remaining = (3, 32, None) if container == "f32le" else read_wav_header(process.stdout, rate, channels)
        except RuntimeError as exc:
            parse_error = exc
        if parse_error is None:
            stride = channels * (bits // 8)
            while remaining is None or remaining > 0:
                count = chunk_frames * stride if remaining is None else min(chunk_frames * stride, remaining)
                raw = read_exact(process.stdout, count)
                if not raw:
                    break
                if remaining is not None:
                    remaining -= len(raw)
                if len(raw) % stride:
                    raise RuntimeError("ffmpeg 输出了不完整 PCM 样本。")
                block = pcm_array(raw, bits, kind, channels)
                emitted += len(block)
                yield block
        process.stdout.close()
        process.wait()
        reader.join()
        message = b"".join(errors).decode("utf-8", "replace")
        if process.returncode:
            if re.search(r"matches no streams|does not contain any (audio )?stream|no audio stream", message, re.I):
                raise NoAudioError("无音频流")
            raise RuntimeError("ffmpeg 解码失败：" + message[-4000:])
        if parse_error:
            raise parse_error
        if not emitted:
            raise RuntimeError("音频流为空，未解码出 PCM 样本。")
        if remaining not in (None, 0):
            raise RuntimeError("WAV 数据被截断。")
    finally:
        if process.poll() is None:
            process.kill()
        process.wait()
        reader.join()
        process.stdout.close()
        process.stderr.close()


class KWeightFilter:
    """48 kHz BS.1770 shelf + RLB high-pass, FFT overlap-save.

    Standard biquad transfer functions are multiplied in frequency space.
    16384 history samples truncate the stable IIR tail below numerical noise;
    zero initial state and history eliminate block-boundary / circular leakage.
    """
    def __init__(self):
        self.size = 65536
        self.history_length = 16384
        self.history = np.zeros((self.history_length, 2), dtype=np.float64)
        z = np.exp(-2j * np.pi * np.arange(self.size // 2 + 1) / self.size)
        shelf = ((1.53512485958697 - 2.69169618940638 * z + 1.19839281085285 * z * z)
                 / (1.0 - 1.69065929318241 * z + 0.73248077421585 * z * z))
        highpass = ((1.0 - 2.0 * z + z * z)
                    / (1.0 - 1.99004745483398 * z + 0.99007225036621 * z * z))
        self.response = (shelf * highpass)[:, None]

    def process(self, samples):
        if len(samples) > self.size - self.history_length:
            raise ValueError("K-weighting PCM chunk exceeds FFT capacity")
        signal = np.concatenate((self.history, samples), axis=0)
        spectrum = np.fft.rfft(signal, n=self.size, axis=0)
        filtered = np.fft.irfft(spectrum * self.response, n=self.size, axis=0)
        self.history = signal[-self.history_length:].copy()
        return filtered[self.history_length:self.history_length + len(samples)]


def db_power(power):
    return 10.0 * math.log10(power) if power > 0 else None


def integrated_loudness(energies):
    """400 ms windows, 100 ms step, -70 LKFS absolute / -10 LU relative gate."""
    energies = np.asarray(energies, dtype=np.float64)
    if not len(energies):
        return None
    absolute = 10.0 ** ((-70.0 + 0.691) / 10.0)
    selected = energies[energies >= absolute]
    if not len(selected):
        return None
    relative = selected.mean() * 0.1
    selected = selected[selected >= relative]
    return -0.691 + db_power(float(selected.mean()))


def loudness_status(lufs):
    if lufs is None:
        return "RED"
    if -18.0 <= lufs <= -11.0:
        return "GREEN"
    if -24.0 <= lufs < -18.0 or -11.0 < lufs <= -8.0:
        return "YELLOW"
    return "RED"


def peak_status(peak_dbfs, longest_clipped):
    if peak_dbfs is None or peak_dbfs <= -0.3:
        return "GREEN"
    return "RED" if peak_dbfs > 0.0 or longest_clipped >= 3 else "YELLOW"


def high_frequency_status(ratio):
    return "RED" if ratio > 0.55 else "YELLOW" if ratio > 0.35 else "GREEN"


def silence_intervals(rms_powers, duration, silence_sec):
    """100 ms bins, with exact clipping to the ignored first/last second."""
    intervals = []
    start = None
    for index, power in enumerate(rms_powers):
        low, high = max(1.0, index / 10.0), min(duration - 1.0, (index + 1) / 10.0, duration)
        quiet = high > low and power < 10.0 ** (-55.0 / 10.0)
        if quiet:
            if start is None:
                start = low
            end = high
        if start is not None and (not quiet or index == len(rms_powers) - 1):
            if end - start >= silence_sec - 1e-9:
                intervals.append([round(start, 6), round(end, 6)])
            start = None
    return intervals


def check_audio(chunks, target_lufs=-15.0, silence_sec=2.0):
    """Measure stereo PCM without retaining the signal; scalar 100 ms stats only."""
    weight = KWeightFilter()
    hop = CHECK_RATE // 10
    pending_raw = np.empty((0, 2), dtype=np.float32)
    pending_weighted = np.empty((0, 2), dtype=np.float64)
    powers, weighted_powers = [], []
    total, peak, clip_count, clip_frames, max_run = 0, 0.0, 0, 0, 0
    tails = [0, 0]
    hf_energy = full_energy = 0.0
    window = np.hanning(hop)
    frequencies = np.fft.rfftfreq(hop, 1.0 / CHECK_RATE)
    hf_band = (frequencies >= 8000) & (frequencies <= 16000)

    for source in chunks:
        source = np.asarray(source, dtype=np.float32)
        if source.ndim != 2 or source.shape[1] != 2 or not np.isfinite(source).all():
            raise ValueError("check 需要有限的 stereo PCM 样本。")
        for offset in range(0, len(source), PCM_CHUNK):
            block = source[offset:offset + PCM_CHUNK]
            total += len(block)
            peak = max(peak, float(np.abs(block).max()))
            clipped = np.abs(block) >= CLIP_LEVEL
            clip_count += int(clipped.sum())
            clip_frames += int(clipped.any(axis=1).sum())
            # Two channels only; all sample/run work is vectorized.
            for channel in range(2):
                mask = clipped[:, channel]
                edges = np.diff(np.r_[False, mask, False].astype(np.int8))
                starts, ends = np.flatnonzero(edges == 1), np.flatnonzero(edges == -1)
                lengths = ends - starts
                if len(lengths):
                    if starts[0] == 0:
                        lengths[0] += tails[channel]
                    max_run = max(max_run, int(lengths.max()))
                tails[channel] = int(lengths[-1]) if len(lengths) and ends[-1] == len(mask) else 0
            filtered = weight.process(block)
            raw = np.concatenate((pending_raw, block))
            weighted = np.concatenate((pending_weighted, filtered))
            count = len(raw) // hop
            stop = count * hop
            if count:
                raw_bins = raw[:stop].reshape(count, hop, 2)
                k_bins = weighted[:stop].reshape(count, hop, 2)
                raw_power = np.mean(raw_bins.astype(np.float64) ** 2, axis=(1, 2))
                powers.extend(raw_power.tolist())
                weighted_powers.extend(np.mean(np.sum(k_bins ** 2, axis=2), axis=1).tolist())
                audible = raw_bins[raw_power >= 10.0 ** (-55.0 / 10.0)]
                if len(audible):
                    spectrum = np.fft.rfft(audible * window[None, :, None], axis=1)
                    energy = np.abs(spectrum) ** 2
                    energy[:, 1:-1, :] *= 2.0  # one-sided Parseval energy
                    full_energy += float(energy.sum())
                    hf_energy += float(energy[:, hf_band, :].sum())
            pending_raw = raw[stop:].copy()
            pending_weighted = weighted[stop:].copy()
    if not total:
        raise RuntimeError("音频流为空。")
    duration = total / CHECK_RATE
    if len(pending_raw):
        powers.append(float(np.mean(pending_raw.astype(np.float64) ** 2)))
        # Include sub-100ms files in the HF check instead of silently skipping them.
        spectrum = np.fft.rfft(pending_raw * np.hanning(len(pending_raw))[:, None], axis=0)
        energy = np.abs(spectrum) ** 2
        if len(pending_raw) > 1:
            energy[1:-1 if len(pending_raw) % 2 == 0 else None] *= 2.0
        freq = np.fft.rfftfreq(len(pending_raw), 1.0 / CHECK_RATE)
        if powers[-1] >= 10.0 ** (-55.0 / 10.0):
            full_energy += float(energy.sum())
            hf_energy += float(energy[(freq >= 8000) & (freq <= 16000)].sum())
    short = total < 4 * hop
    if short:
        energy_sum = sum(weighted_powers) * hop + float(np.sum(pending_weighted ** 2))
        blocks = [energy_sum / total]
    else:
        hops = np.asarray(weighted_powers)
        blocks = np.lib.stride_tricks.sliding_window_view(hops, 4).mean(axis=1)
    lufs = integrated_loudness(blocks)
    peak_dbfs = 20.0 * math.log10(peak) if peak > 0 else None
    intervals = silence_intervals(powers, duration, silence_sec)
    longest = max((end - start for start, end in intervals), default=0.0)
    ratio = hf_energy / full_energy if full_energy > 0 else 0.0
    gates = {
        "loudness": {"status": loudness_status(lufs), "integrated_lufs": lufs,
                     "target_lufs": target_lufs, "gain_to_target_db": target_lufs - lufs if lufs is not None else None,
                     "recommended_lufs": [-16.0, -14.0], "short_clip_estimate": short},
        "peak": {"status": peak_status(peak_dbfs, max_run), "peak_dbfs": peak_dbfs,
                 "clipped_samples": clip_count, "clipped_sample_frames": clip_frames,
                 "max_consecutive_clipped_samples": max_run, "clip_threshold": CLIP_LEVEL,
                 "measurement": "sample peak (not true peak)"},
        "silence": {"status": "RED" if longest >= 4.0 - 1e-9 else "YELLOW" if intervals else "GREEN",
                    "intervals_s": intervals, "longest_s": longest, "threshold_dbfs": -55.0,
                    "minimum_s": silence_sec, "ignore_edge_s": 1.0},
        "high_frequency": {"status": high_frequency_status(ratio), "energy_ratio": ratio,
                           "band_hz": [8000, 16000]},
    }
    status = "RED" if any(g["status"] == "RED" for g in gates.values()) else "YELLOW" if any(g["status"] == "YELLOW" for g in gates.values()) else "GREEN"
    return {"status": status, "duration_s": duration, "decoded_sample_frames": total,
            "sample_rate": CHECK_RATE, "channels": 2, "gates": gates}


def moving_average(values, size):
    size = max(1, min(int(size), len(values)))
    if size % 2 == 0:
        size -= 1
    return np.convolve(values, np.ones(size) / size, mode="same")


def onset_envelope(samples):
    """Centered 1024-point STFT / 512 hop, log spectral positive flux."""
    padded = np.pad(samples, (WINDOW // 2, WINDOW // 2))
    frames = np.lib.stride_tricks.sliding_window_view(padded, WINDOW)[::HOP]
    taper = np.hanning(WINDOW).astype(np.float32)
    flux, rms = [], []
    previous = np.zeros(WINDOW // 2 + 1)
    for start in range(0, len(frames), 256):
        batch = frames[start:start + 256]
        spectrum = np.log1p(10.0 * np.abs(np.fft.rfft(batch * taper, axis=1)))
        delta = np.diff(np.concatenate((previous[None, :], spectrum), axis=0), axis=0)
        flux.extend(np.maximum(delta, 0.0).mean(axis=1).tolist())
        rms.extend(np.sqrt(np.mean(batch.astype(np.float64) ** 2, axis=1)).tolist())
        previous = spectrum[-1]
    flux = np.asarray(flux)
    envelope = np.maximum(flux - 0.5 * moving_average(flux, BEAT_RATE / HOP * 0.25), 0.0)
    return envelope, np.asarray(rms)


def extract_beats(samples, fps=30.0, min_bpm=70.0, max_bpm=175.0):
    samples = np.asarray(samples, dtype=np.float32).reshape(-1)
    if not len(samples) or not np.isfinite(samples).all():
        raise ValueError("beats 需要非空、有限的 PCM 样本。")
    duration = len(samples) / BEAT_RATE
    envelope, rms = onset_envelope(samples)
    rate = BEAT_RATE / HOP
    low, high = max(1, int(math.ceil(60.0 * rate / max_bpm))), int(math.floor(60.0 * rate / min_bpm))
    high = min(high, len(envelope) - 2)
    if high < low or duration < 120.0 / max_bpm or envelope.max() < 1e-8:
        raise ValueError("音频过短或没有可检测节拍；请提供至少两拍且有清晰瞬态的音轨。")
    centered = envelope - envelope.mean()
    size = 1 << (2 * len(centered) - 1).bit_length()
    spectrum = np.fft.rfft(centered, n=size)
    correlation = np.fft.irfft(spectrum * spectrum.conjugate(), n=size)[:len(centered)]
    correlation /= np.arange(len(centered), 0, -1)
    lag = low + int(np.argmax(correlation[low:high + 1]))
    if correlation[lag] <= 0:
        raise ValueError("未检测到稳定的节拍周期。")
    left, middle, right = correlation[lag - 1:lag + 2]
    divisor = left - 2.0 * middle + right
    offset = float(np.clip(0.5 * (left - right) / divisor, -0.5, 0.5)) if abs(divisor) > 1e-12 else 0.0
    period = lag + offset
    threshold = max(float(envelope.max()) * 0.10, float(np.median(envelope) + envelope.std() * 0.30))
    peaks = np.flatnonzero((envelope >= np.r_[-1.0, envelope[:-1]])
                           & (envelope > np.r_[envelope[1:], -1.0]) & (envelope > threshold))
    # Non-max suppression avoids multiple detections of one transient.
    kept = []
    for index in peaks[np.argsort(-envelope[peaks], kind="stable")]:
        if all(abs(int(index) - existing) >= 0.45 * period for existing in kept):
            kept.append(int(index))
    kept = np.asarray(sorted(kept))
    if len(kept) < 2:
        raise ValueError("瞬态峰值不足，无法可靠提取节拍。")
    gaps = np.diff(kept)
    multiples = np.maximum(1, np.rint(gaps / period))
    plausible = np.abs(gaps / multiples - period) < period * 0.15
    if plausible.any():
        period = float(np.mean((gaps / multiples)[plausible]))
    period = float(np.clip(period, 60.0 * rate / max_bpm, 60.0 * rate / min_bpm))
    # Circular weighted phase estimate; avoids an exhaustive peak x grid search.
    angles = 2.0 * np.pi * kept / period
    phase_vector = np.sum(envelope[kept] * np.exp(1j * angles))
    phase = (float(np.angle(phase_vector)) % (2.0 * np.pi)) * period / (2.0 * np.pi)
    grid = np.arange(phase, (len(envelope) - 1) + period * 0.02, period)
    if len(grid) and grid[0] > period * 0.85:
        grid = np.r_[max(0.0, grid[0] - period), grid]
    positions, strengths = [], []
    for point in grid:
        nearest = int(np.argmin(np.abs(kept - point)))
        peak = int(kept[nearest])
        position = float(peak) if abs(peak - point) <= period * 0.22 else float(point)
        sec = position / rate
        if 0.0 <= sec < duration:
            positions.append(position)
            strengths.append(float(envelope[peak]) if abs(peak - point) <= period * 0.22 else 0.0)
    # Downbeat phase is inferred from four-beat accent strength, not assumed first.
    strengths = np.asarray(strengths)
    accents = [float(strengths[i::4].mean()) if len(strengths[i::4]) else 0.0 for i in range(4)]
    downbeat_phase = int(np.argmax(accents))
    energy = rms ** 2
    cumulative = np.r_[0.0, np.cumsum(energy)]
    markers = []
    used_frames = set()
    last_drop = -math.inf
    for index, position in enumerate(positions):
        sec = round(position / rate, 6)
        frame = int(math.floor(sec * fps + 0.5))
        if frame in used_frames:
            continue
        used_frames.add(frame)
        kind = "downbeat" if index % 4 == downbeat_phase else "beat"
        if kind == "downbeat" and sec >= 2.0 and sec - last_drop >= 2.0:
            pivot = min(len(energy), max(0, int(round(position))))
            before = max(0, pivot - int(round(2.0 * rate)))
            after = min(len(energy), pivot + max(1, int(round(0.5 * rate))))
            prior = (cumulative[pivot] - cumulative[before]) / max(1, pivot - before)
            current = (cumulative[after] - cumulative[pivot]) / max(1, after - pivot)
            if current > max(prior * 2.5, 1e-7) and strengths[index] >= float(np.median(strengths)):
                kind = "drop"
                last_drop = sec
        markers.append({"frame": frame, "sec": round(sec, 6), "kind": kind})
    confidence = max(0.0, min(1.0, float(correlation[lag] / max(correlation[0], 1e-12))))
    return {"bpm": round(60.0 * rate / period, 4), "fps": fps, "duration_s": duration,
            "confidence": confidence, "markers": markers,
            "downbeat_method": "four-beat accent heuristic", "drop_method": "downbeat RMS rise > 2.5x prior 2s"}


def beats_typescript(result):
    lines = ["// Generated by audio_gate.py; downbeats/drops are inferred heuristics.",
             "export interface BeatMarker {", "  frame: number;", "  sec: number;",
             "  kind: 'beat' | 'downbeat' | 'drop' | 'sfx-stamp' | 'sfx-ping' | 'tape-stop';",
             "  label?: string;", "}", "", f"export const BPM = {result['bpm']:g};",
             "export const BEATS: BeatMarker[] = ["]
    for marker in result["markers"]:
        lines.append(f"  {{ frame: {marker['frame']}, sec: {marker['sec']:.6f}, kind: '{marker['kind']}' }},")
    return "\n".join([*lines, "];", ""])


def positive_number(value):
    try:
        number = float(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("必须为有限正数") from exc
    if not math.isfinite(number) or number <= 0:
        raise argparse.ArgumentTypeError("必须为有限正数")
    return number


def lufs_number(value):
    try:
        number = float(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("LUFS 必须在 [-70, 0] 范围内") from exc
    if not math.isfinite(number) or not -70.0 <= number <= 0.0:
        raise argparse.ArgumentTypeError("LUFS 必须在 [-70, 0] 范围内")
    return number


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    beats = sub.add_parser("beats", help="FFT 正向频谱通量 / 自相关 BPM → 契约 beats.ts")
    beats.add_argument("input", type=Path, help="音频或视频文件")
    beats.add_argument("--fps", type=positive_number, default=30.0)
    beats.add_argument("--out", type=Path, help="TypeScript 输出；省略时 TS 写 stdout（JSON 摘要写 stderr）")
    beats.add_argument("--min-bpm", type=positive_number, default=70.0)
    beats.add_argument("--max-bpm", type=positive_number, default=175.0)
    check = sub.add_parser("check", help="流式 LUFS、峰值削波、静音、高频门禁")
    check.add_argument("input", type=Path, help="音频或视频文件")
    check.add_argument("--target-lufs", type=lufs_number, default=-15.0,
                       help="推荐目标（用于报告增益建议；颜色阈值固定），默认 -15")
    check.add_argument("--silence-sec", type=positive_number, default=2.0)
    for child in (beats, check):
        child.add_argument("--ffmpeg", help="FFmpeg 可执行文件；否则按 FFMPEG_PATH / 共享目录 / PATH / Remotion 发现")
        child.add_argument("--json", action="store_true", help="输出 JSON 摘要；beats 未传 --out 时摘要写 stderr，stdout 保持 TS")
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "beats" and args.min_bpm >= args.max_bpm:
        parser.error("--min-bpm 必须小于 --max-bpm")
    try:
        if np is None:
            raise RuntimeError("缺少 numpy；请安装 numpy。")
        source = args.input.expanduser().resolve()
        if not source.is_file():
            raise FileNotFoundError(f"输入文件不存在：{args.input}")
        if args.command == "beats" and args.out and args.out.expanduser().resolve() == source:
            raise ValueError("--out 不能覆盖输入音频。")
        ffmpeg = discover_ffmpeg(args.ffmpeg, source)
        output = pcm_output(ffmpeg)
        if args.command == "beats":
            chunks = list(decode_pcm(ffmpeg, source, BEAT_RATE, 1, output=output))
            samples = np.concatenate(chunks).reshape(-1)
            del chunks
            report = extract_beats(samples, args.fps, args.min_bpm, args.max_bpm)
            text = beats_typescript(report)
            if args.out:
                destination = args.out.expanduser()
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_text(text, encoding="utf-8")
            else:
                print(text, end="")
            report = {**report, "status": "GREEN", "marker_count": len(report["markers"]),
                      "output": str(args.out) if args.out else None, "pcm_transport": "/".join(output)}
            if args.json:
                print(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False),
                      file=sys.stdout if args.out else sys.stderr)
            elif args.out:
                print(f"[GREEN] BPM={report['bpm']:g} | {report['marker_count']} markers → {args.out}")
            return 0
        report = check_audio(decode_pcm(ffmpeg, source, CHECK_RATE, 2, output=output), args.target_lufs, args.silence_sec)
        report["pcm_transport"] = "/".join(output)
        if args.json:
            print(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False))
        else:
            print(f"[{report['status']}] {source.name} | {report['duration_s']:.3f}s | {report['pcm_transport']}")
            for name, gate in report["gates"].items():
                print(f"[{gate['status']}] {name}: " + json.dumps(gate, ensure_ascii=False, allow_nan=False))
        return 1 if report["status"] == "RED" else 0
    except NoAudioError:
        report = {"status": "RED", "error": "无音频流"}
        print(json.dumps(report, ensure_ascii=False) if args.json else "[RED] 无音频流")
        return 1
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        if args.json:
            print(json.dumps({"status": "ERROR", "error": str(exc)}, ensure_ascii=False))
        else:
            print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("已中止。", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
