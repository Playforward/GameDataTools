#!/usr/bin/env python3
"""Extracts the gameplay objects of MAG's levels from their .clv files.

    levelobjects.py <levels dir> <scripts/settings dir> [mage_g.elf] [out.json]

<levels dir> holds <level>/<level>.clv (unpacked from levels/<level>.psarc);
<scripts/settings dir> is run/mag/ps3 from game.psarc.sdat (its strings and
settings/translated_text.csv resolve hashed names). The ELF is optional: its
strings resolve a few more tokens.

Per level: the game info object (game type, boundaries, score events),
platoons with their squads' spawn point lists, every spawn point (including
vehicle, bunker and forward spawns), objectives (DemolitionStructural,
SecureAndHold, Arrival) with their gameplay properties, objective triggers,
squad objective lists, supply points, server script objects and trigger
volumes. Presentation-only properties (models, audio, voice-over, music,
HUD messages, sequences) are left out.

Object names were stripped from the shipped levels, so names and links
between objects (squad spawn lists, ForwardSpawnPoint, script parameters)
are token hashes written "#xxxxxxxx"; they match between objects. Other
tokens and localised name tags are resolved where the string is known.

Enum values are the client's (magenums.py, read from their registration
code). The format is described in clv.py.
"""
import csv, glob, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from clv import Level, Tok, Tokens  # noqa: E402
import magenums as E  # noqa: E402

# Properties a server has no use for (client presentation): models, audio,
# voice-over, music, HUD messages, particle effects. Not Sequences or the
# <State>SequenceIndex numbers: the server replicates which sequence plays
# (ObjectiveFields.Sequence), and that is what blows a structure up.
PRESENTATION = re.compile(r'.*(Model(_\d)?|Audio(_\d)?|VoiceOver(_\w+)?|Music|Message_\w+|Sequence|'
                          r'ParticleEffect|Tooltip|CharacterAnim|Geometry\w*_M|LocatorModel_\w+|'
                          r'LocatorSequence_\w+|AudioSource_PosOffset|SatchelSequence|SatchelModel)$')

# Tokens that name another level object: always kept as hashes so they join.
LINKS = {'Name', 'SpawnPoints', 'ForwardSpawnPoint', 'VehicleSpawnPoint', 'Platoon', 'ObjectiveID',
         'ObjectiveTriggerVolume', 'Objective', 'Object', 'LinkedInteractiveObjects', 'SequenceOwnerObjective',
         'AttackerBoundary', 'DefenderBoundary', 'ObjectiveLinks', 'CommandObjective_Strike',
         'CommandObjective_Surveillance', 'AircraftPath'}

# Objective property classes -> kObjectiveType (by name: <X>Properties is kObjectiveType<X>).
OBJECTIVE_CLASSES = {c: E.OBJECTIVE_TYPE['kObjectiveType' + c[len('Objective'):-len('Properties')]]
                     for c in ('ObjectiveDemolitionStructuralProperties', 'ObjectiveSecureAndHoldProperties',
                               'ObjectiveArrivalProperties', 'ObjectiveActivationProperties',
                               'ObjectiveControlPointProperties', 'ObjectiveCommandControlPointProperties',
                               'ObjectiveDestroyProperties')}

# Which enum each enum-typed property holds (legend in the output's "enums").
ENUM_OF = {
    'SPType': 'SPAWN_POINT_TYPE', 'UserClass': 'SPAWN_POINT_USER_CLASS', 'GameType': 'GAME_TYPE',
    'SubType': 'OBJECTIVE_SUBTYPE', 'FSPType': 'OBJECTIVE_FSP_TYPE', 'InitialActiveState': 'OBJECTIVE_INITIAL_STATE',
    'TriggerType': 'OBJECTIVE_TRIGGER_TYPE', 'Squad': 'SQUAD', 'Order': 'SQUAD_OBJECTIVE_ORDER',
}


def enum_legend():
    out = {}
    for k in sorted(set(ENUM_OF.values()) | {'SPAWN_POINT_CATEGORY', 'OBJECTIVE_CATEGORY', 'OBJECTIVE_TYPE',
                                              'OBJECTIVE_GEAR_ITEM', 'ITEM_SLOT'}):
        out[k] = {str(v): n for n, v in getattr(E, k).items()}
    return out


