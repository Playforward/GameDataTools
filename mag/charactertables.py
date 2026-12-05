#!/usr/bin/env python3
"""Extracts MAG's character progression tables: skills, experience levels, item lists.

    charactertables.py <scripts dir> <out.json> [version label, default '1.00 game.psarc.sdat']

<scripts dir> is run/mag/ps3/scripts from game.psarc.sdat. Reads
character_skills.zpr (MagCharacterSkillTable), experience.zpr
(ExperienceTable) and item_list.zpr. The output is the table Plugin.Medius
ships as Extensions/Mag/Data/mag-character-tables.json (the lobby's skill
purchase, respec and level rules; addresses in its MagSkillTable.cs).

Rules from mage_g (BCUS98110 1.00):
- Skill id = index in Skills (GetSkill 0x8b41c8); retired skills stay as
  empty entries.
- A PMC's skill items are its own Equipment block, or the Default block's
  when it has none (0x8b20d4).
- Item bit (0x4b9944): the first faction list holding the item; list 0
  (FactionTypeAll) item k is bit k, any other list's item k is 50 + k.
  Commented-out placeholders keep their index (null in itemLists); names
  in no list get bit -1.
- Max level = Levels count - 1 (0x8df690; entry 0 unused).
Skill modifiers (each PMC block's Modifiers, else the Default block's) are
{kCharMod name: value}; a character's modifier is the sum over its
purchased skills, applied as base * (1 + sum) (SimCharacter::ApplyDamage's
incapacitated time, 1.00 0x939da8: fmadds base, mod, base; the character's
sum at +0x1434), except kCharModResuscitatePercent, which is the fraction
of health a revive gives (Resuscitation I 0.5, II +0.25).
Enum values are the client's (magenums.py): FactionType Green/Black/Red
0/1/2 for the per-PMC blocks, kSkillSpecialty* (0xc63e4...).
"""
import json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from zpr import load, ordered, number  # noqa: E402
import magenums as E  # noqa: E402

# Per-PMC blocks of a skill, in FactionType order (Green 0, Black 1, Red 2).
FACTIONS = [n[len('FactionType'):] for n, _ in sorted(E.FACTION.items(), key=lambda kv: kv[1])]


def get(t, key, default=None):
    """t[key] for a table; an empty table parses as [] and has no keys."""
    return t.get(key, default) if isinstance(t, dict) else default


def keyed(t, prefix):
    """A Name0 = ..., Name1 = ... table's values in order, checking the names run 0, 1, 2..."""
    keys = list(t) if isinstance(t, dict) else []
    for i, k in enumerate(keys):
        assert k == f'{prefix}{i}', (k, prefix, i)
    return [t[k] for k in keys]


def modifiers(t):
    """A block's Modifiers as {kCharMod name: value}; a modifier with no ModifierValue (an ability such as kCharModTurretMinimap) is 1."""
    out = {}
    for m in ordered(t or []):
        name = get(m, 'Modifier')
        if name:
            out[name] = out.get(name, 0) + number(get(m, 'ModifierValue', 1))
    return out


def elements(t):
    return [get(e, 'element') for e in ordered(t or [])]


VERSION = '1.00 game.psarc.sdat'


