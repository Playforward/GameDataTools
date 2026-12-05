#!/usr/bin/env python3
"""The game server's objective table, from the extracted level objects.

    objectivetable.py <mag-level-objects.json> <mag-objectives.json>

levelobjects.py writes every objective of every level (from the disc's .clv
files) with its properties block. This keeps what the server needs to run
them, per level, in level instance order:

    { "<level>": [ { "index": n, "name": "#hash", "type": t, "class": "...",
                     "position": [x, y, z], "ownerTeam": t, "active": b,
                     "initialState": "Deactivated", "canDeactivate": b,
                     "category": c, "subType": s, "displayName": "...",
                     "displayId": n, "timings": { "activate": ms, ... },
                     "scripts": { "Completed": "#scriptobject", ... },
                     "score": { "activation": n, "deactivation": n },
                     "forwardSpawnPoint": n } ] }

index is the objective's net object index: the client looks its
NetObjectGameObjective up by the objective's object id, whose low bits are
the objective's index among the level's objectives (ClientObjective::
Initialize, 1.00 0x59c5c0: type = id >> 24, index = id & 0xffff, then
0xe53370(type, index)) [C; that the index is the instance order is a guess
until seen live].

timings names each class's own timers by the step they time, so the server
runs every class the same way:
    activate    ObjectiveSecureAndHold TimeToActivateMs, DemolitionStructural TimeToArmMs
    complete    TimeToCompleteMs, TimeToDetonateMs
    deactivate  TimeToDeactivateMs, TimeToDefuseMs
    repair      TimeToRepairMs (DemolitionStructural): one repairer's time
    minRepair   MinTimeToRepairMs: the shortest a repair may take, however many repair
Classes without timers (Arrival) have none. canRepair is CanRepair (whether
the owners may repair it once destroyed).

scripts names, per kObjectiveState, the level script object the objective
runs when it enters that state (its <State>Script property, e.g.
CompletedScript; levelscripts.py lists the script objects). The server runs
them as the game's server did (Sabotage's chaining, forward spawns, clock).

score is what the objective is worth to its owners: SimObjective::HandleScoring
(1.00 0x8100b0) deducts ActivationScoreValue from the owning team when a
player completes it ("so we are deducting %d points from team %d", reason
kScoreChangePrimaryObjective, 0x8106d0) and gives DeactivationScoreValue
back when it's repaired ("replacing %d points"). Sabotage's dummy C (600)
and C (400) take the defenders' 1000 to 0, which ends the game.

forwardSpawnPoint is the client spawn index of the spawn point its
ForwardSpawnPoint property names (the spawn point object's name hash, looked
up in the level's spawn points), or null. SimObjective::ActivateForwardSpawnPoint
(1.00) "objective %d now activating FSP %d" makes that point usable; on
Kennicott the attackers' four LALO drop zones are such points, inactive
until Sabotage's script completes their objectives.

initialState is the level's InitialActiveState as the kObjectiveState it
names (OBJECTIVE_INITIAL_STATE: ObjectiveInitialActiveStateDeactivated is
Deactivated, ...), for the server to look up in the build's state table.
"""
import json, sys

TIMINGS = {
    'activate': ('TimeToActivateMs', 'TimeToArmMs'),
    'complete': ('TimeToCompleteMs', 'TimeToDetonateMs'),
    'deactivate': ('TimeToDeactivateMs', 'TimeToDefuseMs'),
    'repair': ('TimeToRepairMs',),
    'minRepair': ('MinTimeToRepairMs',),
}


def timings(props):
    out = {}
    for step, keys in TIMINGS.items():
        for k in keys:
            if isinstance(props.get(k), (int, float)):
                out[step] = int(props[k])
                break
    return out


def scripts(props):
    return {k.removesuffix('Script'): v for k, v in props.items()
            if k.endswith('Script') and isinstance(v, str) and v}


def score(props):
    return {step: int(props[key]) for step, key in (('activation', 'ActivationScoreValue'), ('deactivation', 'DeactivationScoreValue'))
            if isinstance(props.get(key), (int, float))}


def sequences(props):
    """Each state's <State>SequenceIndex: the sequence entering it plays, -2 for none."""
    return {k.removesuffix('SequenceIndex'): int(v) for k, v in props.items()
            if k.endswith('SequenceIndex') and isinstance(v, (int, float))}


def blast(props):
    """The explosion of a demolition target, if it has one."""
    if not props.get('DamageValue'):
        return None
    return {'damage': props['DamageValue'], 'fullRadius': props.get('FullDamageRadius', 0),
            'halfRadius': props.get('HalfDamageRadius', 0)}


def arrival_radius(level, objective):
    """How far from its centre an Arrival's trigger volume reaches on the ground: half
    the longer side of the volume its ObjectiveTrigger names, or None if it isn't an Arrival."""
    if objective['cls'] != 'ObjectiveArrivalProperties':
        return None
    volumes = {v['name']: v for v in level.get('triggerVolumes', [])}
    for trigger in level.get('objectiveTriggers', []):
        p = trigger['properties']
        if p.get('ObjectiveID') == objective['name'] and p.get('ObjectiveTriggerVolume') in volumes:
            scale = volumes[p['ObjectiveTriggerVolume']]['scale']
            return round(max(scale[0], scale[2]) / 2, 2)
    return None


def main():
    objects = json.load(open(sys.argv[1]))
    levels = objects['levels']
    initial = {int(k): v.removeprefix('ObjectiveInitialActiveState')
               for k, v in objects['enums']['OBJECTIVE_INITIAL_STATE'].items()}
    categories = {int(k): v.removeprefix('Objective') for k, v in objects['enums']['OBJECTIVE_CATEGORY'].items()}
    subtypes = {int(k): v.removeprefix('kObjectiveSubType') for k, v in objects['enums']['OBJECTIVE_SUBTYPE'].items()}
    out = {}
    for name, level in sorted(levels.items()):
        rows = []
        spawns = {sp['name']: sp['index'] for sp in level.get('spawnPoints', []) if sp.get('name') and sp.get('index') is not None}
        for i, o in enumerate(level['objectives']):
            p = o['properties']
            rows.append({
                'index': i,
                'name': o['name'],
                'type': o['objectiveType'],
                'class': o['cls'].removesuffix('Properties'),
                'position': [round(v, 2) for v in o['position']],
                'ownerTeam': p.get('OwnerTeam'),
                'ownOnActivation': p.get('OwnOnActivation'),
                'vehicleSpawnPoint': spawns.get(p.get('VehicleSpawnPoint')),
                'vehicleInertMs': p.get('VehicleInertTimeMs'),
                'arrivalRadius': arrival_radius(level, o),
                'active': p.get('Active'),
                'initialState': initial.get(p.get('InitialActiveState')),
                'canDeactivate': p.get('CanDeactivate'),
                'canRepair': p.get('CanRepair'),
                'category': p.get('Category'),
                'categoryName': categories.get(p.get('Category')),
                'subType': p.get('SubType'),
                'subTypeName': subtypes.get(p.get('SubType')),
                'displayName': p.get('DisplayName'),
                'displayId': p.get('DisplayID'),
                'timings': timings(p),
                'sequences': sequences(p),
                'blast': blast(p),
                'scripts': scripts(p),
                'score': score(p),
                'forwardSpawnPoint': spawns.get(p.get('ForwardSpawnPoint')),
            })
        out[name] = rows
    with open(sys.argv[2], 'w') as f:
        json.dump(out, f, indent=1)
        f.write('\n')


if __name__ == '__main__':
    main()
