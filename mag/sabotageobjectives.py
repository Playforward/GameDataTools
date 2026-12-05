#!/usr/bin/env python3
"""Writes a BotBrain sandbox --objectives file for a MAG Sabotage level.

usage: sabotageobjectives.py <mag-objectives.json> <level> <out.json> [<mag-game-types.json>]

From the server's objective table (Plugin.MagGameServer Data/mag-objectives.json):
the uplinks (category PrimarySub) and the data center (Primary, which needs
both). Positions go to the brain's space (x, z on the ground, y up, as
BotMath.ToBrain). Times are the level's: activate = work, complete = hold,
deactivate = undo. The reach (radius 2.5 m) is a [guess]: the client decides
it and the server does not check it. With the game type table, the
level's spawn waves too (SpawnInitialDelayTeam{n}, SpawnIntervalTeam{n}, in
seconds): in Sabotage the defenders' first wave comes at 20 s, the
attackers' at 35 s, then every 20 s.

Forward spawns (added 2026-11-22, WO-v2-sim S2): when mag-level-scripts.json
and mag-spawn-points.json sit beside the objective table, the attackers'
drop zones too. The level's ObjectiveControl script object
(objective_control/gametype_64.lua) names, in order, objective A, B, C, then
four spawn objectives; once A and B are both held it completes those four,
and each one's forwardSpawnPoint (a LALO drop zone, closed at the start)
opens. That is the moment C opens, so each point "opens_with" C. Positions
as the objectives', the height being the drop zone's own (in the air).
"""
import json, os, sys

table, level, out = sys.argv[1:4]
types = sys.argv[4] if len(sys.argv) > 4 else None
objectives = json.load(open(table))[level]
subs = [o for o in objectives if o.get('categoryName') == 'PrimarySub']
finals = [o for o in objectives if o.get('categoryName') == 'Primary' and o.get('displayName')]
result = []
for o in subs + finals:
    t = o['timings']
    final = o in finals
    x, up, z = o['position']
    result.append({
        'id': o['index'],
        'name': (o.get('displayName') or str(o['index'])).replace('OBJ_PRI_', ''),
        'x': x, 'y': z, 'z': up,
        'radius': 2.5,
        'owner': o['ownerTeam'],
        'requires': [s['index'] for s in subs] if final else [],
        'work': t['activate'] / 1000, 'hold': t['complete'] / 1000, 'undo': t['deactivate'] / 1000,
        'retake': not final,
        'final': final,
        'locks_requires': final,
    })
document = {'objectives': result}
here = os.path.dirname(os.path.abspath(table))
scripts_file, spawns_file = os.path.join(here, 'mag-level-scripts.json'), os.path.join(here, 'mag-spawn-points.json')
if os.path.exists(scripts_file) and os.path.exists(spawns_file):
    by_name = {o['name']: o for o in objectives}
    points = json.load(open(spawns_file))[level]
    control = [v for v in json.load(open(scripts_file)).get(level, {}).values() if v.get('function') == 'ObjectiveControl']
    forward = []
    if control:
        names = [q['object'] for q in control[0]['params']]
        final = by_name[names[2]]['index']
        for name in names[3:7]:
            point = by_name[name].get('forwardSpawnPoint')
            if point is None:
                continue
            sp = points[str(point)]
            x, up, z = sp['position']
            forward.append({'point': point, 'team': sp['team'], 'x': x, 'y': z, 'z': up, 'opens_with': final})
    if forward:
        document['forward_spawns'] = forward
if types:
    for kind in json.load(open(types))['gameTypes']:
        for entry in kind['levels']:
            if entry['level'] == level and kind['name'] == 'GameType64':
                rules = entry.get('rules') or entry
                document['waves'] = {
                    'first': [rules[f'SpawnInitialDelayTeam{t}'] / 1000 for t in (0, 1)],
                    'every': [rules[f'SpawnIntervalTeam{t}'] / 1000 for t in (0, 1)],
                }
json.dump(document, open(out, 'w'), indent=1)
print(f"{out}: " + ", ".join(f"{r['name']} ({r['x']:.0f}, {r['y']:.0f})" for r in result) + (f"; waves {document['waves']}" if 'waves' in document else '')
      + (f"; forward spawns {[f['point'] for f in document['forward_spawns']]}" if 'forward_spawns' in document else ''))
