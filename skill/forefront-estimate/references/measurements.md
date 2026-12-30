# Measurements

Use the first source that exists, and write down each room's source: scan, plan, earlier job, sister unit, sized from
photos. **Never invent a size for a room that isn't in the source, and never carry over a guess.** Mark it unmeasured
and ask.

## 1. Keystone Scan (iPhone LiDAR)

`room-scan-<job>-<date>.json`, usually in `sketch/`. Run `python scripts/read_scan.py <file> --json rooms.json`.

- It gives ceiling height, floor SF, wall SF (openings out), floor perimeter LF (doorways out: the baseboard run),
  ceiling perimeter LF, doors, windows and the fixtures it saw. Use them as they are. The heights are measured, so no 8'
  assumption. A height the user gives: `--height "Kitchen=9"`.
- The floor perimeter still runs behind base cabinets, the vanity, the tub and the shower. Take those runs off for baseboard.
- **Lines marked "!" under "CHECK THESE SIZES"** are the scanner's own warnings (rooms that overlap, a size it isn't sure
  of). Settle each from the plan or the photos, or ask, before you use that room.
- A big room scanned in parts is already put together, with the overlap counted once. Curved walls are along the curve;
  a sloped or vaulted wall counts its real area.
- "Room notes" are what Hunter typed on the room (damage, materials, what is being replaced). Use them with the walk, and
  ask when they leave something open.
- Stairs and railings are listed as Hunter added them (steps, width, rise; railing LF, balusters, height). Use those
  counts. If stairs or a railing show in the photos or the walk but not in the scan, ask.
- A scan with levels prints each level's rooms under "-- Basement", "-- Main level" and so on. Copy that name exactly into
  `level` / section `area`.
- "closet of <room>" is a closet scanned on its own. Its numbers are not in the room's line: add the two when both are in the scope.
- "cabinets the scanner saw" is a count from the scan's boxes (base, uppers, full-height, countertop SF without the overhang or
  backsplash). Check it against the photos before pricing; the scanner can miss a cabinet or call furniture one.
  "cabinets Hunter typed in the app" are his own numbers: use them over any other source.
- "sizes Hunter put right by hand" are already in the numbers. Use them over any other source.
- The matching `room-scan-....png` is the floor plan: use it in `sketches`. A house on several levels also has one per level
  (`room-scan-...-Main-level.png`): use those, one `sketches` entry each, with `title` equal to the level name.
- Rooms under "-- No level set" have no picture of their own: also use the whole `room-scan-<job>-<date>.png`. Never write "No level
  set" on the estimate. Work the level out from the walk or the photos, or ask.
- Rooms that weren't scanned come from DocuSketch.

## 2. DocuSketch floor plans

The .ESX is encrypted and can't be read: never open it or ask for it. Use `measurements_<floor>.png` (room sizes),
`image_wall_measurements_<floor>.png` (wall lengths) or DocuSketch's PDF.

- Room = length x width. Floor perimeter = 2 x (L + W). Walls = perimeter x height, less doors and windows.
- **DocuSketch draws every room at 8'.** Use real heights when you have them, otherwise carry on at 8' and list it as an
  assumption. Walls change with height, floors don't.
- **Check the plan is this property**: room names and layout must match the photos. A wrong one has come through before.
- Watch for rooms whose rectangles overlap (an L-shaped living/dining) and for a hall that includes the stair opening.
  Don't count the overlap; take the opening out.
- Its labels come from the scan position ("Master Bed #2" may be the bathroom). Rename rooms by what the photos show.

## 3. No plan or scan

Look for Forefront's earlier job at the same unit, then at units in the same complex with the same layout: Homebase,
Drive, CompanyCam and Gmail, by address and complex name. Its estimate, purchase orders and photos also give the finishes
that were installed. Confirm the unit number first. Last, size from photos and say so.

## Before you price

Make a small table: sketch room, photo or 360 name, scan name, source, full area, damaged area. One room can be scanned
twice under two names, and a room's full area isn't the damaged area. Settle duplicates from the photos. List any size
that differs between the scan and the sketch.
