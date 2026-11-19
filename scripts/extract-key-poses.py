"""
Turn each exercise GIF into a few clean key-pose stills.

Why: the GIFs are short loops whose in-between frames were rendered
independently, so the figure jumps around (ground line moves, body shifts
sideways) and the key in-between phases flash by in 120ms. People read that
as teleporting. Stable key poses crossfaded slowly in the browser, each with
a label, read much better, and are a fraction of the size.

Most exercises get two phases, picked automatically: the first frame and the
frame furthest from it. Multi-phase moves (burpee, clean & press...) are
listed in PHASES with hand-picked frames and labels; their in-between
phases do exist in the GIFs, just only for 120ms each.

Per exercise:
  1. Pick the phase frames.
  2. Register every phase onto the first: pin the lowest figure row (the
     floor) and search horizontally on the ground-contact band, where feet,
     hands and equipment stay put while the body moves.
  3. Crop all phases to the union of their figures plus padding, so small
     figures (band exercises shot from far away) fill the frame.

Usage (needs Pillow):
    python3 scripts/extract-key-poses.py
Reads assets/exercise-gifs/ and assets/exercise-storyboards/ (not deployed),
writes public/exercises/poses/<id>-<n>.webp and src/lib/workout/pose-phases.json.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageFilter, ImageStat

ROOT = Path(__file__).resolve().parent.parent
GIF_DIR = ROOT / "assets" / "exercise-gifs"
BOARD_DIR = ROOT / "assets" / "exercise-storyboards"
OUT_DIR = ROOT / "public" / "exercises" / "poses"
DATA = ROOT / "src" / "lib" / "workout" / "exercise-data.ts"
EXPANDED = ROOT / "src" / "lib" / "workout" / "exercise-data-expanded.json"
LABELS_OUT = ROOT / "src" / "lib" / "workout" / "pose-phases.json"

# Most GIFs are the v3 render; these were re-rendered upstream later and the
# table mirrors DEMO_ASSET_VERSION_BY_ID in liannaar-workout. (bear-crawl v6,
# for one, is a side view; v3's back view made start and end look the same.)
GIF_VERSION = {
    "band-triceps-pushdown": "v4",
    "bear-crawl": "v6",
    "cable-one-arm-lateral-raise": "v4",
    "cable-rope-hammer-curl": "v4",
    "cable-seated-rear-lateral-raise": "v4",
    "dumbbell-thruster": "v4",
    "inchworm-walkout": "v4",
    "inverted-row": "v6",
    "jumping-jack": "v4",
    "kettlebell-floor-press": "v6",
    "kettlebell-halo": "v4",
    "scapular-pull-up": "v4",
    "skater-jump": "v5",
}

DEFAULT_LABELS = ["起始姿势", "动作到位"]

# Hand-picked phases. `frames` index into the GIF; `air` marks frames where
# the figure is off the floor, which must not be pinned to the floor line.
# `register: False` keeps raw frame positions: in continuous sequences the
# frames already share one camera, and phases with different floor contacts
# (standing on feet vs. plank on hands and feet) can't be aligned anyway.
PHASES: dict[str, dict] = {
    "burpee": {
        "register": False,
        "frames": [0, 2, 3, 4, 5, 6],
        "labels": ["站立", "下蹲撑地", "跳成平板", "俯卧撑", "收腿回蹲", "向上跳"],
        "air": [6],
    },
    "dumbbell-burpee": {
        "register": False,
        "frames": [0, 2, 3, 4, 5, 6],
        "labels": ["持铃站立", "下蹲放铃", "跳成平板", "俯卧撑", "收腿回蹲", "持铃站起"],
    },
    "barbell-clean-and-press": {
        "frames": [0, 2, 4, 6],
        "labels": ["准备", "发力拉起", "翻到肩前", "推过头顶"],
    },
    "kettlebell-one-arm-clean-and-jerk": {
        "frames": [0, 2, 3, 6],
        "labels": ["准备", "拉起壶铃", "翻到肩前", "推过头顶"],
    },
    "mountain-climber": {
        "frames": [0, 2, 4],
        "labels": ["高位平板", "一侧膝盖收向胸口", "换另一侧"],
    },
    "bear-crawl": {
        "register": False,
        "frames": [0, 4, 11],
        "labels": ["四点支撑，膝盖离地", "对侧手脚向前", "换另一侧"],
    },
    # ── expanded catalogue (synced from upstream) ─────────────────────
    # Compound moves: the 9-frame renders show their middle phases in the
    # transition frames (#2, #3, #6), and frame #7 is the last phase rather
    # than a return to the start.
    "dumbbell-man-maker": {
        "frames": [0, 2, 4, 6, 7],
        "labels": ["平板撑铃", "俯卧撑", "单臂划船", "翻铃下蹲", "推过头顶"],
    },
    "dumbbell-squat-clean": {
        "frames": [0, 2, 4, 7],
        "labels": ["站立持铃", "屈髋蓄力", "下蹲接铃", "站起"],
    },
    "barbell-hang-power-clean": {
        "frames": [0, 2, 4],
        "labels": ["悬垂站立", "屈髋蓄力", "翻到肩前"],
    },
    "kettlebell-snatch": {
        "frames": [0, 2, 7],
        "labels": ["准备", "拉起壶铃", "锁定头顶"],
    },
    "dumbbell-thruster": {
        "frames": [0, 4, 9],
        "labels": ["铃在肩前", "下蹲", "站起推过头顶"],
    },
    "barbell-thruster": {
        "frames": [0, 3, 6],
        "labels": ["杠铃在肩前", "下蹲", "站起推过头顶"],
    },
    "kettlebell-thruster": {
        "frames": [0, 3, 6],
        "labels": ["壶铃在胸前", "下蹲", "站起推过头顶"],
    },
    "band-thruster": {
        "frames": [0, 3, 6],
        "labels": ["弹力带在肩前", "下蹲", "站起推过头顶"],
    },
    "cable-clean-and-press": {
        "frames": [0, 3, 5],
        "labels": ["俯身握把", "拉到肩前", "推过头顶"],
    },
    "band-clean-and-press": {
        "frames": [0, 3, 6],
        "labels": ["站立", "拉到肩前", "推过头顶"],
    },
    "inchworm-walkout": {
        "register": False,
        "frames": [0, 2, 6, 9],
        "labels": ["站立", "俯身手触地", "手走成平板", "手走回站起"],
    },
    "jumping-jack": {
        "register": False,
        "frames": [0, 4, 7],
        "labels": ["并腿站立", "跳开，手臂侧举", "手臂举过头顶"],
    },
    "skater-jump": {
        "register": False,
        "frames": [0, 4, 7],
        "labels": ["单腿落地", "侧向跳起", "另一侧落地"],
    },
    # The v5 GIF splices frames from two camera angles, so it looks like the
    # lifter rotates. The 3x2 storyboard it came from is one consistent angle.
    "barbell-glute-bridge": {
        "storyboard": "barbell-glute-bridge.png",
        "grid": (3, 2),
        "cells": [(0, 0), (0, 1)],
        "labels": ["仰卧，杠铃压在髋部", "臀部发力顶到最高"],
    },
}

SEARCH = 56          # max vertical correction, in source pixels
SEARCH_X = 120       # max horizontal registration shift: some 9-frame
                     # renders drift sideways by ~100px between holds
STEP = 2             # search granularity
BAND = 0.14          # bottom fraction of the figure used for registration
FG_THRESHOLD = 28    # how far from the background colour counts as figure
PAD = 0.10           # padding around the figure, as a fraction of crop size
MAX_SIZE = 480


def load_frames(path: Path) -> list[Image.Image]:
    im = Image.open(path)
    frames = []
    try:
        while True:
            frames.append(im.convert("RGB").copy())
            im.seek(im.tell() + 1)
    except EOFError:
        pass
    return frames


def diff(a: Image.Image, b: Image.Image) -> float:
    return sum(ImageStat.Stat(ImageChops.difference(a, b)).mean)


def background(img: Image.Image) -> tuple[int, int, int]:
    w, h = img.size
    corners = [img.getpixel(p) for p in [(2, 2), (w - 3, 2), (2, h - 3), (w - 3, h - 3)]]
    return tuple(sorted(c[i] for c in corners)[1] for i in range(3))  # type: ignore[return-value]


def shift(img: Image.Image, dx: int, dy: int, fill) -> Image.Image:
    out = Image.new("RGB", img.size, fill)
    out.paste(img, (dx, dy))
    return out


def figure_mask(img: Image.Image, bg) -> Image.Image:
    mask = ImageChops.difference(img, Image.new("RGB", img.size, bg)).convert("L")
    mask = mask.point(lambda v: 255 if v > FG_THRESHOLD else 0)
    # Opening removes thin strokes: the floor line runs edge to edge and
    # would otherwise make every bbox full-width.
    return mask.filter(ImageFilter.MinFilter(5)).filter(ImageFilter.MaxFilter(5))


def figure_bbox(img: Image.Image, bg) -> tuple[int, int, int, int] | None:
    return figure_mask(img, bg).getbbox()


def register(a: Image.Image, b: Image.Image, fill) -> tuple[Image.Image, int, int]:
    """Align B to A on the ground-contact band only.

    Feet, hands on the floor and equipment bases stay put during a rep;
    the rest of the body is supposed to move, so comparing whole images
    would drag B until the two silhouettes overlap — e.g. lifting the
    bottom of a squat up to the standing torso, feet floating in the air.
    """
    box_a, box_b = figure_bbox(a, fill), figure_bbox(b, fill)
    if box_a is None or box_b is None:
        return b, 0, 0
    # Vertical: everything in the catalogue rests on the floor (the pull-up
    # bar's posts too), so the lowest figure row is the floor in both
    # frames. Pin it directly instead of searching — a 2-D search finds
    # false matches, e.g. a squat's wide stance lined up beside the
    # standing one.
    dy = box_a[3] - box_b[3]
    if abs(dy) > SEARCH:
        dy = 0
    # Horizontal: 1-D search on the ground-contact band.
    x0, y0, x1, y1 = box_a
    band_top = int(y1 - (y1 - y0) * BAND)
    region = (max(x0 - SEARCH_X, 0), band_top, min(x1 + SEARCH_X, a.width), min(y1 + 6, a.height))
    ga = a.convert("L").crop(region)
    best = None
    for dx in range(-SEARCH_X, SEARCH_X + 1, STEP):
        gb = shift(b, dx, dy, fill).convert("L").crop(region)
        # Small distance penalty: between near-equal matches, move less.
        score = diff(ga, gb) + 0.004 * abs(dx)
        if best is None or score < best[0]:
            best = (score, dx)
    dx = best[1]
    if abs(dx) >= SEARCH_X:
        # The best match sits on the search boundary, so the real optimum
        # (if any) is outside it: typically a move where the feet travel
        # (lunges, step-ups, skater jumps) and the contact band can't be
        # matched. Leave the frame where the renderer put it.
        return b, 0, 0
    return shift(b, dx, dy, fill), dx, dy


def square_crop(box, size, pad):
    (x0, y0, x1, y1), (w, h) = box, size
    side = max(x1 - x0, y1 - y0)
    side = int(side * (1 + 2 * pad))
    side = min(side, w, h)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    left = int(min(max(cx - side / 2, 0), w - side))
    top = int(min(max(cy - side / 2, 0), h - side))
    return (left, top, left + side, top + side)


def exercise_ids() -> list[str]:
    base = re.findall(r'^\s+id: "([a-z0-9-]+)",', DATA.read_text(), re.M)
    expanded = json.loads(EXPANDED.read_text())
    return base + [e["id"] for e in expanded]


def storyboard_cells(spec: dict) -> list[Image.Image]:
    board = Image.open(BOARD_DIR / spec["storyboard"]).convert("RGB")
    cols, rows = spec["grid"]
    w, h = board.width // cols, board.height // rows
    side = min(w, h)
    cells = []
    for col, row in spec["cells"]:
        cx, cy = col * w + w // 2, row * h + h // 2
        cells.append(board.crop((cx - side // 2, cy - side // 2, cx + side // 2, cy + side // 2)))
    return cells


def phase_frames(eid: str) -> tuple[list[Image.Image], list[str], set[int]] | None:
    """Return (frames, labels, indices of airborne frames) for one exercise."""
    spec = PHASES.get(eid, {})
    if "storyboard" in spec:
        return storyboard_cells(spec), spec["labels"], set()
    src = GIF_DIR / f"{eid}-{GIF_VERSION.get(eid, 'v3')}.gif"
    if not src.exists():
        print(f"!! missing {src.name}", file=sys.stderr)
        return None
    frames = load_frames(src)
    if "frames" in spec:
        picked = [frames[i] for i in spec["frames"]]
        air = {spec["frames"].index(i) for i in spec.get("air", [])}
        if spec.get("register") is False:
            air = set(range(len(picked)))
        return picked, spec["labels"], air
    a = frames[0]
    if len(frames) == 9:
        # The 9-frame renders (most of the expanded catalogue) hold three
        # poses: start (#0-1), end (#4-5), back to start (#7-8). Use the
        # author's own holds; "the frame furthest from #0" is fooled by
        # re-render jitter and sometimes picks a near-duplicate of #0.
        return [a, frames[4]], DEFAULT_LABELS, set()
    b = max(frames, key=lambda f: diff(a, f))
    return [a, b], DEFAULT_LABELS, set()


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for old in OUT_DIR.glob("*.webp"):
        old.unlink()
    report, labels_out = {}, {}
    for eid in exercise_ids():
        picked = phase_frames(eid)
        if picked is None:
            continue
        frames, labels, air = picked
        assert len(frames) == len(labels), eid
        first = frames[0]
        bg = background(first)
        aligned, shifts = [first], [(0, 0)]
        for i, frame in enumerate(frames[1:], start=1):
            if i in air:
                aligned.append(frame)
                shifts.append((0, 0))
            else:
                img, dx, dy = register(first, frame, bg)
                aligned.append(img)
                shifts.append((dx, dy))

        boxes = [bb for bb in (figure_bbox(f, bg) for f in aligned) if bb]
        union = (
            min(bb[0] for bb in boxes), min(bb[1] for bb in boxes),
            max(bb[2] for bb in boxes), max(bb[3] for bb in boxes),
        )
        crop = square_crop(union, first.size, PAD)
        side = crop[2] - crop[0]
        out = min(side, MAX_SIZE)
        for n, img in enumerate(aligned):
            img.crop(crop).resize((out, out), Image.LANCZOS).save(
                OUT_DIR / f"{eid}-{n}.webp", quality=82, method=6
            )
        labels_out[eid] = labels
        report[eid] = {"shifts": shifts, "crop": side}
        print(f"{eid:38} phases={len(frames)}  shifts={shifts}  crop={side}px")

    LABELS_OUT.write_text(json.dumps(labels_out, ensure_ascii=False, indent=1) + "\n")
    (GIF_DIR / "_pose-report.json").write_text(json.dumps(report, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
