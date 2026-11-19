"""
Turn each exercise GIF into two clean key-pose stills: ① start and ② end.

Why: the GIFs are 8-frame loops whose in-between frames were rendered
independently, so the figure jumps around (ground line moves, body shifts
sideways). People read that as teleporting, not as a movement. Two stable
key poses crossfaded slowly in the browser read much better, and are a
fraction of the size.

Per exercise:
  1. A = first frame; B = the frame that differs most from A (the far end
     of the movement).
  2. Register B onto A by brute-force translation. The static parts (feet,
     hands on the floor, the machine, the pull-up bar) match exactly when
     aligned while the moving limbs never do, so the minimum-difference
     offset is the one that pins the static parts in place.
  3. Crop both to the union of their figures plus padding, so small figures
     (band exercises shot from far away) fill the frame.

Usage (needs Pillow):
    python3 scripts/extract-key-poses.py
Reads the source GIFs from assets/exercise-gifs/ (not deployed) and writes
public/exercises/poses/<id>-a.webp and <id>-b.webp.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageFilter, ImageStat

ROOT = Path(__file__).resolve().parent.parent
GIF_DIR = ROOT / "assets" / "exercise-gifs"
OUT_DIR = ROOT / "public" / "exercises" / "poses"
DATA = ROOT / "src" / "lib" / "workout" / "exercise-data.ts"

# Most GIFs are the v3 render; these two were re-rendered later.
GIF_VERSION = {"barbell-glute-bridge": "v5", "cable-seated-rear-lateral-raise": "v4"}

SEARCH = 56          # max registration shift, in source pixels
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
    region = (max(x0 - SEARCH, 0), band_top, min(x1 + SEARCH, a.width), min(y1 + 6, a.height))
    ga = a.convert("L").crop(region)
    best = None
    for dx in range(-SEARCH, SEARCH + 1, STEP):
        gb = shift(b, dx, dy, fill).convert("L").crop(region)
        # Small distance penalty: between near-equal matches, move less.
        score = diff(ga, gb) + 0.004 * abs(dx)
        if best is None or score < best[0]:
            best = (score, dx)
    dx = best[1]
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


def exercise_sources() -> dict[str, Path]:
    ids = re.findall(r'^\s+id: "([a-z0-9-]+)",', DATA.read_text(), re.M)
    return {i: GIF_DIR / f"{i}-{GIF_VERSION.get(i, 'v3')}.gif" for i in ids}


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    report = {}
    for eid, src in exercise_sources().items():
        if not src.exists():
            print(f"!! missing {src.name}", file=sys.stderr)
            continue
        frames = load_frames(src)
        a = frames[0]
        bg = background(a)
        b = max(frames, key=lambda f: diff(a, f))
        b, dx, dy = register(a, b, bg)

        boxes = [bb for bb in (figure_bbox(a, bg), figure_bbox(b, bg)) if bb]
        union = (
            min(bb[0] for bb in boxes), min(bb[1] for bb in boxes),
            max(bb[2] for bb in boxes), max(bb[3] for bb in boxes),
        )
        crop = square_crop(union, a.size, PAD)
        side = crop[2] - crop[0]
        out = min(side, MAX_SIZE)
        for tag, img in (("a", a), ("b", b)):
            img.crop(crop).resize((out, out), Image.LANCZOS).save(
                OUT_DIR / f"{eid}-{tag}.webp", quality=82, method=6
            )
        report[eid] = {"shift": [dx, dy], "crop": side, "frames": len(frames)}
        print(f"{eid:38} shift=({dx:+3},{dy:+3})  crop={side}px")

    (GIF_DIR / "_pose-report.json").write_text(json.dumps(report, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
