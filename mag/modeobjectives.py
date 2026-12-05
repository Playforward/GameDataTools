#!/usr/bin/env python3
"""Writes a BotBrain sandbox --objectives file for a MAG Acquisition, Domination or Escalation level.

usage: modeobjectives.py <Plugin.MagGameServer Data dir> <level> <out.json>

The mode comes from the level's game type (v212/mag-game-types.json). Every
chain is read from the level's own script calls (mag-level-scripts.json),
resolved by object name to the objective table (mag-objectives.json), so no
order in the table is assumed [data]. Positions go to the brain's space (x,
z on the ground, y up, as BotMath.ToBrain); the reach (2.5 m) is a [guess],
as for Sabotage and Interdiction. Work, hold and undo are the objective's
activate, complete and deactivate times [data].

Domination (GameType256; objective_control/gametype_256_subprimary.lua and
gametype_256_primary.lua) [data]:
- per platoon pair, ObjectiveControl(a1, a2, a3, b1, b2, b3, demo1, demo2):
  the burn-off towers a1 and b1 are open from the start; once the attackers
  hold both, they lock and the cooling towers a2 and b2 open (requires
  [a1, b1], locks_requires); once they hold both of those, they lock and the
  lettered stations a3 and b3 open (requires [a2, b2], locks_requires).
- the defenders lose 8 points every 15 s for each lettered station the
  attackers hold (counts only team 0's holdings); the attackers lose 1 point
  a second (Game_SetScoreBleed(1, 1, 0)), from 1800 against the defenders'
  1000 (the game type's StartingPoints).
- the mortar batteries (SecondaryTactical Mortar) as "structures", as for
  Interdiction (interdictionobjectives.py).

Acquisition (GameType128; gametype_128.lua) [data]:
- ObjectiveControl(1a_spawn, 1a_arrival, 1b_spawn, 1b_arrival, 2a_spawn,
  2a_arrival, 2b_spawn, 2b_arrival, volumes...): each "spawn" is a
  transport's hack (interact, the defenders'); its "arrival" is open once the
  hack has settled for the attackers, and is won by driving the transport
  (the arrival's VehicleSpawnPoint) into its trigger (radius arrivalRadius)
  [the box read as a circle: guess, as the server's]. A route's b transport
  opens once its a has arrived.
- an arrival costs the defenders its score (400 for a, 600 for b); the
  attackers lose 1 point a second from 1200, the defenders start at 1000.
- written as "carry": {"carry_point": spawn point} on the arrival; the
  vehicles file (vehiclesfile.py) shuts the transport until its hack settles.

Escalation (GameType_96_Sabotage, three teams; gametype_96_escalation.lua) [data]:
- ObjectiveControl(a, b, c, d, hold): A, B and C start nobody's (owner 255)
  and anyone takes them; a team holding two locks all three and D opens
  for it ("opens_when_held": 2 of "opens_with" [A, B, C]); another team
  taking D resets A, B and C to nobody's and shuts D, and that team is
  given 30 points off ("reset_points": -30 to the capturer: the script's
  "team that de-secured" [guess: who the server's owner is then]).
- the team's own meter: a team holding exactly one of A, B, C loses 15 of
  its points every 15 s; the team holding D 30 ("bleeds": "self", lowest
  points wins, StartingPoints 800 each, ClockEndGameTime 1200 s).
"""
import json, os, sys

REACH = 2.5  # [guess]
# What a structure is worth to its side (the MAG body's BotObjectives.StructureValue; order the owner's, numbers a guess).
VALUES = {'AntiAircraft': 1.0, 'DefensiveEmplacement': 0.9, 'Mortar': 0.8, 'MotorPool': 0.6, 'Bridge': 0.6, 'Gate': 0.5,
          'SensorNetwork': 0.4, 'Fortification': 0.3}


def brain(o):
    x, up, z = o['position']
    return x, z, up


def interact(o, name, owner, **extra):
    t = o['timings']
    x, y, z = brain(o)
    spec = {'id': o['index'], 'name': name, 'x': x, 'y': y, 'z': z, 'radius': REACH, 'owner': owner, 'requires': [],
            'work': t.get('activate', 3000) / 1000, 'hold': t.get('complete', 20000) / 1000, 'undo': t.get('deactivate', 3000) / 1000,
            'retake': True, 'final': False, 'locks_requires': False}
    spec.update(extra)
    return spec


def calls(scripts, objectives, script, function='ObjectiveControl'):
    by_name = {o['name']: o for o in objectives}
    found = set()
    for obj in scripts.values():
        for c in [obj] + obj.get('entryPoints', []):
            if c.get('script') == 'objective_control/' + script and c.get('function') == function:
                found.add(tuple(by_name[p['object']]['index'] if p['object'] in by_name else None for p in c['params']))
    return sorted(found, key=lambda t: [x if x is not None else -1 for x in t])


