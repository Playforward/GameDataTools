#!/usr/bin/env python3
"""Extracts MAG's game creation table (game types, their rules and levels).

    gameproperties.py <gameproperties.zpr> [out.json [archive name for "source"]]

The file is run/mag/ps3/settings/gameproperties.zpr inside the disc's
game.psarc.sdat (decrypt with sdat.py, unpack with psarc.py; see README).
It is the server's GameCreationPropertiesTable: for each game type its
player limits, its rules (spawn interval, initial spawn delay, scores...)
and its levels with the PMC that owns each one, plus the staging delay
and the lobby's queue switches.

Two layouts are read:
- 1.00 (game.psarc.sdat): rules per game type (m_gameRules), no map
  selection; written to every level here, with mapSelection "Owner" (in
  1.00 a map's owner defended it).
- 2.12 (the patch's tpps.psarc, a plain PSARC): rules per level, plus
  m_numFactions, m_minLevel, m_directiveBonus and m_mapSelectionType
  (MapSelectionTypeOwner / Random / RoundRobin).

Game types are written by name (m_gameType, e.g. GameType64): their
numbers differ between client versions (zGame's GameType registration),
so the server maps them per client. FactionTypeGreen/Black/Red = 0/1/2
(FactionType to-string, 0x17dbe0 in 1.00).
"""
import json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from zpr import parse, number  # noqa: E402

FACTIONS = {'FactionTypeGreen': 0, 'FactionTypeBlack': 1, 'FactionTypeRed': 2}

def extract(path):
    root = parse(open(path, encoding='latin1').read())['GameCreationPropertiesTable']
    types = []
    for key in sorted(root['m_gameCreationTypes'], key=lambda k: int(re.sub(r'\D', '', k))):
        t = root['m_gameCreationTypes'][key]['GameCreationType']
        type_rules = t.get('m_gameRules')
        levels = []
        for lkey in sorted(t['m_gameLevels'], key=lambda k: int(re.sub(r'\D', '', k))):
            level = t['m_gameLevels'][lkey]['GameLevelData']
            rules = level.get('m_gameRules', type_rules)
            levels.append({
                'level': level['m_levelName'],
                'displayName': level['m_displayName'],
                'owningFaction': FACTIONS[level['m_owningFaction']],
                'rules': {k: number(v) for k, v in rules.items()},
            })
        types.append({
            'name': t['m_gameType'],
            'displayName': t['m_displayName'],
            'maxPlayers': number(t['m_maxPlayers']),
            'minPlayers': number(t['m_minPlayers']),
            'numFactions': number(t.get('m_numFactions', '2')),
            'minLevel': number(t['m_minLevel']) if 'm_minLevel' in t else None,
            'directiveBonus': number(t.get('m_directiveBonus', '0')),
            'mapSelection': t.get('m_mapSelectionType', 'MapSelectionTypeOwner').removeprefix('MapSelectionType'),
            'levels': levels,
        })
    queue = root.get('m_queueControls', {})
    return {
        'source': f'run/mag/ps3/settings/gameproperties.zpr ({os.path.basename(sys.argv[3]) if len(sys.argv) > 3 else "game.psarc.sdat"}), by mag/gameproperties.py',
        'stagingDelayMs': number(root['m_stagingDelay']),
        'gameTypes': types,
        'queueControls': [queue[k]['bool'] == 'true'
                          for k in sorted(queue, key=lambda k: int(re.sub(r'\D', '', k)))],
    }


def main():
    data = extract(sys.argv[1])
    text = json.dumps(data, indent=2) + '\n'
    if len(sys.argv) > 2:
        open(sys.argv[2], 'w').write(text)
    else:
        sys.stdout.write(text)


if __name__ == '__main__':
    main()
