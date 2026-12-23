#!/usr/bin/env python3
"""Builds the maps' online spawn packages (`<map>-multi-pak-ingame10.pak`, lost with Naughty Dog's server) from the disc.

    uc2spawnpak.py <disc .iso or folder> <title naughtydog/ dir> [level ...]

The maps come from <title>/spawns.json (all, or the levels named): for each, the package level, its package name, a
disc pak in that map's coordinates and how to take spawn points from it:
- "OnlineSpawners": the pak's own online spawners (Naughty Dog's, where a disc pak still has them): position, rotation,
  team and start flag copied;
- "Spawners": the positions of the pak's spawners of "ProcessType" (e.g. WeaponPickup: they sit on the floor);
- "CoverCorners": floor points beside the cover corners of the pak's FEATURE_DB_2 (bottom of the corner moved "Offset"
  metres along its faces' outward bisector; on The Fort every Naughty Dog spawner has one within 1-5 m at the same height
  to 0.05 m). Only corners of cover height ("MinHeight".."MaxHeight", default 0.6-1.4 m: low walls placed for play; taller
  ones reach rooftops, on The Fort up to y 32.9 where Naughty Dog's spawners stop at 21.6), with at least "Neighbours"
  others within "Radius", inside the "Trim".."1 - Trim" quantiles of x and z; "Count" of them spread by farthest-point
  sampling.
Generated points are split into two teams at the median of the horizontal axis they spread most on and face the other
team's centre; the "StartShare" of each side farthest from the split are start spawners.

Each package is the template (default: the disc's only surviving one, stage-multi-pak-ingame10.pak) with its online
spawners moved to the points (a template spawner of the point's team, start ones for start points), the spawner group's
array reordered so they come first and its count cut to them. The template's other spawners stay in the file unused;
nothing moves, so its pointer fix-ups stay valid. Spawner choice the package has to satisfy: spawns.json. Writes <ContentDir>/<level pak dir>/<package><suffix>.pak (suffix rule and directory from title.json's
level pak list, the one with a Supply) and "<level> <package>" lines in that list's Supply manifest.
"""
import json, math, os, re, struct, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, '../mag')]    # ../mag has psarc.py
from ndpak import Pak, cover_corners, sid, spawners
from uc2data import pull, title_json

PAK22 = 'PS3_GAME/USRDIR/build/main/pak22.psarc'
NAMES = {sid(n): n for n in ('online-spawner', 'start-spawner', 'team')}


def yaw(frm, to):
    """Rotation quaternion (x, y, z, w) turning a spawner's forward (+z) from frm toward to, about +y."""
    a = math.atan2(to[0] - frm[0], to[2] - frm[2])
    return (0.0, math.sin(a / 2), 0.0, math.cos(a / 2))


def online_points(pak):
    return [{'team': s['props'].get('team'), 'pos': s['pos'], 'rot': s['rot'], 'start': s['props'].get('start-spawner', 0) == 1}
            for s in spawners(pak, NAMES) if s['props'].get('online-spawner') == 1]


def spawner_positions(pak, process_type, min_gap):
    wanted = f'{sid(process_type):#010x}'
    points = []
    for s in spawners(pak, {}):
        if s['type'] == wanted and all(math.dist(s['pos'], p) >= min_gap for p in points):
            points.append(s['pos'])
    return points


def corner_positions(pak, m):
    points = []
    for bottom, top, n1, n2 in cover_corners(pak):
        if not m.get('MinHeight', 0.6) <= top[1] - bottom[1] <= m.get('MaxHeight', 1.4):
            continue
        dx, dz = n1[0] + n2[0], n1[2] + n2[2]
        length = math.hypot(dx, dz)
        if length < 0.1:
            continue
        off = m.get('Offset', 0.8)
        points.append((bottom[0] + dx / length * off, bottom[1], bottom[2] + dz / length * off))
    radius, neighbours = m.get('Radius', 8.0), m.get('Neighbours', 3)
    points = [p for p in points if sum(math.dist(p, q) < radius for q in points) > neighbours]
    trim = m.get('Trim', 0.05)
    for axis in (0, 2):
        v = sorted(p[axis] for p in points)
        lo, hi = v[int(len(v) * trim)], v[min(len(v) - 1, int(len(v) * (1 - trim)))]
        points = [p for p in points if lo <= p[axis] <= hi]
    return points


def spread(points, count, first):
    """count points by farthest-point sampling, starting from first."""
    chosen = [first]
    while len(chosen) < min(count, len(points)):
        chosen.append(max(points, key=lambda p: min(math.dist(p, c) for c in chosen)))
    return chosen


