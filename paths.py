"""Estimate guest routes in local backup.py exports. No device or network access.

Supply exports from one park in chronological order to compare queue counts.
Add --base with your local 1.13.5 APK to check three common rides. Only
gameplay can confirm boarding.
"""
import argparse
from collections import deque
import io
import json
from pathlib import Path
import re
from zipfile import BadZipFile, ZipFile

import backup


# The road suffix encodes reciprocal links in -Y, +X, +Y, -X order.
STEPS = ((0, -1), (1, 0), (0, 1), (-1, 0))
RIDES = {"ferris_wheel", "roundabout", "octopus_ride"}
BOOTHS = {"booth", "ticket_booth"}
QUEUE = re.compile(r"queue_line_[0-9]+_([0-9]+)")
RIDE_GATE = re.compile(r"(entrance|exit)_booth_[0-9]+")


def pair(x, y):
    if type(x) is not int or type(y) is not int:
        raise ValueError("Invalid grid coordinates")
    return x, y


def read_member(archive, member, limit):
    if archive.getinfo(member).file_size > limit:
        raise ValueError("Oversized geometry entry")
    return archive.read(member)


def read_base(path):
    """Read small metadata entries in memory, without extracting the expansion."""
    gates = {}
    with ZipFile(path) as apk:
        raw = read_member(apk, "assets/Bundle/Tycoon/Temporary_Configs.json", 4 << 20)
        catalog = json.loads(raw)["buildings_list"]
        with apk.open("assets/obb/main.168.obb") as stream, ZipFile(stream) as obb:
            for entry in obb.namelist():
                if not re.fullmatch(r"Textures/buildings/buildings_[01]_v[0-9]+_low\.zip", entry):
                    continue
                with ZipFile(io.BytesIO(read_member(obb, entry, 8 << 20))) as sheet:
                    for name in sheet.namelist():
                        match = re.fullmatch(r"(\w+?)(?:_([01]))?\.json", name.split("/")[-1])
                        if not match or match[1] not in RIDES:
                            continue
                        params = json.loads(read_member(sheet, name, 256 << 10))["params"]
                        entrances = params.get("entrances", [])
                        if len(entrances) == 1:
                            gates[match[1], int(match[2] or 0)] = entrances[0]
    if not gates:
        raise ValueError("No compatible entrances")
    return catalog, gates


def footprint(cell, size):
    x, y = cell
    width, height = pair(*size)
    if not (1 <= width <= 32 and 1 <= height <= 32):
        raise ValueError("Invalid footprint")
    return {(x + i, y + j) for i in range(width) for j in range(height)}