def tokens(data_dir, elf):
    t = Tokens()
    for f in glob.glob(os.path.join(data_dir, '**', '*'), recursive=True):
        if f.endswith(('.zpr', '.lua')):
            text = open(f, encoding='latin1').read()
            t.add(re.findall(r'"([^"\n]{1,200})"', text))
            t.add(re.findall(r'[A-Za-z_][A-Za-z0-9_]*', text))
            t.add([os.path.relpath(f, data_dir), os.path.basename(f)])
    # A spawn point's VehicleType is "VehicleType_<Type>" or a vehicles.zpr Type ("APC", "Truck", ...);
    # the default is VehicleType_NONE.
    t.add(['VehicleType_NONE'])
    tt = os.path.join(data_dir, 'settings', 'translated_text.csv')
    if os.path.exists(tt):
        t.add(r[0] for r in csv.reader(open(tt, encoding='utf-8-sig')) if r)
    if elf:
        t.add(m.decode('latin1') for m in re.findall(rb'[\x20-\x7e]{3,}', open(elf, 'rb').read()))
    return t


class Writer:
    def __init__(self, toks):
        self.t = toks

    def tok(self, h, link=False):
        if not h:
            return None
        name = None if link else self.t.name(h)
        return name if name is not None else '#%08x' % h

    def props(self, cls, props):
        out = {}
        for k, v in props.items():
            if PRESENTATION.fullmatch(k):
                continue
            out[k] = self.value(k, v)
        return out

    def value(self, k, v):
        if isinstance(v, dict):
            return self.props(None, v)
        if isinstance(v, list):
            return [self.value(k, x) for x in v]
        if isinstance(v, Tok):
            return self.tok(v, link=k in LINKS)
        return v


def base(o, w):
    return {'objectIndex': o.index, 'name': w.tok(o.name, link=True), 'position': o.position,
            'rotation': o.rotation}


