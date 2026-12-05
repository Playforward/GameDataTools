#!/usr/bin/env python3
"""Extracts the in-battle rules the server applies: experience awards and healing.

    battlerules.py <scripts dir> <out.json> [build label]

<scripts dir> is run/mag/ps3/scripts (1.00: game.psarc.sdat; 2.12: tpps.psarc
laid over it). Reads:
- experience.zpr, ExperienceTable.Awards: the battle experience each event
  is worth (EnemyKilled 5, EnemyKillAssist 3, ...; ExperienceToHealOtherRatio
  is experience per point healed). Nested tables (VictoryModifier,
  LeadershipPoints_*) are kept as tables.
- active_items.lua, ActiveItemDataTable: every "<item>_heal_<setting>" entry,
  grouped by item id (the ActiveItemData id, which is the item's name in
  mag-items.json): medkit heal_percent 100 / heal_duration 8 (2.12: percent
  of the target's health restored per use, spread over the duration),
  first_aid_pack 50 / 3.
- experience.zpr, ExperienceTable.LongDistanceKills_Range: how far a kill
  must be to count as kCharStatLongDistanceKills (120 m in both builds).
- character_gameplay.zpr, CharacterGameplaySettings: fIncapacitatedTime (30 s
  from going down to bleeding out) and fIncapacitatedDamageThreshold (100: a
  killing hit of at least this much kills outright; SimCharacter::ApplyDamage,
  1.00 0x939b40, compares the last hit, damage model +0x84, against it).

The builds differ (2.12 raised ExperiencePerRepairUnit and added the vehicle
and turret assist awards; the medkit's range and radius shrank), so each
build gets its own table.
"""
import json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from zpr import load, numbers  # noqa: E402

HEAL = re.compile(r'^(?P<item>\w+?)_heal_(?P<setting>\w+)$')


def camel(name):
    head, *rest = name.split('_')
    return head + ''.join(p.title() for p in rest)


def main():
    scripts, out = sys.argv[1], sys.argv[2]
    label = sys.argv[3] if len(sys.argv) > 3 else scripts
    experience = load(os.path.join(scripts, 'experience.zpr'))['ExperienceTable']
    awards = numbers(experience['Awards'])
    items = load(os.path.join(scripts, 'active_items.lua'))['ActiveItemDataTable']
    healing = {}
    for key, value in items.items():
        m = HEAL.match(key)
        if not m:
            continue
        v = numbers(value)
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            healing.setdefault(m.group('item'), {})[camel('heal_' + m.group('setting'))] = v
    gameplay = numbers(load(os.path.join(scripts, 'character_gameplay.zpr'))['CharacterGameplaySettings'])
    incapacitation = {'time': gameplay['fIncapacitatedTime'], 'damageThreshold': gameplay['fIncapacitatedDamageThreshold']}
    data = {
        'source': f'{label}: experience.zpr (ExperienceTable.Awards, LongDistanceKills_Range), active_items.lua (ActiveItemDataTable *_heal_*), character_gameplay.zpr (fIncapacitated*), by mag/battlerules.py',
        'experienceAwards': awards,
        'healing': healing,
        'incapacitation': incapacitation,
        'longDistanceKillRange': numbers(experience['LongDistanceKills_Range']),
    }
    with open(out, 'w') as f:
        json.dump(data, f, indent=1)
        f.write('\n')


if __name__ == '__main__':
    main()
