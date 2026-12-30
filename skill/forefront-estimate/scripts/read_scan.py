#!/usr/bin/env python3
"""Room measurements from a Keystone Scan file (room-scan-<job>-<date>.json, measured with an iPhone's LiDAR) - no
AI, no extra packages.

    python read_scan.py room-scan-3212-20261125-1410.json
    python read_scan.py room-scan-3212-20261125-1410.json --height "Kitchen=9" --json rooms.json

Prints one line per room: ceiling height, floor SF, wall SF (doors, windows and openings taken out), floor perimeter
LF (doorways and open walls taken out: that's the baseboard run) and ceiling perimeter LF, then the scanner's warnings
(a size to check, rooms that overlap), big rooms that were scanned in parts and put together, and each room's doors,
windows, openings and the fixtures the scanner recognised. Rooms come level by level (with each level's totals) when the
scan has levels, closets say which room they belong to, and cabinets and countertop are the app's own count. The numbers come straight from the scan, so they're not
read off a picture. --height replaces a room's measured ceiling height (wall SF is worked out again from it;
under a sloped ceiling it is the highest point, and every wall moves by the same amount).
"""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path


LEVELS = ["Basement", "Main level", "Upper level"]
CABINETS = {"base_lf": "baseLF", "upper_lf": "upperLF", "full_height_lf": "tallLF", "countertop_sf": "counterSF"}


@dataclass
class ScanRoom:
    name: str
    level: str
    height_ft: float
    floor_sf: float
    ceiling_perimeter_lf: float
    floor_perimeter_lf: float
    wall_sf: float
    openings_sf: float = 0.0
    openings: list[str] = field(default_factory=list)
    fixtures: list[str] = field(default_factory=list)
    walls_lf: list[float] = field(default_factory=list)
    curved_walls: list[str] = field(default_factory=list)
    # Stairs, railings and the like (what the scanner can't see), added by hand or measured with the camera.
    extras: list[dict] = field(default_factory=list)
    notes: str = ""
    # The scanner's own warnings: read them before using the room's numbers.
    check: list[str] = field(default_factory=list)
    parts: int = 1                       # a big room scanned in parts: the app has already put them together
    overlap_sf: float = 0.0              # floor seen by more than one part, counted once
    ceiling_sf: float | None = None      # only when it isn't the floor: a sloped ceiling's real area, typed by Hunter
    part_of: str = ""                    # a closet: the room it belongs to
    # Worked out by the app from the cabinets it saw (or typed): base_lf, upper_lf, full_height_lf, countertop_sf.
    cabinets: dict | None = None
    cabinets_typed: bool = False         # Hunter typed them himself
    fixed: list[str] = field(default_factory=list)  # sizes Hunter put right by hand; already in the numbers above


def _ft_in(v: float) -> str:
    total = round(v * 12)
    return f"{total // 12}' {total % 12}\""


def _extra(x: dict) -> str:
    """An item added by hand in the app: "railing 14' 6" long, 32 balusters, 3' 0" tall (oak, iron balusters)"."""
    kind = x.get("kind", "item")
    bits = []
    if x.get("lengthFt"):
        bits.append(f"{_ft_in(x['lengthFt'])} long")
    if x.get("count"):
        bits.append(f"{x['count']} " + {"stairs": "steps", "railing": "balusters"}.get(kind, "of them"))
    if x.get("widthFt"):
        bits.append(f"{_ft_in(x['widthFt'])} wide")
    if x.get("heightFt"):
        bits.append(f"{_ft_in(x['heightFt'])} {'rise' if kind == 'stairs' else 'tall'}")
    return f"{kind}: " + ", ".join(bits) + (f" ({x['note']})" if x.get("note") else "")


def _checks(v) -> list[str]:
    """The room's "check" as plain lines: a line, a list of them, or {"overlap": "...", ...}."""
    if isinstance(v, dict):
        v = list(v.values())
    out = []
    for x in v if isinstance(v, list) else [v]:
        out += _checks(x) if isinstance(x, (list, dict)) else [x.strip()] if isinstance(x, str) and x.strip() else []
    return out


