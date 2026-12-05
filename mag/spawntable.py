#!/usr/bin/env python3
"""The game server's spawn point table, from the extracted level objects.

    spawntable.py <mag-level-objects.json> <mag-spawn-points.json>

levelobjects.py writes every spawn point of every level (from the disc's
.clv files) with its client index, position, rotation, team, active flag,
type, category and platoon; this keeps what the server needs to place a
player and to check a pick, per level and client spawn index:

    { "<level>": { "<index>": { "position": [x, y, z], "yaw": deg, "rotation": [x, y, z],
                                "team": t, "active": b, "type": n, "typeName": "SpawnPointBasic",
                                "category": n, "vehicleType": "LALO" } } }

The indexes and positions are the same as spawnpoints.py's (all 671 points
of the 15 levels compared). team is the team that owns the point (0 attacks,
1 defends); type 0 is an infantry point (5 is LALO and the like); inactive
points (the vehicle drops) aren't offered at the start. vehicleType is the
point's VehicleType token where it has one: "LALO" marks a parachute drop
zone with an aircraft. typeName is the type's SpawnPointType name
(magenums.py, from the client's registration): SpawnPointLALODropZone points
are parachute drops, with or without an aircraft.
"""
import json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import magenums as E  # noqa: E402

TYPE_NAMES = {v: k for k, v in E.SPAWN_POINT_TYPE.items()}


def main():
    levels = json.load(open(sys.argv[1]))['levels']
    out = {}
    for name, level in sorted(levels.items()):
        out[name] = {
            str(p['index']): {
                'position': [round(v, 2) for v in p['position']],
                'yaw': round(p['rotation'][1], 2),
                'rotation': [round(v, 2) for v in p['rotation']],
                'team': p['team'],
                'active': p['active'],
                'type': p['type'],
                'typeName': TYPE_NAMES.get(p['type']),
                'category': p['category'],
                **({'vehicleType': p['vehicleType']} if p.get('vehicleType') else {}),
            }
            for p in level['spawnPoints']
        }
    with open(sys.argv[2], 'w') as f:
        json.dump(out, f, indent=1)
        f.write('\n')


if __name__ == '__main__':
    main()
