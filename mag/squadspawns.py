#!/usr/bin/env python3
"""Each squad's spawn points, from the extracted level objects.

    squadspawns.py <mag-level-objects.json> <mag-squad-spawns.json>

A level's platoon objects (levelobjects.py "platoons") list, per squad, the
spawn points it deploys from, by object name: its Insertion point, its
Alternate point and, on the attacking side of most levels, a Forward point
(SpawnPointCategory). This resolves the names to the client's spawn point
indexes (the numbering of mag-spawn-points.json):

    { "<level>": [ { "team": t, "platoon": p, "name": "#hash",
                     "squads": [ [ { "index": n, "category": "Insertion",
                                     "active": b }, ... ], ... ],
                     "squadObjectives": [ [ n, ... ], ... ] } ] }

squadObjectives lists, per squad, its objectives by net index, from the
level's SquadObjectiveList objects (levelobjects.py "squadObjectiveLists",
matched on platoon and squad).

The server puts a squad's first point in its MagNetObjectSquad (the u16 the
client reads as the squad's spawn point, 1.00 getter 0x436660), and the
deploy screen offers the squad's points by category (0x4e199c).
"""
import json, sys


def main():
    objects = json.load(open(sys.argv[1]))
    category = {int(k): v.removeprefix('SpawnPointCategory')
                for k, v in objects['enums']['SPAWN_POINT_CATEGORY'].items()}
    out = {}
    for name, level in sorted(objects['levels'].items()):
        points = {p['name']: p for p in level['spawnPoints']}
        numbers = {o['name']: i for i, o in enumerate(level['objectives'])}
        rows = []
        for platoon in level['platoons']:
            squads = []
            for squad in platoon['squads']:
                squads.append([{'index': points[n]['index'],
                                'category': category.get(points[n]['category']),
                                'active': points[n]['active']}
                               for n in squad if n in points])
            objectives = []
            for n in range(len(platoon['squads'])):
                listed = [e['objective'] for l in level.get('squadObjectiveLists', [])
                          if l.get('platoon') == platoon['name'] and l.get('squad') == n
                          for e in l.get('objectives', [])]
                objectives.append(sorted({numbers[o] for o in listed if o in numbers}))
            rows.append({'team': platoon['team'], 'platoon': platoon['id'], 'name': platoon['name'], 'squads': squads,
                         'squadObjectives': objectives})
        out[name] = rows
    with open(sys.argv[2], 'w') as f:
        json.dump(out, f, indent=1)
        f.write('\n')


if __name__ == '__main__':
    main()
