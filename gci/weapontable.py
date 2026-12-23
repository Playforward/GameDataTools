#!/usr/bin/env python3
"""The weapon table BotAgent's GCI bridge uses to arm bots with their loadout's guns, from the game database.

    weapontable.py <Siren.gamedb> <out weapons.json>

Use the 1.06 title update's Siren.gamedb. Writes:
  "weapons": Arsenal/Weapons record names in record order: a weapon's index there is the u16 the client messages
             129 (equip) and 152 (reload) carry and the arsenal's array index (checked live 2026-12-08: 13 =
             AssaultRifleReflex);
  "slots":   the five loadout slots in the grid's order (0xe6569c: PrimaryEquipment, SecondaryEquipment,
             SupportEquipment_1, SupportEquipment_2, Armor), each the list Customization/Global "Global" gives for it:
             per entry the equipment pack (or item) name and its configurations, each as the weapon index for the
             Joker and the Batman side (null where the pack names none; Arsenal/Gear items are not weapons: null);
  "ammo":    per weapon (same order as "weapons"), [rounds a player spawns with, most it can carry]: its
             Arsenal/Weapons/Default AmmoName's Arsenal/Ammo/Default PickupInitialAmount and MaxAmount (added
             2026-12-15: the host fires nothing once that total is spent, CWeapon::Fire 0x932a24 via 0x937cec); null
             for a weapon with no such ammo (melee, gear).
  "refill":  per weapon, rounds a care station gives each update (Arsenal/RefillStations "CareStation", matched by
             the same AmmoName; added 2026-12-15); null where it gives none.
  "care_station": that station's reach (radius_cm), update period (update_ms) and health per update. Every
             RefillStation in the 8 multiplayer maps is a CareStation (their ObjectDB records, checked 2026-12-15);
             where they stand is games/gci/supply.json (supplypoints.py).
A loadout's grid byte 0 of a slot picks the entry, byte 1 the configuration. Only names and indexes are written, no game files.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gamedb  # noqa: E402

SLOTS = ['PrimaryEquipment', 'SecondaryEquipment', 'SupportEquipment_1', 'SupportEquipment_2', 'Armor']


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    g = gamedb.GameDb(sys.argv[1])
    db = {c['name']: {r['name']: g.expanded(r) for r in c['records']} for c in g.categories if c['name'] != '_Structures'}
    weapons = list(db['Arsenal/Weapons'].keys())
    defaults, ammo_db = db['Arsenal/Weapons/Default'], db['Arsenal/Ammo/Default']

    def ammo_of(name):
        rec = db['Arsenal/Weapons'][name] or {}
        d = defaults.get((rec.get('default') or '').rsplit('/', 1)[-1], {})
        am = d.get('AmmoName')
        am = am[0] if isinstance(am, list) else am
        a = ammo_db.get((am or '').rsplit('/', 1)[-1])
        if not a or not a.get('PickupInitialAmount'):
            return None
        return [a['PickupInitialAmount'], a.get('MaxAmount') or a['PickupInitialAmount']]
    care = db['Arsenal/RefillStations']['CareStation']
    care_ammo = care['Ammo'] if isinstance(care['Ammo'], list) else [care['Ammo']]
    care_per = {(c['Ammo'] or '').rsplit('/', 1)[-1]: c['AmountPerUpdate'] for c in care_ammo if c.get('Ammo')}

    def refill_of(name):
        rec = db['Arsenal/Weapons'][name] or {}
        d = defaults.get((rec.get('default') or '').rsplit('/', 1)[-1], {})
        am = d.get('AmmoName')
        am = am[0] if isinstance(am, list) else am
        return care_per.get((am or '').rsplit('/', 1)[-1]) if ammo_of(name) else None
    index = {f'Arsenal/Weapons/{n}': i for i, n in enumerate(weapons)}
    packs = db['Customization/EquipmentPacks']
    glob = db['Customization/Global']['Global']

    def configs(target):
        """Configurations of an equipment pack, or the item itself, as [joker, batman] weapon indexes."""
        if target is None:
            return []
        if target.startswith('Customization/EquipmentPacks/'):
            c = packs[target.rsplit('/', 1)[1]]['Configurations']
            c = c if isinstance(c, list) else [c]
            return [[index.get(x.get('Joker')), index.get(x.get('Batman'))] for x in c]
        return [[index.get(target), index.get(target)]]

    slots = {}
    for name in SLOTS:
        lst = glob[name]
        lst = lst if isinstance(lst, list) else [lst]
        slots[name] = [{'name': (e['Equipment'][0] or '').rsplit('/', 1)[-1], 'configs': configs(e['Equipment'][0])}
                       for e in lst]
    json.dump({'source': 'GameDataTools gci/weapontable.py from Siren.gamedb 1.06', 'weapons': weapons,
               'ammo': [ammo_of(n) for n in weapons],
               'refill': [refill_of(n) for n in weapons],
               'care_station': {'radius_cm': care['radius'], 'update_ms': care['UpdateRate'],
                                'health_per_update': care['Health']['AmountPerUpdate']},
               'slots': [{'slot': n, 'entries': slots[n]} for n in SLOTS]}, open(sys.argv[2], 'w'), indent=1)
    print(f'{len(weapons)} weapons; ' + ', '.join(f'{n} {len(slots[n])}' for n in SLOTS) + f' -> {sys.argv[2]}')


if __name__ == '__main__':
    main()