def main(argv):
    if len(argv) != 4:
        print(__doc__)
        return 2
    data, level, out = argv[1:4]
    load = lambda name: json.load(open(os.path.join(data, name)))
    objectives = load('mag-objectives.json')[level]
    scripts = load('mag-level-scripts.json')[level]
    by_index = {o['index']: o for o in objectives}
    rules, mode = None, None
    for kind in load('v212/mag-game-types.json')['gameTypes']:
        for entry in kind['levels']:
            if entry['level'] == level:
                rules, mode = entry.get('rules') or entry, kind['name']
    teams = 3 if mode == 'GameType_96_Sabotage' else 2
    doc = {'teams': teams, 'objectives': [], 'structures': []}
    doc['waves'] = {'first': [rules[f'SpawnInitialDelayTeam{t}'] / 1000 for t in range(teams)],
                    'every': [rules[f'SpawnIntervalTeam{t}'] / 1000 for t in range(teams)]}
    start = [rules[f'StartingPointsTeam{t}'] for t in range(teams)]
    clock = rules.get('ClockEndGameTime', 0) / 1000

    if mode == 'GameType256':
        letters = calls(scripts, objectives, 'gametype_256_primary.lua')[0]
        for a1, a2, a3, b1, b2, b3, *_ in calls(scripts, objectives, 'gametype_256_subprimary.lua'):
            for one, two, three, other1, other2 in ((a1, a2, a3, b1, b2), (b1, b2, b3, a1, a2)):
                letter = by_index[three]['displayName'][-1]
                doc['objectives'].append(interact(by_index[one], f'Burnoff_{letter}', 1))
                doc['objectives'].append(interact(by_index[two], f'Cooling_{letter}', 1, requires=[one, other1], locks_requires=True))
                doc['objectives'].append(interact(by_index[three], f'Station_{letter}', 1, requires=[two, other2], locks_requires=True))
        doc['bleed'] = {'posts': list(letters), 'every': 15, 'points': [8 * n for n in range(len(letters) + 1)], 'holders': [0],
                        'flat': [1.0, 0.0], 'start': start, 'clock': clock or start[0]}
    elif mode == 'GameType128':
        chain = calls(scripts, objectives, 'gametype_128.lua')[0]
        for route in (0, 1):
            previous_arrival = None
            for leg in (0, 1):
                hack, arrival = chain[route * 4 + leg * 2], chain[route * 4 + leg * 2 + 1]
                name = f'{route + 1}{"ab"[leg]}'
                doc['objectives'].append(interact(by_index[hack], f'Transport_{name}', 1,
                                                  requires=[previous_arrival] if previous_arrival is not None else []))
                a = by_index[arrival]
                spec = interact(a, f'Arrival_{name}', 1, requires=[hack], retake=False)
                spec['radius'] = a.get('arrivalRadius') or 4.0
                spec['carry'] = {'carry_point': a['vehicleSpawnPoint'], 'score': a['score']['activation']}
                doc['objectives'].append(spec)
                previous_arrival = arrival
        doc['bleed'] = {'posts': [], 'every': 15, 'points': [0], 'flat': [1.0, 0.0], 'start': start, 'clock': clock or start[0]}
    elif mode == 'GameType_96_Sabotage':
        a, b, c, d, _hold = calls(scripts, objectives, 'gametype_96_escalation.lua')[0]
        for idx, letter in ((a, 'A'), (b, 'B'), (c, 'C')):
            doc['objectives'].append(interact(by_index[idx], f'Substation_{letter}', 255))
        doc['objectives'].append(interact(by_index[d], 'Power_Grid_D', 255, opens_with=[a, b, c], opens_when_held=2, reset_points=-30))
        doc['bleed'] = {'posts': [a, b, c], 'every': 15, 'points': [0, 15, 0, 0], 'bleeds': 'self', 'post_points': {str(d): 30},
                        'lowest_wins': True, 'start': start, 'clock': clock or 1200}
    else:
        sys.exit(f'{level}: game type {mode} is not Acquisition, Domination or Escalation')

    # Every structure its side can repair (bunkers, gates, roadblocks, AA, mortars, sensors, motor
    # pools, bridges), with what it is worth (the MAG body's BotObjectives.StructureValue, 2026-12-03).
    # A mortar battery's strikes go off while it is down.
    for o in objectives:
        if o.get('canRepair') and o.get('timings', {}).get('repair') and o.get('position'):
            t = o['timings']
            x, y, z = brain(o)
            kind = o.get('subTypeName') or 'Generic'
            mortar = kind == 'Mortar'
            doc['structures'].append({'id': o['index'], 'name': f"{kind}_{o['ownerTeam']}_{o['index']}", 'x': x, 'y': y, 'z': z, 'radius': REACH,
                                      'team': o['ownerTeam'], 'arm_s': t['activate'] / 1000, 'fuse_s': t['complete'] / 1000,
                                      'defuse_s': t['deactivate'] / 1000, 'repair_s': t['repair'] / 1000, 'min_repair_s': t['minRepair'] / 1000,
                                      'strike_m': 15.0, 'strikes_off_when_down': mortar, 'value': VALUES.get(kind, 0.3)})
    doc['source'] = f'{level} ({mode}): mag-objectives.json, mag-level-scripts.json, v212 mag-game-types.json, by modeobjectives.py'
    json.dump(doc, open(out, 'w'), indent=1)
    print(f'{out}: {mode}, {teams} teams, ' + ', '.join(f"{o['name']}" for o in doc['objectives'])
          + f"; {len(doc['structures'])} structures; waves {doc['waves']}")
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