def extract(scripts):
    p = lambda f: load(os.path.join(scripts, f))
    lists = ordered(p('item_list.zpr')['ItemList']['factionItemLists'])
    bits, list_names = {}, []
    for j, fl in enumerate(lists):
        names = [get(it, 'id') for it in ordered(fl['items'])]
        list_names.append(names)
        for k, n in enumerate(names):
            if n and n not in bits:
                bits[n] = ((j << 10 | k) + (50 if j else 0)) & 0x3ff
    missing = set()

    def item(n):
        b = bits.get(n)
        if b is None:
            missing.add(n)
        return {'name': n, 'bit': b if b is not None else -1}

    tab = p('character_skills.zpr')['MagCharacterSkillTable']
    skills = []
    for i, v in enumerate(keyed(tab['Skills'], 'MagCharacterSkill')):
        s = get(v, 'MagCharacterSkill')
        d = get(s, 'Default') or []
        default_items = elements(get(d, 'Equipment'))
        fac = []
        for f in FACTIONS:
            fb = get(s, f) or []
            own = elements(get(fb, 'Equipment'))
            fac.append({'available': bool(get(fb, 'Available', False)),
                        'name': get(fb, 'Name') or get(d, 'Name') or '',
                        'items': [item(n) for n in (own or default_items)],
                        'modifiers': modifiers(get(fb, 'Modifiers') or get(d, 'Modifiers'))})
        spec = get(s, 'Specialty')
        skills.append({'id': i, 'tier': get(s, 'Tier'), 'group': get(s, 'Group'), 'category': get(s, 'Category'),
                       'skillId': get(s, 'SkillID'), 'parentSkill': get(s, 'ParentSkill') or None,
                       'skillPrerequisite': get(s, 'SkillPrerequisite') or None,
                       'levelPrerequisite': get(s, 'LevelPrerequisite'), 'skillLevel': get(s, 'SkillLevel'),
                       'specialty': E.SKILL_SPECIALTY.get(spec, -1) if spec else -1,
                       'specialtyWeight': get(s, 'SpecialtyWeight', 0), 'cost': get(s, 'Cost', 0),
                       'icon': get(s, 'Icon'), 'factions': fac})
    by_id = {sk['skillId']: sk['id'] for sk in skills if sk['skillId']}
    for sk in skills:
        # 2.x names its prerequisites by SkillID; resolve them to skill numbers.
        sk['parent'] = by_id.get(sk.pop('parentSkill')) if sk.get('parentSkill') else None
        sk['prerequisite'] = by_id.get(sk.pop('skillPrerequisite')) if sk.get('skillPrerequisite') else None
        sk.pop('parentSkill', None); sk.pop('skillPrerequisite', None)
    tiers = []
    for v in ordered(tab.get('Tiers', {})):
        t = get(v, 'MagCharacterSkillTier')
        tiers.append({'category': get(t, 'Category'),
                      'prereqPoints': [[get(get(t, f) or [], f'Tier{n}_PrereqPoints', 0) for n in (2, 3, 4, 5)]
                                       for f in FACTIONS]})
    respec = [get(get(v, 'MagCharacterSkillReSpec'), 'Points') for v in ordered(tab['ReSpec'])]

    et = p('experience.zpr')['ExperienceTable']
    levels = []
    for n, v in enumerate(keyed(et['Levels'], 'ExperienceLevel')):
        e = get(v, 'ExperienceLevel') or []
        levels.append({'level': n, 'experience': get(e, 'Experience', 0),
                       'skillPointsGained': get(e, 'SkillPointsGained', 0),
                       'loadoutBudget': get(e, 'LoadoutBudget', 0), 'rank': get(e, 'Rank', 0)})
    out = {'source': f'MAG (BCUS98110 {VERSION}): scripts/character_skills.zpr, experience.zpr, item_list.zpr',
           'experienceRequiredScale': get(et, 'ExperienceRequiredScale', 1.0),
           'maxLevel': len(levels) - 1,
           'levels': levels, 'reSpecPoints': respec, 'tiers': tiers, 'skills': skills,
           'itemLists': list_names}
    return out, missing


def main():
    global VERSION
    if len(sys.argv) > 3:
        VERSION = sys.argv[3]
    out, missing = extract(sys.argv[1])
    # Same layout as the file Plugin.Medius embeds (indent 1, no trailing newline).
    json.dump(out, open(sys.argv[2], 'w'), indent=1)
    print('skills', len(out['skills']), 'levels', out['maxLevel'], 'respec', out['reSpecPoints'],
          'missing items', sorted(missing))


if __name__ == '__main__':
    main()
