#!/usr/bin/env python3
"""Extracts MAG's character classes (per PMC: class, health) for the server.

    characterclasses.py <character_class.zpr> <item_list.zpr> [out.json]

The file is run/mag/ps3/scripts/character_class.zpr in the disc's
game.psarc.sdat. Each CharacterClassInfo names a FactionType and a
CharacterClassType; the enum values are the client's (FactionType
to-string 0x17dbe0: Green 0, Black 1, Red 2; CharacterClassType from
magenums.py: MAG 21, MagTraining 22). Each class is also written by name
("MAG"), which the server looks it up by.
"""
import json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from zpr import parse  # noqa: E402

FACTIONS = {'FactionTypeGreen': 0, 'FactionTypeBlack': 1, 'FactionTypeRed': 2}
from magenums import CHARACTER_CLASS as CLASSES  # noqa: E402

# InventoryList keys -> ItemSlot values (registered at 0x578e1c: Primary 0,
# Backup 1, Swipe 2, Heavy 3, Gear1 4, Gear2 5, PDA 6, C4 7, Satchel 8,
# Parachute 9, ApparelHead 10, ApparelFace 11, Armor 12, Uniform 13,
# PrimarySight 14, PrimaryMagazine 15, PrimaryFirepoint 16,
# PrimaryUnderbarrel 17, BackupSight 18, BackupMagazine 19,
# BackupFirepoint 20, HeavySight 21). A loadout is these 22 slots in order.
SLOTS = {
    'Primary': 0, 'Backup': 1, 'Swipe': 2, 'Heavy': 3, 'Gear1': 4, 'Gear2': 5, 'PDA': 6, 'C4': 7,
    'Satchel': 8, 'Parachute': 9, 'ApparelHead': 10, 'ApparelFace': 11, 'Armor': 12, 'Uniform': 13,
    'PrimarySight': 14, 'PrimaryMagazine': 15, 'PrimaryFirePoint': 16, 'PrimaryUnderBarrel': 17,
    'BackupSight': 18, 'BackupMagazine': 19, 'BackupFirePoint': 20, 'HeavySight': 21,
}
SLOT_COUNT = 22
EMPTY = 0xFFFF


def item_ids(item_list_path):
    """Item id (0x4b9944, unmasked): the first faction list j holding the item, at
    index k (commented-out placeholders keep their index): (j << 10 | k) + (j ? 50 : 0)."""
    text = open(item_list_path, encoding='latin1').read()
    ids, j = {}, -1
    for line in text.splitlines():
        if re.match(r'\s*FactionItemList\d+\s*=', line):
            j += 1
        m = re.match(r'\s*ItemListData(\d+)\s*=', line)
        if m:
            k = int(m.group(1))
        m = re.match(r'\s*id\s*=\s*"([^"]+)"', line)
        if m and m.group(1) not in ids:
            ids[m.group(1)] = ((j << 10) | k) + (50 if j else 0)
    return ids


def kit(entry, ids, missing):
    slots = [EMPTY] * SLOT_COUNT
    for key, name in entry.items():
        if not name:
            continue
        if key not in SLOTS:
            missing.add(f'slot {key}')
            continue
        if name not in ids:
            missing.add(name)
            continue
        slots[SLOTS[key]] = ids[name]
    return slots


def extract(path, item_list_path):
    classes = parse(open(path, encoding='latin1').read())['CharacterClassTable']['Classes']
    infos = [classes[k]['CharacterClassInfo']
             for k in sorted(classes, key=lambda k: int(re.sub(r'\D', '', k)))]
    ids, missing = item_ids(item_list_path), set()
    out = {
        'source': 'run/mag/ps3/scripts/character_class.zpr and item_list.zpr (game.psarc.sdat), by mag/characterclasses.py',
        'classes': [{
            'faction': FACTIONS[i['Faction']],
            'class': CLASSES[i['Class']],
            'name': i['Class'].removeprefix('CharacterClassType'),
            'health': float(i['Health']),
            'defaultLoadouts': [kit(e, ids, missing) for e in i.get('InventoryList', [])],
        } for i in infos],
    }
    if missing:
        sys.stderr.write('not in item_list.zpr (left empty): ' + ', '.join(sorted(missing)) + '\n')
    return out


def main():
    text = json.dumps(extract(sys.argv[1], sys.argv[2]), indent=1) + '\n'
    if len(sys.argv) > 3:
        open(sys.argv[3], 'w').write(text)
    else:
        sys.stdout.write(text)


if __name__ == '__main__':
    main()
