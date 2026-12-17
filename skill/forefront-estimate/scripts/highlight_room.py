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
from PIL import Image, ImageDraw, ImageFilter, ImageChops

TINT = (74, 144, 194)      # Forefront sky blue
LIGHT = 205                # brighter than this is open floor
MAX_SHARE = 0.55           # a fill bigger than this share of the picture has leaked


def _pts(v):
    if not v:
        return []
    return [v] if isinstance(v[0], (int, float)) else list(v)


def room_mask(img, spec):
    """Black/white mask of the room, or None when it can't be found (the caller then marks a dot)."""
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
    if mask.getpixel((0, 0)) or mask.histogram()[255] > MAX_SHARE * w * h or mask.histogram()[255] < 20:
        return None                                    # leaked outside, swallowed the floor, or found nothing
    # lettering and door swings inside the room: close small gaps, then fill anything fully surrounded
    mask = mask.filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.MinFilter(5))
    outside = ImageChops.invert(mask)
    ImageDraw.Draw(outside).rectangle([0, 0, w - 1, h - 1], outline=255)
    ImageDraw.floodfill(outside, (0, 0), 128)
    holes = outside.point(lambda v: 255 if v == 255 else 0)
    return ImageChops.lighter(mask, holes)


def highlight(image, spec, tint=TINT, fade=True, scale=2):
    """The picture with one room shaded and the rest faded back. Returns a PIL image."""
    img = (Image.open(image) if isinstance(image, str) else image).convert("RGB")
    if scale and scale > 1:
        img = img.resize((img.width * scale, img.height * scale), Image.LANCZOS)
    mask = room_mask(img, spec or {})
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
    import json, sys
    highlight(sys.argv[1], json.loads(sys.argv[2])).save(sys.argv[3])
