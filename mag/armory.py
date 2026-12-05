#!/usr/bin/env python3
"""Extracts MAG's Supply Depot table (patch 2.00 on): prices, levels and item groups.

    armory.py <scripts dir> <out.json> [version label, default '2.12 tpps.psarc.sdat']

<scripts dir> is run/mag/ps3/scripts with the patch's files over the disc's
(armory.zpr and item_list.zpr). The output is the table Plugin.Medius ships
as Extensions/Mag/Data/v212/mag-armory.json (the lobby's Supply Depot
purchases and refunds; addresses in its MagArmory.cs).

Rules from mage_g (BCUS98110 2.12):
- ArmoryDataTable.faction_class_list holds one ArmoryFactionClassData per
  PMC (faction, char_class, equipment_list). The lobby emulator finds a
  purchase's entry in the soldier's PMC's list by item handle (0x7078a8 ->
  0x417bf4).
- An entry's item handle is the item's availableItems bit (0x417d20: the
  handle's low 10 bits), numbered as charactertables.py does: list 0
  (FactionTypeAll) item k is bit k, any other list's item k is 50 + k.
  Entries whose id is in no item list get bit -1 and are dropped.
- cash_refund_factor (ArmoryDataTable +0x30) scales a refund (0x6ff594).
"""
import json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from zpr import load, ordered, number  # noqa: E402
import magenums as E  # noqa: E402

VERSION = '2.12 tpps.psarc.sdat'


def get(t, key, default=None):
    """t[key] for a table; an empty table parses as [] and has no keys."""
    return t.get(key, default) if isinstance(t, dict) else default


def extract(scripts):
    p = lambda f: load(os.path.join(scripts, f))
    bits = {}
    for j, fl in enumerate(ordered(p('item_list.zpr')['ItemList']['factionItemLists'])):
        for k, n in enumerate(get(it, 'id') for it in ordered(fl['items'])):
            if n and n not in bits:
                bits[n] = ((j << 10 | k) + (50 if j else 0)) & 0x3ff
    table = p('armory.zpr')['ArmoryDataTable']
    missing = set()
    factions = []
    for data in (get(table, 'faction_class_list') or {}).values():
        items = []
        for e in ordered(get(data, 'equipment_list') or []):
            name = get(e, 'id')
            if name not in bits:
                missing.add(name)
                continue
            items.append({'name': name, 'bit': bits[name],
                          'price': int(number(get(e, 'price', 0))),
                          'level': int(number(get(e, 'level', 0))),
                          'skillId': get(e, 'skill_id') or '',
                          'economyType': int(number(get(e, 'economy_type', 0))),
                          'groupParent': get(e, 'group_parent') or ''})
        factions.append({'faction': E.FACTION[get(data, 'faction')],
                         'characterClass': get(data, 'char_class'),
                         'items': items})
    out = {'source': f'scripts/armory.zpr, item_list.zpr ({VERSION})',
           'refundFactor': number(get(table, 'cash_refund_factor', 0)),
           'perLevelMinimumCashOnRespec': int(number(get(table, 'per_level_minimum_cash_on_respec', 0))),
           'factions': factions}
    return out, missing


def main():
    global VERSION
    if len(sys.argv) > 3:
        VERSION = sys.argv[3]
    out, missing = extract(sys.argv[1])
    json.dump(out, open(sys.argv[2], 'w'), indent=1)
    print('factions', [(f['faction'], len(f['items'])) for f in out['factions']],
          'refund', out['refundFactor'], 'missing items', sorted(missing))


if __name__ == '__main__':
    main()
