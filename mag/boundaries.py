#!/usr/bin/env python3
"""A MAG level's play areas, from its .clv, for BotBrain's map tool (--bounds).

    boundaries.py <level dir> <level-objects.json> <out.json>
    boundaries.py --all <levels dir> <level-objects.json> <mag-boundaries.json>

The second form reads every <levels dir>/<level>/<level>.clv and writes the server's table,
{"source": ..., "levels": {"<level>": {"<team>": [[x, y], ...]}}}.

The level's GameInfo names each side's boundary: AttackerBoundary, DefenderBoundary and,
in Escalation, ThirdTeamBoundary, each a util::Token read from the .clv's GameInfo
(mag-level-objects.json has only the first two). Where the boundary is placed, the name hash is followed by
u32 n, f32 1.0, n f32 knots (0..1), then n points of 8 big-endian words each: X, Y, Z
(MAG axes, Y up), the point's knot, three more floats [guess: the tangent] and the
separator -9999.9 (c61c3f9a) [read 2026-12-05; checked: every spawn point of a side,
drop zones aside, lies inside its own boundary on Subpen, Voz, Canal, Kennicott].
The spline is taken as the polygon through its points [guess: close enough for the
play area]. Written as {"<team>": [[x, y], ...]} in BotBrain's axes (x = MAG X, y = MAG Z).
"""
import json, os, struct, sys

SEP = bytes.fromhex('c61c3f9a')


def spline(clv, name):
    key = bytes.fromhex(name.lstrip('#'))
    found, i = None, clv.find(key)
    while i >= 0:
        n = struct.unpack_from('>I', clv, i + 4)[0]
        if 2 < n < 500:
            off, points = i + 12 + 4 * n, []
            for _ in range(n):
                if clv[off + 28:off + 32] != SEP:
                    points = None
                    break
                x, y, z = struct.unpack_from('>3f', clv, off)
                points.append([round(x, 2), round(z, 2)])
                off += 32
            if points:
                found = points
        i = clv.find(key, i + 1)
    return found


def token(clv, prop):
    """The util::Token value of the GameInfo property <prop>, as '#xxxxxxxx', or None."""
    i = clv.find(bytes([len(prop) + 1]) + prop.encode() + b'\0')
    j = clv.find(b'util::Token', i) if i >= 0 else -1
    if j < 0 or j - i > 64:
        return None
    value = clv[j + 12 + 4:j + 12 + 8]
    return None if value == b'\0\0\0\0' else '#' + value.hex()


def areas_of(level_dir, objects):
    level = os.path.basename(os.path.normpath(level_dir))
    clv = open(os.path.join(level_dir, level + '.clv'), 'rb').read()
    info = objects['levels'].get(level, {}).get('gameInfo', {})
    areas = {}
    for team, prop, key in ((0, 'AttackerBoundary', 'attackerBoundary'), (1, 'DefenderBoundary', 'defenderBoundary'),
                            (2, 'ThirdTeamBoundary', None)):
        name = token(clv, prop) or (info.get(key) if key else None)
        if name and (poly := spline(clv, name)):
            areas[str(team)] = poly
    print(f'{level}: ' + (', '.join(f'team {t} {len(p)} points' for t, p in areas.items()) or 'no boundaries'))
    return level, areas


def main(level_dir, objects, out):
    _, areas = areas_of(level_dir, json.load(open(objects)))
    json.dump(areas, open(out, 'w'))


def main_all(levels_dir, objects, out):
    table = json.load(open(objects))
    levels = {}
    for name in sorted(os.listdir(levels_dir)):
        if os.path.isfile(os.path.join(levels_dir, name, name + '.clv')):
            level, areas = areas_of(os.path.join(levels_dir, name), table)
            levels[level] = areas
    json.dump({'source': "each level's .clv GameInfo boundaries, by boundaries.py (x = MAG X, y = MAG Z; "
                         'the spline as the polygon through its points [guess])', 'levels': levels}, open(out, 'w'))


if __name__ == '__main__':
    if sys.argv[1:2] == ['--all']:
        main_all(*sys.argv[2:5])
    else:
        main(*sys.argv[1:4])
