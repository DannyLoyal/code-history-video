#!/usr/bin/env python3
"""Measure motion, blank runs and saturated blue/purple; create a 4x3 contact sheet.

Requires numpy and Pillow. FFmpeg is discovered locally; ffprobe is never needed.
"""
import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from collections import deque
from pathlib import Path

FPS = 12.0
WIDTH, HEIGHT = 320, 180
CHUNK = 16
# Bound scalar working storage too. Ordinary films need only one decode pass;
# exceptionally long inputs replay the stream for an exact float32 median.
MOTION_CAPACITY = 65536


def search_roots(video):
    """Walk up from the video file, current working directory, and script directory."""
    candidates = [video.parent, Path.cwd(), Path(__file__).resolve().parent]
    seen = set()
    for candidate in candidates:
        for root in (candidate, *candidate.parents):
            key = os.path.normcase(str(root))
            if key not in seen:
                seen.add(key)
                yield root


def discover_ffmpeg(explicit, video):
    exe_name = "ffmpeg.exe" if os.name == "nt" else "ffmpeg"
    candidates = [explicit, os.environ.get("FFMPEG_PATH"), shutil.which("ffmpeg")]
    for root in search_roots(video):
        candidates.append(root / "_shared" / "bin" / exe_name)
    for candidate in candidates:
        if candidate:
            resolved = Path(candidate).expanduser()
            if resolved.is_file():
                return str(resolved.resolve())
            on_path = shutil.which(str(candidate))
            if on_path:
                return on_path
    remotion_globs = (
        f"node_modules/@remotion/compositor-*/{exe_name}",
    )
    for root in search_roots(video):
        for pattern in remotion_globs:
            for direct in sorted(root.glob(pattern)):
                if direct.is_file():
                    return str(direct)
        try:
            # Only one sibling project level; never recursively walk an entire drive.
            for project in sorted(root.iterdir(), key=lambda p: str(p).casefold()):
                if not project.is_dir():
                    continue
                for pattern in remotion_globs:
                    for found in sorted(project.glob(pattern)):
                        if found.is_file():
                            return str(found)
        except OSError:
            continue
    raise FileNotFoundError("找不到 ffmpeg。请用 --ffmpeg <路径>、设置 FFMPEG_PATH，或将 ffmpeg 加入 PATH / 工作区 _shared/bin/。")


def probe_duration(ffmpeg, video):
    result = subprocess.run([ffmpeg, "-hide_banner", "-i", str(video)], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, check=False)
    match = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", result.stderr.decode("utf-8", "replace"))
    if match:
        hours, minutes, seconds = map(float, match.groups())
        duration = hours * 3600 + minutes * 60 + seconds
        if math.isfinite(duration) and duration > 0:
            return duration
    return None


def run_ffmpeg(command):
    result = subprocess.run(command, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, check=False)
    if result.returncode:
        raise RuntimeError("ffmpeg 失败：" + result.stderr.decode("utf-8", "replace")[-4000:])


