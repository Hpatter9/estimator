"""Shade one room on a floor-plan image (DocuSketch wall-measurement picture or a Keystone scan sketch).

A room is described in estimate.json under sketches[].rooms[<room name>] by ONE of:
  {"at": [x, y]}                      a point inside the room; the room is filled out to its walls
  {"at": [[x, y], ...], "cuts": [[x1, y1, x2, y2], ...]}
                                      several points, and straight lines that close an open side
                                      (an open-plan room has no wall where it meets the next one)
  {"area": [[x, y], [x, y], ...]}     the room's corners, when filling can't work (stairs, cabinets)
All numbers are fractions of the picture (0-1, from its top left), so they survive resizing.
Pillow only.
"""
import sys

from PIL import Image, ImageDraw, ImageFilter, ImageChops

TINT = (74, 144, 194)      # Forefront sky blue
LIGHT = 205                # brighter than this is open floor
MAX_SHARE = 0.95           # a fill bigger than this share of the picture has leaked
BIG_SHARE = 0.55           # bigger than this is fine for a plan of one room, but not if it also covers another room
WORK = 1000                # the picture is worked on at this many pixels on its long side: bigger is only slower


def _pts(v):
    if not v:
        return []
    return [v] if isinstance(v[0], (int, float)) else list(v)


def room_mask(img, spec, others=()):
    """Black/white mask of the room, or None when it can't be found (the caller then marks a dot). `others`: the "at"
    points of the plan's other rooms, to tell a big room from a fill that ran through the whole house."""
    w, h = img.size
    px = lambda p: (int(round(p[0] * (w - 1))), int(round(p[1] * (h - 1))))
    mask = Image.new("L", (w, h), 0)
    if spec.get("area"):
        ImageDraw.Draw(mask).polygon([px(p) for p in spec["area"]], fill=255)
        return mask
    seeds = _pts(spec.get("at"))
    if not seeds:
        return None
    # 0 = wall or line, 255 = open floor; a white frame so "outside" is one piece
    floor = img.convert("L").point(lambda v: 255 if v > LIGHT else 0)
    d = ImageDraw.Draw(floor)
    d.rectangle([0, 0, w - 1, h - 1], outline=255)
    for c in spec.get("cuts") or []:
        d.line([px(c[:2]), px(c[2:])], fill=0, width=2)
    work = floor.copy()
    for s in seeds:
        x, y = px(s)
        spot = next(((x + dx, y + dy) for r in range(0, 7) for dx in range(-r, r + 1) for dy in range(-r, r + 1)
                     if 0 <= x + dx < w and 0 <= y + dy < h and work.getpixel((x + dx, y + dy)) == 255), None)
        if spot:
            ImageDraw.floodfill(work, spot, 128)
    mask = work.point(lambda v: 255 if v == 128 else 0)
    share = mask.histogram()[255] / (w * h)
    if mask.getpixel((0, 0)) or share > MAX_SHARE or share * w * h < 20:
        return None                                    # leaked outside, swallowed the floor, or found nothing
    if share > BIG_SHARE and any(p not in seeds and mask.getpixel(px(p)) for o in others for p in _pts(o)):
        return None                                    # ran through an open side into the other rooms
    # lettering and door swings inside the room: close small gaps, then fill anything fully surrounded
    mask = mask.filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.MinFilter(5))
    outside = ImageChops.invert(mask)
    ImageDraw.Draw(outside).rectangle([0, 0, w - 1, h - 1], outline=255)
    ImageDraw.floodfill(outside, (0, 0), 128)
    holes = outside.point(lambda v: 255 if v == 255 else 0)
    return ImageChops.lighter(mask, holes)


def big_note(mask):
    """What to check when the shading covers most of the plan ("" when it doesn't): from the picture alone, one big room
    and a fill that ran through every open door look the same."""
    share = mask.histogram()[255] / (mask.width * mask.height) if mask is not None else 0
    return (f"the shading covers {share:.0%} of the plan. That's right when the plan shows only this room; otherwise it ran "
            "into the other rooms: add a cut or use area.") if share > BIG_SHARE else ""


def _walls_kept(img, size):
    """A smaller grey copy that keeps every thin wall: shrinking normally fades a 1-pixel line until the fill leaks."""
    k = int(img.width / size[0]) + 1
    return img.convert("L").filter(ImageFilter.MinFilter(k + 1 - k % 2)).resize(size, Image.NEAREST)


def highlight(image, spec, tint=TINT, fade=True, scale=2, others=(), name=""):
    """The picture with one room shaded and the rest faded back, enlarged up to `scale` times but never past WORK
    pixels on its long side (a bigger picture is shrunk to that). Says on stderr when the shading needs a look. Returns a
    PIL image."""
    img = (Image.open(image) if isinstance(image, str) else image).convert("RGB")
    k = min(scale or 1, WORK / max(img.size))
    size = (max(1, round(img.width * k)), max(1, round(img.height * k)))
    plan = _walls_kept(img, size) if k < 1 else None
    img = img.resize(size, Image.LANCZOS)
    mask = room_mask(plan or img, spec or {}, others)
    if note := big_note(mask):
        print(f"! {name or 'This room'}: {note}", file=sys.stderr)
    out = Image.blend(img, Image.new("RGB", img.size, "white"), 0.45) if fade else img.copy()
    if mask is None:
        seeds = _pts((spec or {}).get("at"))
        if seeds:                                      # fall back to a marker
            x, y = seeds[0][0] * img.width, seeds[0][1] * img.height
            r = max(8, img.width // 45)
            d = ImageDraw.Draw(out)
            d.ellipse([x - r, y - r, x + r, y + r], fill=tint, outline="white", width=3)
        return out
    wash = Image.blend(Image.new("RGB", img.size, "white"), Image.new("RGB", img.size, tint), 0.55)
    shaded = ImageChops.multiply(img, wash)            # walls, sizes and labels stay readable through the tint
    out.paste(shaded, (0, 0), mask)
    edge = ImageChops.subtract(mask.filter(ImageFilter.MaxFilter(5)), mask)
    out.paste(Image.new("RGB", img.size, tint), (0, 0), edge)
    return out


if __name__ == "__main__":
    import json
    highlight(sys.argv[1], json.loads(sys.argv[2])).save(sys.argv[3])
