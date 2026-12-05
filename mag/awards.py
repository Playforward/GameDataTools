#!/usr/bin/env python3
"""Extracts MAG's character stats, medals, ribbons, trophies and Shadow War contract bonuses.

    awards.py <scripts dir> [out.json] [archive label, default 'game.psarc.sdat']

<scripts dir> is run/mag/ps3/scripts from game.psarc.sdat. Reads
character_stats.zpr (the stats a character record keeps, with how each is
updated), character_awards.zpr (medals and ribbons: a stat reaching a
value), trophies.zpr (PSN trophies as tests on ribbons, stats, kills,
status) and shadowwar_contract_bonuses.zpr (per game type contract bonus
modifiers).

stat is the 1.00 kCharStat value (null for a stat 1.00 doesn't have); statName
is the name, which every build shares. cashAward is the CP an award gives
(2.00 on; 0 where the file has none).
Award indexes keep their place: removed awards (an empty CharacterAward)
are null, since trophies name ribbons by index. Enum values are the
client's (magenums.py): kCharStat*, kStatUpdate*, kStatDisplay*, kTrophy*,
kGlobalMod*, FactionType. A few kCharStat values were registered with two
values in the client (CONFLICT in magenums.py); the majority is used.
"""
import json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from zpr import load, ordered, numbers  # noqa: E402
import magenums as E  # noqa: E402

ENUMS = [E.CHAR_STAT, E.STAT_UPDATE, E.STAT_DISPLAY, E.TROPHY, E.GLOBAL_MOD, E.FACTION]


def enumed(v):
    if isinstance(v, dict):
        return {k: enumed(x) for k, x in v.items()}
    if isinstance(v, list):
        return [enumed(x) for x in v]
    for table in ENUMS:
        if isinstance(v, str) and v in table:
            return table[v]
    return numbers(v)


ARCHIVE = 'game.psarc.sdat'


def awards(lst):
    out = []
    for a in ordered(lst):
        a = a['CharacterAward']
        out.append({'name': a['Name'], 'description': a.get('Desc'), 'stat': E.CHAR_STAT.get(a['Stat']),
                    'statName': a['Stat'], 'value': a['Value'],
                    'cashAward': a.get('CashAward', 0)} if isinstance(a, dict) else None)
    return out


def extract(scripts):
    p = lambda f: load(os.path.join(scripts, f))
    stats = p('character_stats.zpr')['CharacterStatsInfoTable']['Stats']
    aw = p('character_awards.zpr')['CharacterAwardTable']
    tr = p('trophies.zpr')['MagTrophyTable']
    sw = p('shadowwar_contract_bonuses.zpr')['ShadowWarContractBonusTable']['ShadowWarGameTypeBonuses']
    bonuses = []
    for g in ordered(sw):
        cols = []
        for c in ordered(g['GameTypeContractBonuses']['ContractBonuses']):
            mods = c['ContractBonusModifierCollection'].get('ContractGlobalBonusModifiers') or {}
            cols.append([enumed({'name': m['ContractGlobalBonusModifier'].get('Name'),
                                 'modifier': m['ContractGlobalBonusModifier'].get('Modifier'),
                                 'value': m['ContractGlobalBonusModifier'].get('ModifierValue')})
                         for m in ordered(mods)])
        bonuses.append(cols)
    return {
        'source': 'run/mag/ps3/scripts/character_stats.zpr, character_awards.zpr, trophies.zpr, '
                  f'shadowwar_contract_bonuses.zpr ({ARCHIVE}), by mag/awards.py',
        'notes': [
            'stats: in file order (the order the stats screen lists them; dividers have stat 0 = kCharStatNone).',
            'medals / ribbons: index = award index (null = removed award).',
            'trophies: tests as in the file, enum names mapped to values; Award is a ribbon or medal index.',
            'contractBonuses[g][c]: GameTypeContractBonuses g, contract level c [guess: which game types g '
            'and c stand for is not confirmed].',
        ],
        'enums': {k: {str(v): n for n, v in getattr(E, k).items()} for k in
                  ('CHAR_STAT', 'STAT_UPDATE', 'STAT_DISPLAY', 'TROPHY', 'GLOBAL_MOD')},
        'stats': [{'name': s.get('Name'), 'stat': E.CHAR_STAT.get(s.get('Stat')),
                   'update': E.STAT_UPDATE.get(s.get('UpdateType')), 'display': E.STAT_DISPLAY.get(s.get('DisplayType'))}
                  if isinstance(s, dict) else None for s in ordered(stats)],
        'medals': awards(aw['Medals']['Awards']),
        'ribbons': awards(aw['Ribbons']['Awards']),
        'trophiesEnabled': tr.get('TrophiesEnabled'),
        'trophies': [{'id': t['TrophyId'], 'tests': enumed(ordered(t.get('Tests') or []))} for t in ordered(tr['Trophies'])],
        'contractBonuses': bonuses,
    }


def main():
    global ARCHIVE
    if len(sys.argv) > 3:
        ARCHIVE = sys.argv[3]
    text = json.dumps(extract(sys.argv[1]), indent=1) + '\n'
    if len(sys.argv) > 2:
        open(sys.argv[2], 'w').write(text)
    else:
        sys.stdout.write(text)


if __name__ == '__main__':
    main()
