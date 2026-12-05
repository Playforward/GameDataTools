#!/usr/bin/env python3
"""Writes a BotBrain sandbox --objectives file for a MAG Interdiction level.

usage: interdictionobjectives.py <mag-objectives.json> <level> <out.json> [<mag-game-types.json>]

From the server's objective table (Plugin.MagGameServer Data/mag-objectives.json):
- The three command posts (category Primary, ObjectiveSecureAndHold, initial
  state Neutral) [data]. Either team takes one: activate = work (3 s), then
  complete = hold (20 s) while the other side can undo it (deactivate, 3 s).
  The owner is 255 at the start (nobody's), as the brain's protocol says.
  objective_control/gametype_128_int.lua: Completed counts as team 0's,
  Deactivated as team 1's, and each team's held posts bleed the other's points
  every 15 s: 14, 19 or 24 for one, two or three posts [data].
- The two mortar batteries (SecondaryTactical, ObjectiveDemolitionStructural,
  one per team) [data], since 2026-12-01 as "structures" (the sandbox's
  SandboxDemolition): the other side sets a charge (activate 3.5 s, the
  fuse 20 s), the owners pull it (deactivate 2.5 s) or repair it once
  destroyed (60 s alone, 10 s at the fastest). Destroying one switches its
  team's strikes off (tactical_asset_control_128_int.lua) [data]. A leader's
  strike within 15 m of one destroys it [guess: a commentator says a strike
  can; the 15 m is the battery's own blast radius]. The brain sees them as
  tool "repair" structures, so they do not draw players as a post does.
Positions go to the brain's space (x, z on the ground, y up, as BotMath.ToBrain).
The reach (radius 2.5 m) is a [guess], as for Sabotage.

With the game type table: the level's spawn waves (SpawnInitialDelayTeam{n},
SpawnIntervalTeam{n}), its starting points and clock (StartingPointsTeam{n},
ClockEndGameTime), written as "bleed" for the sandbox's score.
"""
import json, sys

table, level, out = sys.argv[1:4]
types = sys.argv[4] if len(sys.argv) > 4 else None
objectives = json.load(open(table))[level]
posts = [o for o in objectives if o.get('categoryName') == 'Primary' and o.get('class') == 'ObjectiveSecureAndHold']
if len(posts) != 3:
    sys.exit(f'{level}: expected 3 command posts, found {len(posts)}')
result = []
names = iter('ABC')
for o in posts:
    t = o['timings']
    x, up, z = o['position']
    result.append({
        'id': o['index'],
        'name': f'Post_{next(names)}',
        'x': x, 'y': z, 'z': up,
        'radius': 2.5,
        'owner': 255,
        'requires': [],
        'work': t['activate'] / 1000, 'hold': t['complete'] / 1000, 'undo': t['deactivate'] / 1000,
        'retake': True,
        'final': False,
        'locks_requires': False,
    })
batteries = [o for o in objectives if o.get('categoryName') == 'SecondaryTactical' and o.get('subTypeName') == 'Mortar']
structures = []
for o in batteries:
    t = o['timings']
    x, up, z = o['position']
    structures.append({
        'id': o['index'], 'name': f"Mortar_{o['ownerTeam']}", 'x': x, 'y': z, 'z': up, 'radius': 2.5, 'team': o['ownerTeam'],
        'arm_s': t['activate'] / 1000, 'fuse_s': t['complete'] / 1000, 'defuse_s': t['deactivate'] / 1000,
        'repair_s': t['repair'] / 1000, 'min_repair_s': t['minRepair'] / 1000,
        'strike_m': 15.0, 'strikes_off_when_down': True, 'value': 0.8,
    })
document = {'objectives': result, 'structures': structures}
if types:
    for kind in json.load(open(types))['gameTypes']:
        for entry in kind['levels']:
            if entry['level'] == level and kind['name'] == 'GameTypeInterdiction':
                rules = entry.get('rules') or entry
                document['waves'] = {
                    'first': [rules[f'SpawnInitialDelayTeam{t}'] / 1000 for t in (0, 1)],
                    'every': [rules[f'SpawnIntervalTeam{t}'] / 1000 for t in (0, 1)],
                }
                document['bleed'] = {
                    'posts': [o['index'] for o in posts],
                    'every': 15,
                    'points': [0, 14, 19, 24],
                    'start': [rules[f'StartingPointsTeam{t}'] for t in (0, 1)],
                    'clock': rules.get('ClockEndGameTime', 1200000) / 1000,
                }
json.dump(document, open(out, 'w'), indent=1)
print(f"{out}: " + ", ".join(f"{r['name']} ({r['x']:.0f}, {r['y']:.0f}, owner {r['owner']})" for r in result + [dict(q, owner=q['team']) for q in structures])
      + (f"; waves {document['waves']}" if 'waves' in document else '') + (f"; bleed {document['bleed']}" if 'bleed' in document else ''))