def split(points, per_side, start_share, min_gap):
    """Two teams of up to per_side points each: halves at the median of the widest horizontal axis."""
    def width(a):
        v = sorted(p[a] for p in points)
        return v[int(len(v) * 0.9)] - v[int(len(v) * 0.1)]
    axis = max((0, 2), key=width)
    middle = sorted(p[axis] for p in points)[len(points) // 2]
    sides = [[p for p in points if p[axis] < middle], [p for p in points if p[axis] >= middle]]
    out = []
    for team, side in enumerate(sides):
        if not side:
            continue
        base = max(side, key=lambda p: abs(p[axis] - middle))
        picked = spread(side, per_side, base)
        picked = [p for i, p in enumerate(picked) if all(math.dist(p, q) >= min_gap for q in picked[:i])]
        other = sides[1 - team] or side
        centre = tuple(sum(p[k] for p in other) / len(other) for k in range(3))
        by_depth = sorted(picked, key=lambda p: -abs(p[axis] - middle))
        starts = set(by_depth[:max(1, round(len(picked) * start_share))])
        out += [{'team': team, 'pos': p, 'rot': yaw(p, centre), 'start': p in starts} for p in picked]
    return out, 'xyz'[axis], middle


def place(template, points):
    """The template with its online spawners moved onto points (see the module docstring)."""
    pak = Pak(template)
    data = bytearray(template)
    group = next(item for _, item, _, kind in pak.items() if kind == 'SPAWNER_GROUP') + 0x20
    array, count = pak.p(group + 4), pak.u32(group + 8)
    free = [s for s in spawners(pak, NAMES) if s['props'].get('online-spawner') == 1]
    chosen = []
    for p in sorted(points, key=lambda p: not p['start']):
        same = [s for s in free if s['props'].get('team') == p['team']]
        if not same:
            sys.exit(f"the template has no more team {p['team']} online spawners ({len(points)} points asked)")
        s = next((s for s in same if (s['props'].get('start-spawner', 0) == 1) == p['start']), same[0])
        free.remove(s)
        struct.pack_into('>3f', data, s['at'], *p['pos'])
        struct.pack_into('>4f', data, s['at'] + 0x10, *p['rot'])
        chosen.append((s, p))
    page = next(off for off, size, _ in pak.pages if off <= array < off + size)
    ats = [s['at'] for s, _ in chosen]
    order = ats + [pak.p(array + 4 * i) for i in range(count) if pak.p(array + 4 * i) not in ats]
    for i, at in enumerate(order):
        struct.pack_into('>I', data, array + 4 * i, at - page)
    struct.pack_into('>I', data, group + 8, len(chosen))

    check = spawners(Pak(bytes(data)), NAMES)    # read back: the group lists exactly the moved spawners
    assert [s['at'] for s in check] == ats
    for s, (_, p) in zip(check, chosen):
        assert s['pos'] == tuple(round(v, 3) for v in p['pos']) and s['props'].get('team') == p['team']
    return bytes(data), check


def load(path):
    return json.loads(re.sub(r'^\s*//.*$', '', open(path).read(), flags=re.M))


def main():
    disc, out, only = sys.argv[1], sys.argv[2], set(sys.argv[3:])
    spec = load(os.path.join(out, 'spawns.json'))
    template_name = spec.get('Template', 'stage-multi-pak-ingame10.pak')
    maps = [m for m in spec['Maps'] if not only or m['Level'] in only]
    got, _ = pull(disc, PAK22, lambda names, sizes: sorted({template_name} | {m['Source'] for m in maps}))

    patch = title_json(out)['NetPatch']
    lst = next(l for l in patch['Downloads'] if l.get('Supply'))
    suffix = lst.get('NameSuffix') or {}
    content = os.path.join(out, title_json(out).get('ContentDir', 'content'))
    manifest = os.path.join(content, lst['Supply']['Manifest'])
    lines = open(manifest).read().splitlines() if os.path.exists(manifest) else []

    for m in maps:
        pak = Pak(got[m['Source']])
        how = m['Points']
        if how == 'OnlineSpawners':
            points, note = online_points(pak), 'their own online spawners'
        else:
            raw = spawner_positions(pak, m['ProcessType'], m.get('MinGap', 1.0)) if how == 'Spawners' else corner_positions(pak, m)
            points, axis, middle = split(raw, m.get('Count', 24) // 2, m.get('StartShare', 0.5), m.get('MinGap', 1.0))
            note = f'{len(raw)} {how} points, teams split at {axis} = {middle:.1f}'
        data, placed = place(got[template_name], points)
        name = m['Package'] + (suffix['Append'] if suffix.get('Contains', '\0') in m['Package'] else '') + lst.get('Extension', '')
        path = os.path.join(content, lst['Directory'], name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        open(path, 'wb').write(data)
        lines = [l for l in lines if l.split()[:1] != [m['Level']]] + [f"{m['Level']} {m['Package']}"]
        teams = {t: sum(1 for s in placed if s['props'].get('team') == t) for t in (0, 1)}
        starts = sum(s['props'].get('start-spawner', 0) for s in placed)
        print(f"{m['Level']:22} {name:34} {len(placed)} spawners (team 0: {teams[0]}, team 1: {teams[1]}, {starts} start) "
              f"from {m['Source']}: {note}")
    open(manifest, 'w').write('\n'.join(lines) + '\n')
    print(f'{manifest}: {len(lines)} packages')


if __name__ == '__main__':
    main()
