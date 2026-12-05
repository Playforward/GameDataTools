#!/usr/bin/env python3
"""Extracts MAG's command abilities (air strikes, sensors, strategic assets) and leadership levels.

    abilities.py <scripts dir> [out.json]

<scripts dir> is run/mag/ps3/scripts from game.psarc.sdat (1.00) or from 2.12's
tpps.psarc.sdat (extracted over 1.00's tree, see docs/GAME-DATA.md). 2.12's
global table lists abilities per game type by name (m_gameTypeAbilities, with
one TeamAbilities per team and a team override) and numbers its ability and
char-mod enums differently (magenums ABILITY_ACTION_TYPE_212, CHAR_MOD_212);
the format is detected and the matching enums are used. Reads
abilities/global_ability_properties.zpr (global cooldowns, and per game
type which squad / platoon command abilities and strategic assets the
attacker and defender get), the per ability tables it names
(abilities/*.zpr: cooldowns, delays, durations, damage, per PMC entries),
abilities/ability_contract_modification_properties.zpr and
character_leadership_abilities.zpr (leadership levels and their squad
buffs).

Enum values are the client's (magenums.py): kAbilityActionType*,
kStrategicType*, kCharMod*, FactionType. Presentation values (sound,
effect, model and sequence paths, voice-over) are left out.
"""
import glob, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from zpr import load, ordered, numbers  # noqa: E402
import magenums as E  # noqa: E402

PRESENTATION = re.compile(r'VO|Audio|Sound|Effect|FX|Model|Seq|Anim|Icon|Mesh|Camera|Rumble|Music')
GAME_TYPES = {'64': E.GAME_TYPE['GameType64'], '128': E.GAME_TYPE['GameType128'], '256': E.GAME_TYPE['GameType256']}


ACTION, CHARMOD = E.ABILITY_ACTION_TYPE, E.CHAR_MOD


def strip(v):
    """numbers() of a table without presentation-only entries; enum names mapped to values."""
    if isinstance(v, dict):
        return {k: strip(x) for k, x in v.items()
                if not PRESENTATION.search(k) and not (isinstance(x, str) and '/' in x)}
    if isinstance(v, list):
        return [strip(x) for x in v]
    if isinstance(v, str):
        for table in (E.FACTION, ACTION, E.STRATEGIC_TYPE, CHARMOD):
            if v in table:
                return table[v]
        if re.fullmatch(r'-?\d+(\.\d*)?f', v):  # "-1.f"
            return float(v[:-1])
    return numbers(v)


def elements(v):
    return [x['element'] for x in ordered(v or [])]


def teams_212(g):
    """2.12: per game type name, its team override and each team's lists (TeamAbilities0, 1, ...)."""
    out = {}
    for entry in ordered(g['m_gameTypeAbilities']):
        entry = entry['GameTypeAbilities']
        out[entry['m_gameType']] = {
            'teamOverride': entry.get('m_teamOverride'),
            'teams': [{
                'squadCommands': [ACTION[x] for x in elements(t['TeamAbilities'].get('SquadCommandTypes'))],
                'platoonCommands': [ACTION[x] for x in elements(t['TeamAbilities'].get('PlatoonCommandTypes'))],
                'strategic': [E.STRATEGIC_TYPE[x] for x in elements(t['TeamAbilities'].get('StrategicTypes'))],
            } for t in ordered(entry['m_teamAbilities'])]}
    return out


def extract(scripts):
    global ACTION, CHARMOD
    a = lambda f: load(os.path.join(scripts, 'abilities', f))
    g = a('global_ability_properties.zpr')['GlobalAbilityProps']
    v212 = 'm_gameTypeAbilities' in g
    if v212:
        ACTION, CHARMOD = E.ABILITY_ACTION_TYPE_212, E.CHAR_MOD_212
    per_type = {}
    for size, gt in ({} if v212 else GAME_TYPES).items():
        per_type[str(gt)] = {
            side.lower(): {
                'squadCommands': [E.ABILITY_ACTION_TYPE[x] for x in elements(g.get(f'{side}SquadCommandTypes{size}'))],
                'platoonCommands': [E.ABILITY_ACTION_TYPE[x] for x in elements(g.get(f'{side}PlatoonCommandTypes{size}'))],
                'strategic': [E.STRATEGIC_TYPE[x] for x in elements(g.get(f'{side}StrategicTypes{size}'))],
            } for side in ('Attacker', 'Defender')}
    named = {os.path.basename(g[k]) for k in g if k.startswith('PropTable')}
    tables = {}
    for path in sorted(glob.glob(os.path.join(scripts, 'abilities', '*.zpr'))):
        f = os.path.basename(path)
        if f in ('global_ability_properties.zpr', 'ability_contract_modification_properties.zpr'):
            continue
        d = load(path)
        root = next(iter(d))
        tables[root] = dict(strip(d[root]), file='abilities/' + f, listedInGlobalProps=f in named)
    lead = load(os.path.join(scripts, 'character_leadership_abilities.zpr'))['CharacterLeadershipAbilityTable']
    levels = []
    for lv in ordered(lead['LeadershipAbilityLevels']):
        lv = lv['CharacterLeadershipAbilityLevel']
        levels.append({'name': lv.get('Name'), 'modifiers': [
            {'name': m['CharacterLeadershipModifier'].get('Name'),
             'modifier': CHARMOD[m['CharacterLeadershipModifier']['Modifier']],
             'value': m['CharacterLeadershipModifier'].get('ModifierValue')}
            for m in ordered(lv.get('LeadershipModifiers') or [])]})
    return {
        'source': ('run/mag/ps3/scripts/abilities/*.zpr, character_leadership_abilities.zpr '
                   + ('(2.12 tpps.psarc.sdat)' if v212 else '(game.psarc.sdat)') + ', by mag/abilities.py'),
        'notes': [
            ('gameTypesByName (2.12): per game type name, teams[i] = the lists of team i (TeamAbilitiesi); '
             'gameTypes is empty.' if v212 else 'gameTypes: by GameType value; which command abilities each side may call.'),
            'tables: every abilities/*.zpr ability table by its root table name, presentation entries '
            'removed; listedInGlobalProps: named by a PropTableN of global_ability_properties.zpr (Charge, '
            'RapidResupply and SupplyLineStrike are not).',
            'leadershipLevels[i]: leadership level i (0 none, 1 squad, 2 platoon, 3 OIC [guess: index = '
            'the record\'s leadershipLevel]).',
        ],
        'enums': {k: {str(v): n for n, v in getattr(E, k + ('_212' if v212 and k in ('ABILITY_ACTION_TYPE', 'CHAR_MOD') else '')).items()}
                  for k in ('ABILITY_ACTION_TYPE', 'STRATEGIC_TYPE', 'CHAR_MOD', 'GAME_TYPE', 'FACTION')},
        'commandGlobalCoolDownMs': numbers(g.get('CommandGlobalCoolDown_ms')),
        'strategicGlobalCoolDownMs': numbers(g.get('StrategicGlobalCoolDown_ms')),
        'gameTypes': per_type,
        **({'gameTypesByName': teams_212(g)} if v212 else {}),
        'tables': tables,
        'contractModification': strip(a('ability_contract_modification_properties.zpr')
                                      ['AbilityContractModificationProps']),
        'leadershipMaxSeparationRange': lead.get('MaxSeparationRange'),
        'leadershipLevels': levels,
    }


def main():
    text = json.dumps(extract(sys.argv[1]), indent=1) + '\n'
    if len(sys.argv) > 2:
        open(sys.argv[2], 'w').write(text)
    else:
        sys.stdout.write(text)


if __name__ == '__main__':
    main()