def read_scan(path: Path, heights: dict[str, float] | None = None) -> list[ScanRoom]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if data.get("app") != "Keystone Scan":
        raise SystemExit(f"{path} isn't a Keystone Scan file.")
    heights = {k.lower(): v for k, v in (heights or {}).items()}
    rooms: list[ScanRoom] = []
    ids: list[tuple] = []
    for r in data.get("rooms", []):
        name = r.get("name") or f"Room {len(rooms) + 1}"
        walls = r.get("walls", [])
        doors, windows, holes = r.get("doors", []), r.get("windows", []), r.get("openings", [])
        ceiling_lf = sum(w.get("lengthFt", 0) for w in walls) or r.get("perimeterLF", 0)
        height = heights.get(name.lower(), r.get("ceilingHeightFt") or 8.0)
        openings_sf = sum(o.get("widthFt", 0) * o.get("heightFt", 0) for o in doors + windows + holes)
        # A wall's area from its own height, unless the height was given: then every wall is that tall.
        # A wall with a sloped or vaulted top carries its own area (areaSF) from its outline.
        # A room with one keeps its slope: every wall goes up or down by the same amount.
        gross = sum(w.get("areaSF") or w.get("lengthFt", 0) * w.get("heightFt", height) for w in walls)
        if name.lower() in heights:
            sloped = any(w.get("areaSF") for w in walls)
            more = height - (r.get("ceilingHeightFt") or height)
            gross = max(0.0, gross + more * ceiling_lf) if sloped else ceiling_lf * height if walls else 0.0
        # Baseboard runs along the floor, so doorways and open walls (not windows) come out of it.
        floor_lf = max(0.0, ceiling_lf - sum(o.get("widthFt", 0) for o in doors + holes))
        rooms.append(ScanRoom(
            name=name,
            level=(r.get("level") or "").strip(),
            height_ft=round(height, 2),
            floor_sf=round(r.get("floorAreaSF", 0.0), 2),
            ceiling_perimeter_lf=round(ceiling_lf, 2),
            floor_perimeter_lf=round(floor_lf, 2),
            wall_sf=round(max(0.0, gross - openings_sf), 2),
            openings_sf=round(openings_sf, 2),
            openings=[f"{o['kind']} {_ft_in(o.get('widthFt', 0))} x {_ft_in(o.get('heightFt', 0))}" for o in doors + windows + holes if "kind" in o],
            fixtures=[f"{x.get('kind', '?')} {_ft_in(x.get('widthFt', 0))} x {_ft_in(x.get('depthFt', 0))}" + (f", {_ft_in(x['heightFt'])} rise, about {x['steps']} steps" if x.get("steps") else "") for x in r.get("objects", [])],
            curved_walls=[f"{_ft_in(w.get('lengthFt', 0))} along the curve" + (f" (radius {_ft_in(w['radiusFt'])})" if w.get("radiusFt") else "") for w in walls if w.get("curved")],
            extras=[{k: v for k, v in x.items() if k != "id" and v is not None} for x in r.get("extras", []) or []],
            walls_lf=[round(w.get("lengthFt", 0), 2) for w in walls],
            notes=(r.get("notes") or "").strip(),
            check=_checks(r.get("check")),
            parts=int(r.get("parts") or 1),
            overlap_sf=round(float(r.get("overlapSF") or 0), 2),
            ceiling_sf=round(r["ceilingAreaSF"], 2) if r.get("ceilingTyped") and r.get("ceilingAreaSF") else None,
            cabinets={k: round(float(c.get(v) or 0), 1) for k, v in CABINETS.items()} if (c := r.get("cabinets")) else None,
            cabinets_typed=bool((r.get("cabinets") or {}).get("typed")),
            fixed=[x for x in r.get("fixed") or [] if isinstance(x, str)],
        ))
        ids.append((r.get("id"), r.get("partOf")))
    # Two rooms with the same name get (1), (2), as the ESX reader did.
    counts: dict[str, int] = {}
    for r in rooms:
        counts[r.name] = counts.get(r.name, 0) + 1
    seen: dict[str, int] = {}
    for r in rooms:
        if counts[r.name] > 1:
            seen[r.name] = seen.get(r.name, 0) + 1
            r.name = f"{r.name} ({seen[r.name]})"
    # A closet names the room it belongs to and is listed right after it, level by level from the bottom up.
    names = {i: r.name for (i, _), r in zip(ids, rooms) if i}
    for (i, of), r in zip(ids, rooms):
        r.part_of = names.get(of, "") if of != i else ""
    order = {r.name: n for n, r in enumerate(rooms)}
    levels: list[str] = []
    for r in rooms:
        if r.level not in levels:
            levels.append(r.level)
    levels.sort(key=lambda x: LEVELS.index(x) if x in LEVELS else 99 if not x else 10)
    return sorted(rooms, key=lambda r: (levels.index(r.level), order[r.part_of or r.name], bool(r.part_of), order[r.name]))