def gate_cell(cell, occupied, entrance):
    """An offset can identify the edge inside the ride or the road cell itself."""
    x, y = cell
    a, b = pair(*entrance["offset"])
    direction = entrance["dir"]
    if direction not in (0, 2, 4, 6):
        return None
    dx, dy = STEPS[direction // 2]
    target = x + a, y + b
    if target in occupied:
        target = target[0] + dx, target[1] + dy
    if target not in occupied and (target[0] - dx, target[1] - dy) in occupied:
        return target
    return None


def neighbors(cell):
    x, y = cell
    for dx, dy in STEPS:
        yield x + dx, y + dy


def flood(graph, starts):
    seen = set(starts)
    todo = list(seen)
    while todo:
        new = graph[todo.pop()] - seen
        seen.update(new)
        todo.extend(new)
    return seen


def components(graph):
    left = set(graph)
    while left:
        group = flood(graph, [next(iter(left))])
        left.difference_update(group)
        yield group


def road_graph(roads):
    graph = {cell: set() for cell in roads}
    mismatches = 0
    for cell, mask in roads.items():
        expected = 0
        for i, other in enumerate(neighbors(cell)):
            if other in roads:
                expected |= 1 << i
                if mask & (1 << i) and roads[other] & (1 << ((i + 2) % 4)):
                    graph[cell].add(other)
        mismatches += expected != mask
    return graph, sum(1 for _ in components(graph)), mismatches


def target_cell(item):
    return pair(item.get("targetBuildingCellX"), item.get("targetBuildingCellY"))


def directed_queues(segments, entries, exits, connected, rides):
    """Follow saved traffic from each roadside banner to exactly one ride entrance."""
    forward, back, banners = {}, {}, set()
    for cell, item in segments.items():
        links = item.get("connections")
        if type(item.get("is_banner")) is not bool or not isinstance(links, list):
            raise ValueError("Incomplete queue")
        if item["is_banner"]:
            banners.add(cell)
        mask = 0
        for link in links:
            if not isinstance(link, dict) or type(link.get("is_traffic")) is not bool:
                raise ValueError("Unknown direction")
            other = pair(link.get("x"), link.get("y"))
            step = other[0] - cell[0], other[1] - cell[1]
            bit = 1 << STEPS.index(step)
            edges = forward if link["is_traffic"] else back
            if cell in edges or mask & bit:
                raise ValueError("Repeated queue link")
            edges[cell] = other
            mask |= bit
        if (cell not in forward or (cell in back) == item["is_banner"]
                or mask != int(QUEUE.fullmatch(item["id"])[1])):
            raise ValueError("Incomplete or inconsistent queue links")

    seen, reached = set(), set()
    for cell in banners:
        if connected.isdisjoint(neighbors(cell)):
            raise ValueError("Detached queue banner")
        while cell in segments:
            if cell in seen:
                raise ValueError("Loop or merged lines")
            seen.add(cell)
            following = forward[cell]
            if following in segments and back.get(following) != cell:
                raise ValueError("Nonreciprocal queue")
            cell = following
        if cell not in entries or cell in reached:
            raise ValueError("Unpaired queue")
        reached.add(cell)
    if not seen or seen != segments.keys() or reached != entries.keys():
        raise ValueError("Unreachable queue")
    targets = {target_cell(gate) for gate in entries.values()}
    if (len(targets) != len(entries) or len(exits) != len(entries)
            or {target_cell(gate) for gate in exits.values()} != targets
            or not targets.issubset(rides)):
        raise ValueError("Mismatched ride gates")
    for cell, gate in {**entries, **exits}.items():
        area = rides[target_cell(gate)]
        if area and (cell in area or area.isdisjoint(neighbors(cell))):
            raise ValueError("Gate detached from ride")
    if any(connected.isdisjoint(neighbors(cell)) for cell in exits):
        raise ValueError("Detached ride exit")
    return targets


def queue_report(records, connected, road_issue, park_closed, rides, overlap):
    """Check recorded traffic when available. Keep mask estimates for older exports."""
    pieces = {}
    segments, entrances, departures = {}, {}, {}
    centers = inactive = 0
    for item, cell in records:
        key = item["id"]
        inactive += item.get("state") != 64
        if key == "queue_line_center":
            centers += 1
        elif match := QUEUE.fullmatch(key):
            pieces[cell] = int(match[1])
            segments[cell] = item
        elif key.startswith("entrance_"):
            entrances[cell] = item
        else:
            departures[cell] = item

    entries, exits = entrances.keys(), departures.keys()
    # Assume queue suffixes use the road bit order. Outside bits can point at
    # the road or a booth. Require reciprocal links between queue cells only.
    graph, _, _ = road_graph(pieces)
    endpoints = entries | connected
    touched = set()
    linked = disconnected = groups = 0
    uncertain = False
    for group in components(graph):
        groups += 1
        road_ends, entry_ends = set(), set()
        for cell in group:
            mask = pieces[cell]
            if mask > 15 or mask.bit_count() > 2:
                uncertain = True
            for i, other in enumerate(neighbors(cell)):
                if mask & (1 << i) and other not in graph[cell] and other not in endpoints:
                    uncertain = True
                if len(graph[cell]) < 2:
                    if other in connected:
                        road_ends.add(cell)
                    if other in entries:
                        entry_ends.add(cell)
                        touched.add(other)
        if road_ends and entry_ends and (len(group) == 1 or len(road_ends | entry_ends) > 1):
            linked += 1
        else:
            disconnected += len(group)
    adjacent = sum(any(n in connected for n in neighbors(cell)) for cell in exits)
    counts = {"queue pieces": len(pieces), "centers": centers, "entrances": len(entries),
              "exits": len(exits), "linked groups": linked, "disconnected pieces": disconnected,
              "roadside exits": adjacent}
    lines = [f"Queue pieces {len(pieces)}, centers {centers}, ride entrances {len(entries)}, "
             f"ride exits {len(exits)}, exits beside reachable roads {adjacent}",
             f"Estimated road-to-entrance groups {linked}/{groups}, disconnected pieces {disconnected}"]
    stops = []
    if park_closed:
        stops.append("park closed")
    if not connected:
        stops.append("no ticket booth route")
    if not pieces:
        stops.append("no queue pieces")
    if not entries:
        stops.append("no ride entrance")
    elif touched != entries:
        stops.append("detached ride entrance")
    if not exits or adjacent < len(exits):
        stops.append("missing or detached ride exit")
    if disconnected:
        stops.append("queue lacks a road or entrance at its ends")
    directed = any("connections" in item or "is_banner" in item for item in segments.values())
    directed |= any("targetBuildingCellX" in item or "targetBuildingCellY" in item
                    for item in (*entrances.values(), *departures.values()))
    targets = set()
    if directed and not overlap:
        try:
            targets = directed_queues(segments, entrances, departures, connected, rides)
        except ValueError:
            stops.append("incomplete or inconsistent traffic links, gate targets or road access")
        if targets:
            lines.append(f"Saved routes from roadside banners to ride entrances {len(targets)}, "
                         f"matching exits beside reachable roads {len(targets)}")
    counts["directed routes"] = len(targets)
    if uncertain or overlap:
        stops.append("ambiguous links or overlapping pieces")
    if inactive:
        stops.append(f"{inactive} inactive or unverified queue objects")
    if road_issue:
        stops.append("road condition unverified")
    if stops:
        lines.append("Queue checks stopped. " + ", ".join(stops).capitalize() + ".")
    elif targets:
        lines.append("Queue geometry candidate only. Saved links cannot confirm guest boarding.")
    else:
        lines.append("Queue geometry candidate only. Verify that both gates serve the same ride.")
    return lines, counts, targets


def interior(data):
    """Stay inside the starter rectangle, on owned blocks, away from its edges."""
    header = data["MapHeader"]
    w, h = pair(header["NumCellsPerBlockWidth"], header["NumCellsPerBlockHeight"])
    nx, ny = pair(header["NumBlocksWidth"], header["NumBlocksHeight"])
    if min(w, h, nx, ny) < 1 or max(w * nx, h * ny) > 256:
        raise ValueError("Unknown map bounds")
    owned = {pair(t["x"], t["y"]) for t in data["MapGrid"] if t["owned"] is True}
    water = {pair(t["x"], t["y"]) for t in data.get("Cells", []) if t["wtr"] is not False}
    return {(x, y) for x in range(1, w * nx - 1) for y in range(1, h * ny - 1)
            if (x // w, y // h) in owned} - water


def additions(connected, roads, allowed, target):
    """Find the fewest new cells. Traversing an existing road costs zero."""
    todo = deque(sorted(connected))
    costs = dict.fromkeys(connected, 0)
    prev = dict.fromkeys(connected)
    while todo:
        cell = todo.popleft()
        if cell == target:
            path = []
            while cell is not None:
                if cell not in roads:
                    path.append(cell)
                cell = prev[cell]
            return path[::-1]
        for other in neighbors(cell):
            if other not in allowed:
                continue
            new = other not in roads
            cost = costs[cell] + new
            if cost < costs.get(other, float("inf")):
                costs[other] = cost
                prev[other] = cell
                if new:
                    todo.append(other)
                else:
                    todo.appendleft(other)
    return None


def inspect_routes(park, geometry=None):
    catalog, gates = geometry or ({}, {})
    items = park["buildings_data"]
    roads, booths, rides, occupied = {}, [], [], set()
    queues, queue_cells, active_rides = [], set(), {}
    overlap = False
    unready = 0
    road_issue = False
    uncertain = bool(park.get("coasters_data") or park.get("crates"))
    for item in items.values() if isinstance(items, dict) else items:
        key, loc = item["id"], item["ownerCell"]
        cell = pair(loc["cellX"], loc["cellY"])
        rotation = item.get("rotation", 0)
        road = re.fullmatch(r"road_[0-9]+_([0-9]+)", key)
        if road:
            if cell in roads or item.get("bridge_part") or item.get("state") != 64:
                road_issue = True
            unready += item.get("state") != 64
            roads[cell] = int(road[1])
            continue
        if key == "queue_line_center" or QUEUE.fullmatch(key) or RIDE_GATE.fullmatch(key):
            queues.append((item, cell))
            # The service building is independent of each ride's one-cell path pieces.
            area = footprint(cell, (3, 3)) if key == "queue_line_center" else {cell}
            overlap |= not queue_cells.isdisjoint(area)
            queue_cells.update(area)
            uncertain |= key != "queue_line_center"
            continue
        if key in BOOTHS:
            # StarterPond.configure corrects the bundled booth to 3x3.
            x, y = cell
            booths.append({(x + 3, y), (x + 3, y + 2)} if rotation == 0
                          and item.get("state") == 64 else set())
            occupied.update(footprint(cell, (3, 3)))
            continue
        metadata = catalog.get(key, {})
        size = metadata.get("size")
        area = footprint(cell, size) if size else set()
        if not area or (rotation and size[0] != size[1]) or occupied & area:
            uncertain = True
        occupied.update(area)
        if key in RIDES or "breakdown_rate" in item or metadata.get("type") == "attraction":
            entry = gates.get((key, rotation))
            gate = gate_cell(cell, area, entry) if entry else None
            active = item.get("state") == 64 and not item.get("forceBreakdown")
            rides.append((key if key in RIDES else "other ride", cell, gate, active))
            if active:
                active_rides[cell] = area

    graph, parts, mismatches = road_graph(roads)
    touching = [ports.intersection(graph) for ports in booths]
    starts = set().union(*touching)
    connected = flood(graph, starts)
    overlap |= bool(queue_cells & occupied or queue_cells.intersection(roads))
    occupied.update(queue_cells)
    road_issue |= bool(mismatches or occupied.intersection(roads))
    lines = [f"Roads {len(graph)}, components {parts}, inconsistent masks {mismatches}",
             f"Booths touching roads {sum(map(bool, touching))}/{len(booths)}, "
             f"entry tiles {sorted(starts)}, reachable roads {len(connected)}"]
    closed = park.get("park_info", {}).get("park_opened") is False
    if unready:
        lines.append(f"Roads without confirmed active state {unready}. Reachability counts include these cells.")
    queue_lines, counts, targets = queue_report(queues, connected, road_issue, closed, active_rides, overlap)
    lines.extend(queue_lines)
    if not geometry:
        lines.append("Add --base to check ride entrances and footprints.")
    allowed = set()
    if geometry and connected and any(cell not in targets for _, cell, _, _ in rides):
        if uncertain or road_issue:
            lines.append("No placement suggestions with uncertain footprints, terrain or road states.")
        else:
            allowed = interior(park["map_data"]) - occupied
    for key, cell, gate, active in rides:
        label = f"{key} at {cell}" + ("" if active else " (check construction or repair)")
        if cell in targets:
            lines.append(f"{label}  Saved entrance and exit target the same ride")
            continue
        if gate is None:
            lines.append(f"{label}  Entrance unknown")
            continue
        label += f"  Estimated road entrance {gate}"
        if gate in connected:
            lines.append(f"{label}  Route candidate, gap 0")
        elif not connected:
            lines.append(f"{label}  No connected booth recorded")
        else:
            gap = min(abs(x - gate[0]) + abs(y - gate[1]) for x, y in connected)
            path = additions(connected, roads, allowed, gate) if allowed else None
            detail = f"Test {len(path)} new road cells {path}" if path else "No placement suggested"
            lines.append(f"{label}  Nearest connected road {gap} grid steps away. {detail}")
    lines.append("Estimates only. Verify placement, queue access and actual boarding in the game.")
    return lines, counts


def report(park, geometry=None):
    return inspect_routes(park, geometry)[0]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path, nargs="+")
    parser.add_argument("--base", type=Path, help="Local game APK with its bundled expansion")
    args = parser.parse_args(argv)
    try:
        geometry = read_base(args.base) if args.base else None
        previous = None
        lines = []
        for index, path in enumerate(args.snapshot, 1):
            with path.open("rb") as stream:
                park = json.loads(backup.validate(stream.read(backup.LIMIT + 1)))["park"]
            current, counts = inspect_routes(park, geometry)
            if len(args.snapshot) > 1:
                lines.append(f"Export {index} (input order)")
            lines.extend(current)
            if previous is not None:
                delta = [f"{key} {value - previous[key]:+d}" for key, value in counts.items()]
                lines.append("Change from previous export  " + ", ".join(delta))
            previous = counts
    except (OSError, ValueError, TypeError, AttributeError, KeyError, BadZipFile, RuntimeError):
        parser.error("Could not inspect this backup or APK. Check the local files and format.")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
