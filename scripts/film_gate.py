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
from pathlib import Path

FPS = 12.0
WIDTH, HEIGHT = 320, 180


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


def rgb_to_hsv(rgb, np):
    """Float HSV keeps the specified degree thresholds free of 8-bit hue rounding."""
    values = np.asarray(rgb, dtype=np.float64) / 255.0
    red, green, blue = values[..., 0], values[..., 1], values[..., 2]
    maximum, minimum = values.max(axis=-1), values.min(axis=-1)
    delta = maximum - minimum
    divisor = np.where(delta > 0, delta, 1.0)
    hue = np.where(maximum == red, ((green - blue) / divisor) % 6.0,
                   np.where(maximum == green, (blue - red) / divisor + 2.0, (red - green) / divisor + 4.0)) * 60.0
    hue = np.where(delta > 0, hue, 0.0)
    saturation = delta / np.where(maximum > 0, maximum, 1.0)
    return hue, saturation, maximum


def analyze_frames(frames, track, allow_blue_purple, np, Image):
    count = len(frames)
    differences = np.empty(max(0, count - 1), dtype=np.float32)
    local_max = np.empty_like(differences)
    blank = np.empty(count, dtype=bool)
    bp_frames = []
    previous = None
    for index, rgb in enumerate(frames):
        gray_full = np.asarray(Image.fromarray(rgb).convert("L"), dtype=np.float32)
        gray = gray_full[:153, :]
        if previous is not None:
            delta = np.abs(gray - previous)
            differences[index - 1] = delta.mean()
            local_max[index - 1] = max(part.mean() for row in np.array_split(delta, 4, axis=0) for part in np.array_split(row, 4, axis=1))
        previous = gray
        # Shared interior avoids shape mismatch and byte underflow.
        grad = np.hypot(gray_full[:-1, 1:] - gray_full[:-1, :-1], gray_full[1:, :-1] - gray_full[:-1, :-1])
        blank[index] = (grad > 24).mean() < 0.002
        if index % 6 == 0:
            small = Image.fromarray(rgb).resize((160, 90))
            hue, sat, val = rgb_to_hsv(small, np)
            purple = (hue >= 235) & (hue <= 300) & (sat >= 0.35) & (val >= 0.10) & (val <= 0.90)
            bp_frames.append(float(purple.mean()) >= 0.30)
    median = float(np.median(differences)) if len(differences) else 0.0
    threshold = max(8.0, 3.0 * median + 2.0)
    cut_like = differences >= threshold
    valid = ~cut_like
    fast_ratio = float((differences[valid] >= 9.0).mean()) if valid.any() else 0.0
    active_ratio = float(((differences[valid] >= 1.2) | (local_max[valid] >= 5.5)).mean()) if valid.any() else 0.0
    if track == "A":
        motion = "GREEN" if fast_ratio >= 0.045 or active_ratio >= 0.55 else "RED" if fast_ratio < 0.015 and active_ratio < 0.25 else "YELLOW"
    elif track in {"B", "C"}:
        motion = "GREEN" if active_ratio >= 0.35 or fast_ratio >= 0.030 else "RED" if active_ratio < 0.15 and fast_ratio < 0.010 else "YELLOW"
    else:
        motion = "GREEN" if active_ratio >= 0.25 else "RED" if active_ratio < 0.10 else "YELLOW"
    intervals = []
    longest = 0
    start = None
    for index in range(6, max(6, count - 6) + 1):
        is_blank = index < count - 6 and bool(blank[index])
        if is_blank and start is None:
            start = index
        elif not is_blank and start is not None:
            length = index - start
            longest = max(longest, length)
            if length / FPS >= 0.30:
                intervals.append([start / FPS, index / FPS])
            start = None
    blank_run = longest / FPS
    bp_share = sum(bp_frames) / len(bp_frames) if bp_frames else 0.0
    blue = "GREEN" if bp_share < 0.15 else "YELLOW" if bp_share < 0.35 else "RED"
    original_blue = blue
    if blue == "RED" and allow_blue_purple:
        blue = "YELLOW"
    gates = {
        "motion": {"status": motion, "fast_ratio": fast_ratio, "active_ratio": active_ratio, "cut_count": int(cut_like.sum()), "valid_pairs": int(valid.sum()), "cut_threshold": threshold},
        "blank": {"status": "GREEN" if blank_run < 0.30 else "RED", "blank_run_s": blank_run, "intervals": intervals},
        "blue_purple": {"status": blue, "blue_purple_share": bp_share, "original_status": original_blue, "exemption_reason": allow_blue_purple if original_blue == "RED" and allow_blue_purple else None},
    }
    return gates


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