def _cabinets(c: dict) -> str:
    said = {"base_lf": "base {:g} LF", "upper_lf": "uppers {:g} LF", "full_height_lf": "full-height {:g} LF", "countertop_sf": "countertop {:g} SF"}
    return ", ".join(t.format(c[k]) for k, t in said.items() if c.get(k)) or "none"


def main(argv=None) -> int:
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("scan", type=Path)
    a.add_argument("--height", action="append", default=[], help='a room\'s real ceiling height: "Kitchen=9"')
    a.add_argument("--json", type=Path, help="also save the rooms as JSON")
    args = a.parse_args(argv)
    heights: dict[str, float] = {}
    for h in args.height:
        name, _, ft = h.rpartition("=")
        heights[name.strip()] = float(ft)
    rooms = read_scan(args.scan, heights)
    for name in heights:
        if not any(r.name.lower() == name.lower() for r in rooms):
            print(f"! no room named {name!r}", file=sys.stderr)
    data = json.loads(args.scan.read_text(encoding="utf-8"))
    print(f"Keystone Scan of #{data.get('jobNumber', '?')} {data.get('jobName', '')} ({len(rooms)} rooms, iPhone LiDAR)")
    print(f"{'Room':<26} {'Ht ft':>6} {'Floor SF':>9} {'Wall SF':>8} {'Floor LF':>9} {'Ceil LF':>8}")
    levels = list(dict.fromkeys(r.level for r in rooms))
    level = None
    for r in rooms:
        if levels != [""] and r.level != level:
            level = r.level
            on = [x for x in rooms if x.level == level]
            print(f"-- {level or 'No level set'}: {sum(x.floor_sf for x in on):.2f} SF floor, {sum(x.wall_sf for x in on):.2f} SF walls, {sum(x.floor_perimeter_lf for x in on):.2f} LF floor perimeter")
        print(f"{r.name[:26]:<26} {r.height_ft:>6.2f} {r.floor_sf:>9.2f} {r.wall_sf:>8.2f} {r.floor_perimeter_lf:>9.2f} {r.ceiling_perimeter_lf:>8.2f}")
    # Warnings first, before anyone uses the numbers.
    if any(r.check for r in rooms):
        print("\n! CHECK THESE SIZES before using them (the scanner's own warnings):")
        for r in rooms:
            for c in r.check:
                print(f"  ! {r.name}: {c}")
        print()
    for r in rooms:
        if r.parts > 1:
            seen = f"; the {r.overlap_sf:.0f} SF seen twice is counted once" if r.overlap_sf else ""
            print(f"  {r.name}: scanned in {r.parts} parts, already put together above{seen}")
    for r in rooms:
        if r.ceiling_sf:
            print(f"  {r.name}: ceiling {r.ceiling_sf:.2f} SF (typed in the app; not the same as the floor)")
    for r in rooms:
        if r.part_of:
            print(f"  {r.name}: closet of {r.part_of}, measured on its own (not in that room's line)")
        if r.cabinets:
            print(f"  {r.name}: {'cabinets Hunter typed in the app' if r.cabinets_typed else 'cabinets the scanner saw'}: {_cabinets(r.cabinets)}")
        if r.fixed:
            print(f"  {r.name}: sizes Hunter put right by hand (already in the numbers above): {'; '.join(r.fixed)}")
    for r in rooms:
        extra = r.openings + [f"fixture: {f}" for f in r.fixtures] + [f"curved wall {c}" for c in r.curved_walls] + [_extra(x) for x in r.extras]
        if extra:
            print(f"  {r.name}: " + "; ".join(extra))
    # Notes Hunter typed on a room in the app (damage, materials, what's being replaced).
    said = [r for r in rooms if r.notes]
    if said:
        print("\nRoom notes:")
        for r in said:
            print(f"  {r.name}: {r.notes}")
    if args.json:
        args.json.write_text(json.dumps([asdict(r) for r in rooms], indent=2), encoding="utf-8")
        print(f"\nSaved {len(rooms)} rooms to {args.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
