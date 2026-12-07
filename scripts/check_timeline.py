#!/usr/bin/env python3
"""Validate the timeline.json contract and editorial guardrails (stdlib only)."""
import argparse
import json
import math
import re
import sys
from pathlib import Path

TRACK_RANGES = {"A": (120, 180), "B": (160, 360), "C": (450, 1620), "D": (60, 240)}
TYPES = {"map", "hud", "illustration", "ui", "title-card"}
CAMERAS = {"hold", "slow-push", "fast-push", "slam", "pull-back", "pan", "cut"}
PUSHES = {"slow-push", "fast-push", "slam"}
TITLE_PUNCTUATION = re.compile(r'''[\s·•—\-:,，。！？!?:：|/()（）\[\]【】"'「」“”‘’、；;…《》〈〉{}]+''')


def number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def validate(data):
    findings = []
    metrics = {}

    def add(level, code, message, scene_ids=None):
        item = {"level": level, "code": code, "message": message}
        if scene_ids is not None:
            item["scene_ids"] = scene_ids
        findings.append(item)

    if not isinstance(data, dict):
        add("RED", "root", "顶层必须是 JSON 对象。")
        return finish(findings, metrics)
    if not nonempty(data.get("project")):
        add("RED", "project", "project 必须为非空字符串。")
    raw_track = data.get("track")
    track = raw_track.upper() if isinstance(raw_track, str) else ""
    if track not in TRACK_RANGES:
        add("RED", "track", "track 必须为 A/B/C/D（大小写不敏感）。")
    if not number(data.get("fps")) or data["fps"] <= 0:
        add("RED", "fps", "fps 必须为有限正数。")
    theme = data.get("themeLock")
    if not isinstance(theme, dict):
        add("RED", "themeLock", "themeLock 必须包含 style 字符串与 palette 列表。")
    else:
        if not isinstance(theme.get("style"), str):
            add("RED", "themeLock.style", "themeLock.style 必须为字符串。")
        palette = theme.get("palette")
        if not isinstance(palette, list) or not 3 <= len(palette) <= 8 or not all(nonempty(c) for c in palette):
            add("RED", "themeLock.palette", "themeLock.palette 必须包含 3–8 个非空色值字符串。")
    compliance = data.get("compliance")
    if track in {"A", "B", "C"} and (not isinstance(compliance, dict) or compliance.get("modernBorderChecked") is not True):
        add("RED", "compliance", "A/B/C 轨 compliance.modernBorderChecked 必须严格为 true。")
    scenes = data.get("scenes")
    if not isinstance(scenes, list) or not scenes:
        add("RED", "scenes", "scenes 必须为非空列表。")
        return finish(findings, metrics)
    previous_end = None
    push_run = []
    title_seconds = 0.0
    total_seconds = 0.0

    def flush_pushes():
        if len(push_run) >= 3:
            add("RED", "consecutive_pushes", "连续推近镜头至少 3 镜：" + ", ".join(push_run), list(push_run))
        push_run.clear()

    for index, scene in enumerate(scenes):
        if not isinstance(scene, dict):
            add("RED", "scene", f"scenes[{index}] 必须为对象。")
            previous_end = None
            flush_pushes()
            continue
        sid = scene.get("id")
        label = str(sid) if nonempty(sid) else f"scenes[{index}]"
        if not nonempty(sid):
            add("RED", "scene.id", f"{label}: id 必须为非空字符串。")
        for field in ("subject", "action"):
            if not nonempty(scene.get(field)):
                add("RED", "scene." + field, f"{label}: {field} 必须为非空字符串。", [label])
        for field, choices in (("type", TYPES), ("camera", CAMERAS)):
            if not isinstance(scene.get(field), str) or scene[field] not in choices:
                add("RED", "scene." + field, f"{label}: {field} 缺失或枚举非法。", [label])
        start, end = scene.get("startSec"), scene.get("endSec")
        if not number(start) or not number(end) or end <= start:
            add("RED", "scene.time", f"{label}: startSec/endSec 必须为有限数且 endSec > startSec。", [label])
        else:
            length = end - start
            total_seconds += length
            if scene.get("type") == "title-card":
                title_seconds += length
        if number(start):
            if index == 0 and abs(start) > 0.02 + 1e-9:
                add("RED", "first_start", f"{label}: 首镜必须在 0±0.02s 开始（实际 {start:g}s）。", [label])
            if previous_end is not None and abs(start - previous_end) > 0.02 + 1e-9:
                kind = "空洞" if start > previous_end else "重叠"
                add("RED", "continuity", f"{label}: 相邻镜{kind} {abs(start - previous_end):.3f}s。", [label])
        previous_end = end if number(end) else None
        camera = scene.get("camera")
        if isinstance(camera, str) and camera in PUSHES:
            push_run.append(label)
        else:
            flush_pushes()
        if "title" in scene:
            if not isinstance(scene["title"], str):
                add("RED", "scene.title", f"{label}: title 存在时必须为字符串。", [label])
            else:
                count = len(TITLE_PUNCTUATION.sub("", scene["title"]))
                if count > 12:
                    add("YELLOW", "long_title", f"{label}: 主标题有效字数 {count}，建议不超过 12。", [label])
    flush_pushes()
    share = title_seconds / total_seconds if total_seconds > 0 else 0.0
    if share > 0.30 + 1e-12:
        add("RED", "title_card_share", f"纯文字卡占比 {share:.1%}，超过 30%。")
    last = scenes[-1]
    if isinstance(last, dict) and last.get("type") == "title-card" and isinstance(last.get("subject"), str) and any(s in last["subject"] for s in ("纯黑", "黑底")):
        add("YELLOW", "black_ending", "结尾建议优先保留压暗地图余烬/航线折返作底。", [str(last.get("id", "末镜"))])
    if track in TRACK_RANGES:
        low, high = TRACK_RANGES[track]
        if not low <= total_seconds <= high:
            add("YELLOW", "duration", f"总时长 {total_seconds:g}s，{track} 轨建议 {low}–{high}s。")
    metrics.update(scene_count=len(scenes), duration_s=total_seconds, title_card_share=share, track=track)
    return finish(findings, metrics)


def finish(findings, metrics):
    counts = {level: sum(f["level"] == level for f in findings) for level in ("GREEN", "YELLOW", "RED")}
    status = "RED" if counts["RED"] else "YELLOW" if counts["YELLOW"] else "GREEN"
    return {"status": status, "summary": counts, "metrics": metrics, "findings": findings}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("timeline", type=Path, help="timeline.json 路径")
    parser.add_argument("--json", action="store_true", help="输出结构化 JSON")
    args = parser.parse_args(argv)
    try:
        with args.timeline.open(encoding="utf-8-sig") as handle:
            data = json.load(handle)
        report = validate(data)
    except (OSError, ValueError, RecursionError) as exc:
        report = finish([{"level": "RED", "code": "read_json", "message": f"无法读取/解析 JSON：{exc}"}], {})
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False))
    else:
        print(f"Timeline: {args.timeline}\n[{report['status']}] GREEN / YELLOW / RED: " + " / ".join(str(report["summary"][s]) for s in ("GREEN", "YELLOW", "RED")))
        for item in report["findings"]:
            print(f"[{item['level']}] {item['message']}")
        if not report["findings"]:
            print("[GREEN] 契约与导演防做坏检查通过。")
    return 1 if report["status"] == "RED" else 0


if __name__ == "__main__":
    sys.exit(main())