def make_contact_sheet(ffmpeg, video, out, times, temp, frames, Image, ImageDraw, ImageFont):
    sheet = Image.new("RGB", (1920, 810), "#101318")
    font = ImageFont.load_default()
    draw = ImageDraw.Draw(sheet)
    for index, time in enumerate(times):
        frame_path = temp / f"contact-{index:02d}.png"
        run_ffmpeg([ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-ss", f"{time:.6f}", "-i", str(video), "-frames:v", "1", "-vf", "scale=480:270", str(frame_path)])
        if frame_path.is_file():
            with Image.open(frame_path) as source:
                frame = source.convert("RGB")
        else:
            # Very short clips / rounded container durations can seek past their last frame.
            frame = Image.fromarray(frames[min(len(frames) - 1, int(time * FPS))]).resize((480, 270))
        x, y = index % 4 * 480, index // 4 * 270
        sheet.paste(frame, (x, y))
        ticks = int(round(time * 10))
        label = f"#{index + 1:02d} {ticks // 600:02d}:{(ticks % 600) // 10:02d}.{ticks % 10}"
        # Default bitmap fonts in old Pillow and FreeType defaults in new Pillow both work.
        if hasattr(draw, "textbbox"):
            boxes = [draw.textbbox((0, 0), char, font=font) for char in label]
            cell_width = max(box[2] - box[0] for box in boxes) + 1
            text_height = max(box[3] - box[1] for box in boxes)
        else:
            sizes = [draw.textsize(char, font=font) for char in label]
            cell_width = max(size[0] for size in sizes) + 1
            text_height = max(size[1] for size in sizes)
        text_width = cell_width * len(label)
        draw.rectangle((x + 6, y + 6, x + text_width + 22, y + max(24, text_height + 18)), fill="#080b10")
        for offset, char in enumerate(label):
            draw.text((x + 14 + offset * cell_width, y + 11), char, font=font, fill="white")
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
        with tempfile.TemporaryDirectory(prefix="film-gate-") as directory:
            temp = Path(directory)
            raw = temp / "frames.rgb"
            # Remotion's trimmed FFmpeg ships scale but may omit the fps filter.
            # Output -r with CFR performs the same 12fps resampling without it.
            # image2pipe + rawvideo also works when the rawvideo muxer is omitted.
            run_ffmpeg([ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-i", str(video), "-map", "0:v:0", "-an", "-vf", "scale=320:180", "-r", "12", "-fps_mode", "cfr", "-pix_fmt", "rgb24", "-c:v", "rawvideo", "-f", "image2pipe", str(raw)])
            size = raw.stat().st_size
            frame_bytes = WIDTH * HEIGHT * 3
            if size == 0:
                # Resampling can discard a sub-frame-length clip; keep its first image.
                run_ffmpeg([ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-i", str(video), "-map", "0:v:0", "-frames:v", "1", "-an", "-vf", "scale=320:180", "-pix_fmt", "rgb24", "-c:v", "rawvideo", "-f", "image2pipe", str(raw)])
                size = raw.stat().st_size
            if size < frame_bytes or size % frame_bytes:
                raise RuntimeError("无法解码完整视频帧（12fps）；视频可能损坏或过短。")
            count = size // frame_bytes
            if duration is None:
                duration = count / FPS
                duration_source = "decoded_frames/12"
            else:
                duration_source = "ffmpeg Duration"
            times = sample_times(duration, args.timestamps)
            frames = np.memmap(raw, dtype=np.uint8, mode="r", shape=(count, HEIGHT, WIDTH, 3))
            try:
                gates = analyze_frames(frames, args.track, args.allow_blue_purple, np, Image)
                make_contact_sheet(ffmpeg, video, out, times, temp, frames, Image, ImageDraw, ImageFont)
            finally:
                # Windows cannot remove an open memory-mapped temporary file.
                frames._mmap.close()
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