def iter_decoded_frames(ffmpeg, video, np, chunk_size=CHUNK):
    """Yield RGB batches without raw files; tolerate short reads and trimmed FFmpeg.

    stderr is drained concurrently into a bounded tail so neither pipe can block.
    Only unsupported filters/muxers before the first frame trigger compatibility
    fallback; corrupt input and decoder failures must remain errors.
    """
    if chunk_size < 1:
        raise ValueError("chunk_size 必须为正整数。")
    base = [ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-i", str(video),
            "-map", "0:v:0", "-an"]
    formats = [
        ["-vf", "fps=12,scale=320:180", "-pix_fmt", "rgb24", "-c:v", "rawvideo", "-f", "rawvideo", "pipe:1"],
        ["-vf", "scale=320:180", "-r", "12", "-fps_mode", "cfr", "-pix_fmt", "rgb24", "-c:v", "rawvideo", "-f", "image2pipe", "pipe:1"],
        ["-frames:v", "1", "-vf", "scale=320:180", "-pix_fmt", "rgb24", "-c:v", "rawvideo", "-f", "image2pipe", "pipe:1"],
    ]
    frame_bytes = WIDTH * HEIGHT * 3
    attempt = 0
    while attempt < len(formats):
        process = subprocess.Popen(base + formats[attempt], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        errors = deque(maxlen=8)

        def drain_stderr():
            while True:
                block = process.stderr.read(1024)
                if not block:
                    break
                errors.append(block)

        reader = threading.Thread(target=drain_stderr, daemon=True)
        reader.start()
        emitted = 0
        try:
            while True:
                raw = bytearray(chunk_size * frame_bytes)
                used = 0
                while used < len(raw):
                    received = process.stdout.readinto(memoryview(raw)[used:])
                    if not received:
                        break
                    used += received
                if used % frame_bytes:
                    raise RuntimeError("无法解码完整视频帧（12fps）；视频可能损坏。")
                if not used:
                    break
                count = used // frame_bytes
                emitted += count
                yield np.frombuffer(raw, dtype=np.uint8, count=used).reshape(count, HEIGHT, WIDTH, 3)
            returncode = process.wait()
            reader.join()
            message = b"".join(errors).decode("utf-8", "replace")
            unsupported = re.search(r"No such filter|Unknown (?:output )?format|Requested output format.*not (?:known|suitable)|not a suitable output format", message, re.I)
            if returncode:
                if attempt == 0 and not emitted and unsupported:
                    attempt = 1
                    continue
                raise RuntimeError("ffmpeg 失败：" + message[-4000:])
            if emitted:
                return
            if attempt < 2:
                attempt = 2
                continue
            raise RuntimeError("无法解码完整视频帧（12fps）；视频可能损坏或过短。")
        finally:
            if process.poll() is None:
                process.kill()
            process.wait()
            reader.join()
            process.stdout.close()
            process.stderr.close()


def rgb_to_hsv(rgb, np):
    """Float HSV keeps the specified degree thresholds free of 8-bit hue rounding."""
    values = np.asarray(rgb, dtype=np.float32) / np.float32(255.0)
    red, green, blue = values[..., 0], values[..., 1], values[..., 2]
    maximum, minimum = values.max(axis=-1), values.min(axis=-1)
    delta = maximum - minimum
    divisor = np.where(delta > 0, delta, 1.0)
    hue = np.where(maximum == red, ((green - blue) / divisor) % 6.0,
                   np.where(maximum == green, (blue - red) / divisor + 2.0, (red - green) / divisor + 4.0)) * 60.0
    hue = np.where(delta > 0, hue, 0.0)
    saturation = delta / np.where(maximum > 0, maximum, 1.0)
    return hue, saturation, maximum


def frame_metrics(chunks, np, motion_only=False):
    """Vectorize across a whole batch; only the 16 spatial tiles use a loop."""
    previous = None
    offset = 0
    for rgb in chunks:
        count = len(rgb)
        if not count:
            continue
        gray_full = np.empty((count, HEIGHT, WIDTH), dtype=np.float32)
        scratch = np.empty_like(gray_full)
        np.multiply(rgb[..., 0], np.float32(0.299), out=gray_full)
        np.multiply(rgb[..., 1], np.float32(0.587), out=scratch)
        np.add(gray_full, scratch, out=gray_full)
        np.multiply(rgb[..., 2], np.float32(0.114), out=scratch)
        np.add(gray_full, scratch, out=gray_full)
        del scratch
        # Ignore the original bottom 15% for motion, preserving gate semantics.
        gray = gray_full[:, :153, :]
        delta = np.empty_like(gray)
        np.subtract(gray[1:], gray[:-1], out=delta[1:])
        if previous is not None:
            np.subtract(gray[0], previous, out=delta[0])
        else:
            delta = delta[1:]
        previous = gray[-1].copy()
        np.abs(delta, out=delta)
        differences = delta.mean(axis=(1, 2), dtype=np.float32)
        local_max = np.zeros(len(delta), dtype=np.float32)
        # Matches array_split's original 39/38/38/38 row boundaries exactly.
        edges = (0, 39, 77, 115, 153)
        for row in range(4):
            for col in range(4):
                means = delta[:, edges[row]:edges[row + 1], col * 80:(col + 1) * 80].mean(axis=(1, 2), dtype=np.float32)
                np.maximum(local_max, means, out=local_max)
        del delta
        blank = None
        bp_frames = None
        if not motion_only:
            dx = gray_full[:, :-1, 1:] - gray_full[:, :-1, :-1]
            dy = gray_full[:, 1:, :-1] - gray_full[:, :-1, :-1]
            np.hypot(dx, dy, out=dx)
            blank = (dx > 24).mean(axis=(1, 2)) < 0.002
            del dx, dy
            # Offset is global, so a 16-frame block must not reset the 6-frame phase.
            small = rgb[(-offset) % 6::6, ::2, ::2, :]
            hue, sat, val = rgb_to_hsv(small, np)
            purple = (hue >= 235) & (hue <= 300) & (sat >= 0.35) & (val >= 0.10) & (val <= 0.90)
            bp_frames = purple.mean(axis=(1, 2)) >= 0.30
        yield offset, rgb, differences, local_max, blank, bp_frames
        offset += count


def analyze_stream(chunks, track, allow_blue_purple, np, replay=None):
    """Bounded image and motion storage; preserve the original exact median gate.

    A 65536-bin radix histogram permits exact median recovery without keeping
    every frame's metrics. Beyond the fixed buffer, two extra decode passes
    recover low bits and count valid pairs. Returned blank intervals naturally
    take space proportional to the number of reported incidents.
    """
    differences = np.empty(MOTION_CAPACITY, dtype=np.float32)
    local_max = np.empty_like(differences)
    histogram = np.zeros(65536, dtype=np.int64)
    count = pairs = bp_count = bp_total = longest = 0
    intervals = []
    start = None
    first_frame = last_frame = None
    # Hold the last six blank flags until they are known not to be the outro.
    tail = np.empty(0, dtype=bool)
    consumed = 0

    def consume_blank(flags, offset):
        nonlocal start, longest
        # Loop only over run boundaries, never over pixels or individual frames.
        boundaries = np.flatnonzero(np.diff(flags.astype(np.int8), prepend=0, append=0))
        for left, right in boundaries.reshape(-1, 2):
            left, right = int(left) + offset, int(right) + offset
            if start is not None and left != offset:
                length = offset - start
                longest = max(longest, length)
                if length / FPS >= 0.30:
                    intervals.append([start / FPS, offset / FPS])
                start = None
            run_start = start if start is not None else left
            if right == offset + len(flags):
                start = run_start
            else:
                length = right - run_start
                longest = max(longest, length)
                if length / FPS >= 0.30:
                    intervals.append([run_start / FPS, right / FPS])
                start = None
        if start is not None and (not len(flags) or not flags[-1]):
            length = offset - start
            longest = max(longest, length)
            if length / FPS >= 0.30:
                intervals.append([start / FPS, offset / FPS])
            start = None

    for offset, rgb, delta, local, blank, blue in frame_metrics(chunks, np):
        if first_frame is None:
            first_frame = rgb[0].copy()
        last_frame = rgb[-1].copy()
        count += len(rgb)
        available = min(len(delta), max(0, MOTION_CAPACITY - pairs))
        differences[pairs:pairs + available] = delta[:available]
        local_max[pairs:pairs + available] = local[:available]
        histogram += np.bincount(delta.view(np.uint32) >> 16, minlength=65536)
        pairs += len(delta)
        bp_count += int(blue.sum())
        bp_total += len(blue)
        flags = np.concatenate((tail, blank))
        safe = max(0, len(flags) - 6)
        if consumed + safe > 6:
            skip = max(0, 6 - consumed)
            consume_blank(flags[skip:safe], consumed + skip)
        consumed += safe
        tail = flags[safe:].copy()
    if not count:
        raise RuntimeError("无法解码完整视频帧（12fps）；视频可能损坏或过短。")
    if start is not None:
        length = consumed - start
        longest = max(longest, length)
        if length / FPS >= 0.30:
            intervals.append([start / FPS, consumed / FPS])
    if pairs <= MOTION_CAPACITY:
        differences = differences[:pairs]
        local_max = local_max[:pairs]
        median = float(np.median(differences)) if pairs else 0.0
    else:
        if replay is None:
            raise RuntimeError("超长流需要 replay 回调以保持恒定内存。")
        ranks = ((pairs - 1) // 2, pairs // 2)
        cumulative = histogram.cumsum()
        prefixes = [int(np.searchsorted(cumulative, rank, side="right")) for rank in ranks]
        lower = {prefix: np.zeros(65536, dtype=np.int64) for prefix in set(prefixes)}
        for _, _, delta, _, _, _ in frame_metrics(replay(), np, motion_only=True):
            bits = delta.view(np.uint32)
            for prefix, bins in lower.items():
                bins += np.bincount((bits[(bits >> 16) == prefix] & 65535).astype(np.intp), minlength=65536)
        middle = []
        for rank, prefix in zip(ranks, prefixes):
            before = int(cumulative[prefix - 1]) if prefix else 0
            suffix = int(np.searchsorted(lower[prefix].cumsum(), rank - before, side="right"))
            middle.append(np.array([(prefix << 16) | suffix], dtype=np.uint32).view(np.float32)[0])
        median = float(np.mean(np.array(middle, dtype=np.float32)))
    threshold = max(8.0, 3.0 * median + 2.0)
    cut_count = valid_count = fast_count = active_count = 0
    batches = [(differences, local_max)] if pairs <= MOTION_CAPACITY else (
        (delta, local) for _, _, delta, local, _, _ in frame_metrics(replay(), np, motion_only=True))
    for delta, local in batches:
        cut_like = delta >= threshold
        valid = ~cut_like
        cut_count += int(cut_like.sum())
        valid_count += int(valid.sum())
        fast_count += int(((delta >= 9.0) & valid).sum())
        active_count += int((((delta >= 1.2) | (local >= 5.5)) & valid).sum())
    fast_ratio = fast_count / valid_count if valid_count else 0.0
    active_ratio = active_count / valid_count if valid_count else 0.0
    if track == "A":
        motion = "GREEN" if fast_ratio >= 0.045 or active_ratio >= 0.55 else "RED" if fast_ratio < 0.015 and active_ratio < 0.25 else "YELLOW"
    elif track in {"B", "C"}:
        motion = "GREEN" if active_ratio >= 0.35 or fast_ratio >= 0.030 else "RED" if active_ratio < 0.15 and fast_ratio < 0.010 else "YELLOW"
    else:
        motion = "GREEN" if active_ratio >= 0.25 else "RED" if active_ratio < 0.10 else "YELLOW"
    blank_run = longest / FPS
    bp_share = bp_count / bp_total if bp_total else 0.0
    blue = "GREEN" if bp_share < 0.15 else "YELLOW" if bp_share < 0.35 else "RED"
    original_blue = blue
    if blue == "RED" and allow_blue_purple:
        blue = "YELLOW"
    gates = {
        "motion": {"status": motion, "fast_ratio": fast_ratio, "active_ratio": active_ratio, "cut_count": cut_count, "valid_pairs": valid_count, "cut_threshold": threshold},
        "blank": {"status": "GREEN" if blank_run < 0.30 else "RED", "blank_run_s": blank_run, "intervals": intervals},
        "blue_purple": {"status": blue, "blue_purple_share": bp_share, "original_status": original_blue, "exemption_reason": allow_blue_purple if original_blue == "RED" and allow_blue_purple else None},
    }
    return gates, count, first_frame, last_frame


def analyze_frames(frames, track, allow_blue_purple, np, Image=None):
    """Compatibility helper for callers with an in-memory array; no Pillow work."""
    def batches():
        for index in range(0, len(frames), CHUNK):
            yield frames[index:index + CHUNK]
    return analyze_stream(batches(), track, allow_blue_purple, np, replay=batches)[0]


def sample_times(duration, custom):
    last = max(0.0, duration - 0.1)
    if custom is not None:
        parts = custom.split(",")
        if not 1 <= len(parts) <= 12 or any(not p.strip() for p in parts):
            raise ValueError("--timestamps 需要 1–12 个逗号分隔的秒数。")
        times = [float(part) for part in parts]
        if any(not math.isfinite(t) or t < 0 for t in times):
            raise ValueError("--timestamps 必须为有限非负秒数。")
        return [min(t, last) for t in times]
    low, high = min(duration * 0.03, last), min(duration * 0.97, last)
    return [low + (high - low) * index / 11 for index in range(12)]


def load_watermark_font(size=22):
    """Find a readable platform font without referring to any user's home."""
    from PIL import ImageFont

    if sys.platform == "win32":
        fonts = Path(os.environ.get("WINDIR", os.environ.get("SystemRoot", "C:/Windows"))) / "Fonts"
        candidates = [fonts / name for name in ("consolab.ttf", "consola.ttf", "segoeuib.ttf", "arialbd.ttf")]
    elif sys.platform == "darwin":
        candidates = [Path("/System/Library/Fonts/Menlo.ttc"), Path("/System/Library/Fonts/Supplemental/Arial Bold.ttf")]
    else:
        fonts = Path("/usr/share/fonts/truetype/dejavu")
        candidates = [fonts / "DejaVuSansMono-Bold.ttf", fonts / "DejaVuSans-Bold.ttf"]
    for candidate in candidates:
        if candidate.is_file():
            try:
                return ImageFont.truetype(str(candidate), size=size)
            except OSError:
                continue
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def make_contact_sheet(ffmpeg, video, out, times, temp, frames, Image, ImageDraw, ImageFont):
    sheet = Image.new("RGB", (1920, 810), "#101318")
    font = load_watermark_font(22)
    for index, time in enumerate(times):
        frame_path = temp / f"contact-{index:02d}.png"
        run_ffmpeg([ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-ss", f"{time:.6f}", "-i", str(video), "-frames:v", "1", "-vf", "scale=480:270", str(frame_path)])
        if frame_path.is_file():
            with Image.open(frame_path) as source:
                frame = source.convert("RGB")
        else:
            # Very short clips / rounded container durations can seek past their last frame.
            frame = Image.fromarray(frames[0 if time < 0.5 / FPS else -1]).resize((480, 270))
        x, y = index % 4 * 480, index // 4 * 270
        sheet.paste(frame, (x, y))
        ticks = int(round(time * 10))
        label = f"#{index + 1:02d} {ticks // 600:02d}:{(ticks % 600) // 10:02d}.{ticks % 10}"
        overlay = Image.new("RGBA", (480, 270), (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay)
        if hasattr(draw, "textbbox"):
            left, top, right, bottom = draw.textbbox((0, 0), label, font=font)
        else:
            right, bottom = draw.textsize(label, font=font)
            left = top = 0
        bounds = (6, 6, right - left + 26, max(38, bottom - top + 22))
        if hasattr(draw, "rounded_rectangle"):
            draw.rounded_rectangle(bounds, radius=6, fill=(8, 11, 16, 210))
        else:
            draw.rectangle(bounds, fill=(8, 11, 16, 210))
        draw.text((16 - left, 14 - top), label, font=font, fill=(255, 255, 255, 255))
        # Alpha composite, rather than merely replacing RGB with an opaque fill.
        tile = sheet.crop((x, y, x + 480, y + 270)).convert("RGBA")
        sheet.paste(Image.alpha_composite(tile, overlay).convert("RGB"), (x, y))
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out, format="JPEG", quality=92)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path)
    parser.add_argument("--track", type=str.upper, choices=list("ABCD"), default="B")
    parser.add_argument("--out", type=Path, help="接触表 JPEG 路径")
    parser.add_argument("--ffmpeg", help="ffmpeg 可执行文件路径")
    parser.add_argument("--allow-blue-purple", metavar="REASON", help="将紫蓝 RED 降为 YELLOW 的理由")
    parser.add_argument("--timestamps", help="1–12 个采样秒数，逗号分隔；安全钳制到视频范围")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.allow_blue_purple is not None and not args.allow_blue_purple.strip():
            raise ValueError("--allow-blue-purple 需要非空理由。")
        video = args.video.resolve()
        if not video.is_file():
            raise FileNotFoundError(f"视频不存在：{video}")
        ffmpeg = discover_ffmpeg(args.ffmpeg, video)
        try:
            import numpy as np
            from PIL import Image, ImageDraw, ImageFont
        except ImportError as exc:
            raise RuntimeError("缺少依赖，请安装 numpy 与 Pillow：python -m pip install numpy Pillow") from exc
        out = args.out.resolve() if args.out else video.with_name(video.stem + "-contact-sheet.jpg")
        if out == video:
            raise ValueError("接触表路径不能覆盖输入视频。")
        duration = probe_duration(ffmpeg, video)
        def batches():
            return iter_decoded_frames(ffmpeg, video, np)
        gates, count, first_frame, last_frame = analyze_stream(batches(), args.track, args.allow_blue_purple, np, replay=batches)
        with tempfile.TemporaryDirectory(prefix="film-gate-") as directory:
            temp = Path(directory)
            if duration is None:
                duration = count / FPS
                duration_source = "decoded_frames/12"
            else:
                duration_source = "ffmpeg Duration"
            times = sample_times(duration, args.timestamps)
            make_contact_sheet(ffmpeg, video, out, times, temp, (first_frame, last_frame), Image, ImageDraw, ImageFont)
        status = "RED" if any(g["status"] == "RED" for g in gates.values()) else "YELLOW" if any(g["status"] == "YELLOW" for g in gates.values()) else "GREEN"
        report = {"status": status, "video": str(video), "track": args.track, "ffmpeg": ffmpeg, "duration_s": duration, "duration_source": duration_source, "decoded_frames": count, "gates": gates, "contact_sheet": str(out), "timestamps_s": times}
        if args.json:
            print(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False))
        else:
            print(f"[{status}] {video.name} | track {args.track} | {duration:.3f}s | {count} frames @ 12fps")
            motion, blank, blue = gates["motion"], gates["blank"], gates["blue_purple"]
            print(f"[{motion['status']}] Gate 1: fast_ratio={motion['fast_ratio']:.4f}, active_ratio={motion['active_ratio']:.4f}, cuts={motion['cut_count']}, valid_pairs={motion['valid_pairs']}")
            print(f"[{blank['status']}] Gate 2: blank_run_s={blank['blank_run_s']:.4f}, intervals={blank['intervals']}")
            print(f"[{blue['status']}] Gate 3: blue_purple_share={blue['blue_purple_share']:.4f}")
            if blue["exemption_reason"]:
                print("紫蓝豁免理由：" + blue["exemption_reason"])
            print(f"Contact sheet: {out}")
        return 1 if status == "RED" else 0
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        if args.json:
            print(json.dumps({"status": "ERROR", "error": str(exc)}, ensure_ascii=False))
        else:
            print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