def level(path, w):
    lv = Level(open(path, 'rb').read())
    objs = lv.objects()
    out = {'gameInfo': None, 'platoons': [], 'spawnPoints': [], 'objectives': [], 'objectiveTriggers': [],
           'squadObjectiveLists': [], 'supplyPoints': [], 'scriptObjects': [], 'triggerVolumes': []}
    for o in objs:
        c, p = o.cls, o.props
        if c is None:
            continue
        if c == 'GameInfoObjectProperties':
            out['gameInfo'] = dict(base(o, w), gameType=p['GameType'],
                                   attackerBoundary=w.tok(p.get('AttackerBoundary'), True),
                                   defenderBoundary=w.tok(p.get('DefenderBoundary'), True),
                                   onScoreEvents=[[{'score': e['Score'], 'sequence': w.tok(e.get('Sequence')),
                                                    'sequenceBaseObject': w.tok(e.get('Sequence_BaseObject'), True)}
                                                   for e in p.get('OnScoreEvents_Team%d' % t, [])] for t in (0, 1)])
        elif c == 'PlatoonProperties':
            out['platoons'].append(dict(base(o, w), team=p['Team'], id=p['ID'], nameTag=w.tok(p.get('NameTag')),
                                        squads=[[w.tok(s, True) for s in (p.get('SquadProps_' + n) or {}).get(
                                            'SpawnPoints', [])] for n in ('Alpha', 'Bravo', 'Charlie', 'Delta')],
                                        objectiveLinks=[w.tok(x, True) for x in p.get('ObjectiveLinks', [])],
                                        commandObjectiveStrike=w.tok(p.get('CommandObjective_Strike'), True),
                                        commandObjectiveSurveillance=w.tok(p.get('CommandObjective_Surveillance'),
                                                                           True)))
        elif c == 'SpawnPointProperties':
            sp = dict(base(o, w), index=len(out['spawnPoints']))
            sp.update(type=p['SPType'], userClass=p['UserClass'], category=p['Category'],
                      team=p['Team'], active=p['Active'], platoon=w.tok(p.get('Platoon'), True),
                      vehicleType=w.tok(p.get('VehicleType')), vehicleIsMountable=p.get('VehicleIsMountable'),
                      radius=p.get('Radius'), nameTag=w.tok(p.get('NameTag')),
                      supplyHealthRate=p.get('SupplyHealthRate'), supplyTickRate=p.get('SupplyTickRate'),
                      aircraftPath=w.tok(p.get('AircraftPath'), True), dropPointIndex=p.get('DropPointIndex'),
                      inboundFlightTime=p.get('InboundFlightTime'), outboundFlightTime=p.get('OutboundFlightTime'))
            out['spawnPoints'].append(sp)
        elif c in OBJECTIVE_CLASSES:
            ob = dict(base(o, w), objectiveType=OBJECTIVE_CLASSES[c], cls=c)
            ob['properties'] = w.props(c, p)
            out['objectives'].append(ob)
        elif c == 'ObjectiveTriggerProperties':
            out['objectiveTriggers'].append(dict(base(o, w), properties=w.props(c, p)))
        elif c == 'SquadObjectiveListPropTable':
            out['squadObjectiveLists'].append(dict(
                base(o, w), nameTag=w.tok(p.get('NameTag')), platoon=w.tok(p.get('Platoon'), True),
                squad=p['Squad'],
                objectives=[{'objective': w.tok(x['Objective'], True), 'order': x['Order']}
                            for x in p.get('SquadObjectives', [])],
                fragoObjectives=[{'objective': w.tok(x['Objective'], True), 'order': x['Order']}
                                 for x in p.get('SquadObjectivesFRAGO', [])]))
        elif c == 'SupplyPointObjectProperties':
            out['supplyPoints'].append(dict(base(o, w), percentRefreshRate=p.get('PercentRefreshRate'),
                                            tickRate=p.get('TickRate'), scale=scale(o)))
        elif c == 'ScriptObjectProperties':
            out['scriptObjects'].append(dict(
                base(o, w), cancellable=p.get('Cancellable'), script=p.get('ServerScript'),
                function=p.get('ServerFunction'), params=[param(x, w) for x in p.get('ServerParams', [])],
                entryPoints=[{'script': e.get('Script'), 'function': e.get('Function'),
                              'timeDelayMs': e.get('TimeDelay'), 'params': [param(x, w) for x in e.get('Params', [])]}
                             for e in p.get('ServerEntryPoints', [])]))
        elif c == 'TriggerVolumeBoxProperties':
            out['triggerVolumes'].append(dict(base(o, w), scale=scale(o)))
    return out


def scale(o):
    i = o.inst
    return [i.get('ScaleX', 1.0) * i.get('Scale', 1.0), i.get('ScaleY', 1.0) * i.get('Scale', 1.0),
            i.get('ScaleZ', 1.0) * i.get('Scale', 1.0)]


def param(x, w):
    return {'object': w.tok(x.get('Object'), True), 'number': x.get('Number')}


def main():
    levels_dir, data_dir = sys.argv[1], sys.argv[2]
    rest = sys.argv[3:]
    elf = rest.pop(0) if rest and rest[0].endswith('.elf') else None
    w = Writer(tokens(data_dir, elf))
    out = {
        'source': 'levels/<level>.clv (levels/<level>.psarc), names resolved from game.psarc.sdat run/mag/ps3, '
                  'by mag/levelobjects.py',
        'notes': [
            'Object names were stripped from the shipped levels: "#xxxxxxxx" is the token hash '
            '(crc32 of the lowercased name, client 0x23c46c); equal hashes are the same object.',
            'spawnPoints[].index is the client spawn point index (instance order; checked live on '
            'mag_raven_sup_final, see spawnpoints.py). objectIndex is the instance order among all level '
            'objects. How the client numbers objectives in NetObjectGameObjective slots is not confirmed.',
            'position is TranslateX/Y/Z, rotation RotateX/Y/Z in degrees, as placed in the level.',
            'Enum-valued fields hold the client value; "enums" is the legend (magenums.py).',
        ],
        'enums': enum_legend(),
        'levels': {},
    }
    for path in sorted(glob.glob(os.path.join(levels_dir, '*', '*.clv'))):
        out['levels'][os.path.splitext(os.path.basename(path))[0]] = level(path, w)
    text = json.dumps(out, indent=1) + '\n'
    if rest:
        open(rest[0], 'w').write(text)
    else:
        sys.stdout.write(text)


if __name__ == '__main__':
    main()
