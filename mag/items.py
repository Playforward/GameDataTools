#!/usr/bin/env python3
"""Extracts MAG's item table: every item id with its name, type, faction and slots.

    items.py <scripts dir> [out.json]

<scripts dir> is run/mag/ps3/scripts from game.psarc.sdat. Reads
item_list.zpr (the item ids), equipment.zpr's tables (weapons.lua,
attachments.lua, simple_items.lua, active_items.lua, passive_items.lua,
armor_items.lua, uniform_items.lua), armory.zpr (armory costs and order per
PMC) and entitled_gear.zpr (pre-order / voucher items).

Item id (client 0x4b9944, unmasked): (list << 10 | index) + (list ? 50 : 0),
list being the first FactionItemList holding the item; the AvailableItems
bit of a character record is that id & 0x3ff (see characterclasses.py).

armorySlot is what the client's item-to-armory-slot function (0x4b9e38)
returns for the item:
  weapon      armory_slot Primary 0 / Backup 1 / Heavy 2; with Default, the
              animation_type picks it (rifle 0, pistol 1, launcher 2), else
              an Equipment menu slot gives 3 (gear)
  simple      Apparel: ApparelHead 4, ApparelFace 5
  attachment  Sight / Laser 8, ExtendedMagazine 9, Suppressor 10,
              Launcher / Bipod / ForwardGrip 11
  active      Medkit / Repairkit / FirstAidPack 3, TurretScrambler / HeavyAmmoPack 2
  passive     3; armor 7; uniform 6; anything else none (12 -> null)
itemSlots maps that to ItemSlot values by the slots' names (Primary,
Backup, Heavy, Gear1/Gear2, ApparelHead/Face, Uniform, Armor, the weapon
Sight/Magazine/Firepoint/Underbarrel slots). That mapping is [guess]: the
client function that turns an armory slot into ItemSlots was not read.
Which attachments fit which weapon is the weapon's attachment_list.

Enum values are the client's (magenums.py).
"""
import json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from zpr import parse, number  # noqa: E402
from characterclasses import item_ids, SLOTS  # noqa: E402
import magenums as E  # noqa: E402

S = E.ITEM_SLOT
ARMORY_TO_ITEM_SLOTS = {  # [guess] by slot names, see above
    0: [S['kItemSlotPrimary']], 1: [S['kItemSlotBackup']], 2: [S['kItemSlotHeavy']],
    3: [S['kItemSlotGear1'], S['kItemSlotGear2']], 4: [S['kItemSlotApparelHead']],
    5: [S['kItemSlotApparelFace']], 6: [S['kItemSlotUniform']], 7: [S['kItemSlotArmor']],
    8: [S['kItemSlotPrimarySight'], S['kItemSlotBackupSight'], S['kItemSlotHeavySight']],
    9: [S['kItemSlotPrimaryMagazine'], S['kItemSlotBackupMagazine']],
    10: [S['kItemSlotPrimaryFirepoint'], S['kItemSlotBackupFirepoint']],
    11: [S['kItemSlotPrimaryUnderbarrel']],
}
FACTION_ALL = 'FactionTypeAll'

TABLES = [  # file, root, list, entry, item type
    ('weapons.lua', 'WeaponDataTable', 'WeaponDataList', 'WeaponData', 'kWeapon'),
    ('attachments.lua', 'AttachmentDataTable', 'AttachmentDataList', 'AttachmentData', 'kAttachmentItem'),
    ('simple_items.lua', 'SimpleItemDataTable', 'SimpleItemDataList', 'SimpleItemData', 'kSimpleItem'),
    ('active_items.lua', 'ActiveItemDataTable', 'ActiveItemDataList', 'ActiveItemData', 'kActiveItem'),
    ('passive_items.lua', 'PassiveItemDataTable', 'PassiveItemDataList', 'PassiveItemData', 'kPassiveItem'),
    ('armor_items.lua', 'ArmorItemDataTable', 'ArmorItemDataList', 'ArmorItemData', 'kArmorItem'),
    ('uniform_items.lua', 'UniformItemDataTable', 'UniformItemDataList', 'UniformItemData', 'kUniformItem'),
]




def armory_entry(x, by_name):
    """One armory item. 1.00: id, level, cost (skill points). 2.x (the Supply
    Depot economy): id, price (credit points), level, skill_id, loadout_cost,
    economy_type (index into economy_types), and a group_parent for variants
    bought together."""
    entry = {'item': by_name.get(x['id']), 'name': x['id'], 'level': x['level']}
    if 'cost' in x:
        entry['cost'] = x['cost']
    for src, dst in (('price', 'price'), ('loadout_cost', 'loadoutCost'), ('economy_type', 'economyType'),
                     ('skill_id', 'skill'), ('group_parent', 'groupParent')):
        if x.get(src) not in (None, ''):
            entry[dst] = x[src]
    return entry

def pmc(faction):
    """The PMC an item belongs to: FactionType 0-2, or the PMC a 2.x vehicles faction names; None for all PMCs."""
    if faction in (None, FACTION_ALL):
        return None
    if faction in E.FACTION_VEHICLES:
        return E.FACTION[faction.removesuffix('Vehicles')]
    return E.FACTION[faction]

def entries(v):
    """A table's list, written either as a Lua list or as Name0 = {...}, Name1 = ... (kept in order)."""
    if isinstance(v, list):
        return v
    return [v[k] for k in sorted(v, key=lambda k: int(re.sub(r'\D', '', k) or 0))]


def definitions(scripts):
    out = {}
    for f, root, lst, entry, typ in TABLES:
        for e in entries(parse(open(os.path.join(scripts, f), encoding='latin1').read())[root][lst]):
            d = e[entry]
            out.setdefault(d['id'], (typ, f, d))
    return out


def enum(table, name):
    return table.get(name) if name else None


def armory_slot(typ, d):
    """Client 0x4b9e38 (see the module doc); None for its 12 (no slot)."""
    if typ == 'kWeapon':
        slot = d.get('armory_slot', 'kArmorySlotDefault')
        if slot == 'kArmorySlotPrimary':
            return 0
        if slot == 'kArmorySlotBackup':
            return 1
        if slot == 'kArmorySlotHeavy':
            return 2
        anim = d.get('animation_type', '')
        if anim in ('rifle', 'pistol', 'launcher'):
            return {'rifle': 0, 'pistol': 1, 'launcher': 2}[anim]
        return 3 if d.get('menu_selection_slot') == 'kSelectionMenuSlotEquipment' else None
    if typ == 'kSimpleItem':
        if d.get('simpleitem_type') != 'kSimpleItemApparel':
            return None
        return {'kCharAttachTypeApparelHead': 4, 'kCharAttachTypeApparelFace': 5}.get(
            d.get('character_attachment_type'))
    if typ == 'kAttachmentItem':
        return {'kAttachTypeLauncher': 11, 'kAttachTypeSight': 8, 'kAttachTypeSuppressor': 10,
                'kAttachTypeLaser': 8, 'kAttachTypeBipod': 11, 'kAttachTypeForwardGrip': 11,
                'kAttachTypeExtendedMagazine': 9}.get(d.get('attachment_type'))
    if typ == 'kActiveItem':
        v = E.ACTIVE_ITEM_TYPE.get(d.get('activeitem_type'), -1)
        return 3 if 0 <= v <= 2 else 2 if 3 <= v <= 4 else None
    if typ == 'kPassiveItem':
        v = E.PASSIVE_ITEM_TYPE.get(d.get('passiveitem_type'), -1)
        return 3 if 0 <= v <= 4 else None
    return {'kArmorItem': 7, 'kUniformItem': 6}.get(typ)


def details(typ, d):
    names = lambda lst: [x['WeaponAttachment']['name'] if 'WeaponAttachment' in x else x.get('name')
                         for x in entries(lst or [])]
    if typ == 'kWeapon':
        return {'category': enum(E.WEAPON_CATEGORY, d.get('category')),
                'characterAttachType': enum(E.CHAR_ATTACH_TYPE, d.get('character_attachment_type')),
                'menuSelectionSlot': enum(E.SELECTION_MENU_SLOT, d.get('menu_selection_slot')),
                'animationType': d.get('animation_type') or None, 'ammo': d.get('ammo_name') or None,
                'magazineCapacity': number(d.get('magazine_capacity')),
                'extendedMagazineCapacity': number(d.get('extended_magazine_capacity')),
                'initialMagazineCount': number(d.get('initial_magazine_count')),
                'attachments': names(d.get('attachment_list')),
                'requiredSight': d.get('required_sight_attachment') or None,
                'requiredUnderbarrel': d.get('required_underbarrel_attachment') or None}
    if typ == 'kAttachmentItem':
        return {'attachType': enum(E.ATTACH_TYPE, d.get('attachment_type')), 'weapon': d.get('weapon_name') or None}
    if typ == 'kSimpleItem':
        return {'simpleItemType': enum(E.SIMPLE_ITEM_TYPE, d.get('simpleitem_type')),
                'characterAttachType': enum(E.CHAR_ATTACH_TYPE, d.get('character_attachment_type')),
                'validArmor': names(d.get('valid_armor_list'))}
    if typ == 'kActiveItem':
        return {'activeItemType': enum(E.ACTIVE_ITEM_TYPE, d.get('activeitem_type')),
                'maxUses': number(d.get('max_uses')), 'cooldownTime': number(d.get('cooldown_time'))}
    if typ == 'kPassiveItem':
        return {'passiveItemType': enum(E.PASSIVE_ITEM_TYPE, d.get('passiveitem_type'))}
    if typ == 'kArmorItem':
        return {'armorType': number(d.get('armor_type'))}
    if typ == 'kUniformItem':
        return {'armorDependency': d.get('armor_dependency') or None,
                'streamedCharacterClass': d.get('streamed_character_class_id') or None}
    return {}


def kit_slots(scripts):
    """Item name -> the ItemSlots it occupies in character_class.zpr's default loadouts."""
    out = {}
    classes = parse(open(os.path.join(scripts, 'character_class.zpr'), encoding='latin1').read())
    for c in classes['CharacterClassTable']['Classes'].values():
        for kit in c['CharacterClassInfo'].get('InventoryList', []):
            for key, name in kit.items():
                if name and key in SLOTS:
                    out.setdefault(name, set()).add(SLOTS[key])
    return {k: sorted(v) for k, v in out.items()}


def extract(scripts):
    ids = item_ids(os.path.join(scripts, 'item_list.zpr'))
    kits = kit_slots(scripts)
    lists = parse(open(os.path.join(scripts, 'item_list.zpr'), encoding='latin1').read())['ItemList']['factionItemLists']
    defs = definitions(scripts)
    items, missing = [], []
    for j, lkey in enumerate(sorted(lists, key=lambda k: int(re.sub(r'\D', '', k)))):
        for k, ikey in enumerate(sorted(lists[lkey]['items'], key=lambda k: int(re.sub(r'\D', '', k)))):
            e = lists[lkey]['items'][ikey]
            if not isinstance(e, dict) or 'id' not in e:
                continue  # commented-out placeholder: keeps its index, no item
            name = e['id']
            iid = ((j << 10) | k) + (50 if j else 0)
            if ids.get(name) != iid:
                continue  # listed again in a later list: the first list's id is the item's
            typ, f, d = defs.get(name, (e.get('item_type'), None, {}))
            if f is None:
                missing.append(name)
            slot = armory_slot(typ, d) if f else None
            items.append({
                'id': iid, 'bit': iid & 0x3ff, 'name': name, 'list': j, 'index': k,
                'itemType': E.ITEM_TYPE.get(typ), 'listedType': E.ITEM_TYPE.get(e.get('item_type')),
                'faction': pmc(d.get('faction')), 'vehicleFaction': d.get('faction') in E.FACTION_VEHICLES or None,
                'displayName': d.get('item_name') or None, 'description': d.get('desc') or None,
                'definedIn': f, 'armorySlot': slot, 'itemSlots': ARMORY_TO_ITEM_SLOTS.get(slot, []),
                'defaultKitSlots': kits.get(name, []),
                'details': details(typ, d) if f else {},
            })
    by_name = {i['name']: i['id'] for i in items}
    armory = []
    for _, a in sorted(parse(open(os.path.join(scripts, 'armory.zpr'), encoding='latin1').read())
                       ['ArmoryDataTable']['faction_class_list'].items(), key=lambda kv: int(re.sub(r'\D', '', kv[0]))):
        armory.append({'faction': E.FACTION[a['faction']], 'class': E.CHARACTER_CLASS[a['char_class']],
                       'equipment': [armory_entry(x, by_name) for x in a['equipment_list']]})
    ent = parse(open(os.path.join(scripts, 'entitled_gear.zpr'), encoding='latin1').read())['EntitledGearTable']
    entitled = {region: [{'access': p.get('Access'), 'entitlementId': p.get('EntitlementId'),
                          'items': [by_name.get(n) for n in p.get('ItemIds', [])], 'names': p.get('ItemIds', [])}
                         for p in prods] for region, prods in ent.items() if isinstance(prods, list)}
    if missing:
        sys.stderr.write(f'{len(missing)} items listed but not defined in any equipment table '
                         f'(definedIn null), e.g. {", ".join(missing[:4])}\n')
    return {
        'source': 'run/mag/ps3/scripts/item_list.zpr, weapons.lua, attachments.lua, simple_items.lua, '
                  'active_items.lua, passive_items.lua, armor_items.lua, uniform_items.lua, armory.zpr, '
                  'entitled_gear.zpr (game.psarc.sdat), by mag/items.py',
        'notes': [
            'id: client item id (0x4b9944, unmasked); bit: its AvailableItems bit (id & 0x3ff).',
            'armorySlot: the client item-to-armory-slot function 0x4b9e38 [C]; itemSlots: ItemSlot values '
            'by slot name [guess].',
            'defaultKitSlots: ItemSlots the item fills in character_class.zpr default loadouts (covers the '
            'fixed slots the armory does not place: Swipe, PDA, C4, Satchel, Parachute).',
            'itemType is the type of the table that defines the item; listedType the item_list.zpr '
            'item_type (they differ for the underbarrel grenade launchers, defined as weapons but listed '
            'as attachments). definedIn null: listed in item_list.zpr but defined nowhere (cut uniforms).',
        ],
        'enums': {k: {str(v): n for n, v in getattr(E, k).items()} for k in
                  ('ITEM_TYPE', 'ITEM_SLOT', 'WEAPON_CATEGORY', 'CHAR_ATTACH_TYPE', 'SELECTION_MENU_SLOT',
                   'ATTACH_TYPE', 'SIMPLE_ITEM_TYPE', 'ACTIVE_ITEM_TYPE', 'PASSIVE_ITEM_TYPE', 'FACTION',
                   'CHARACTER_CLASS')},
        'armorySlots': ['PrimaryWeapon', 'Sidearm', 'Heavy', 'Gear', 'ApparelHead', 'ApparelFace', 'Uniform',
                        'Armor', 'Sight', 'Magazine', 'Firepoint', 'Underbarrel'],
        'items': items,
        'armory': armory,
        'entitledGear': entitled,
    }


def main():
    text = json.dumps(extract(sys.argv[1]), indent=1) + '\n'
    if len(sys.argv) > 2:
        open(sys.argv[2], 'w').write(text)
    else:
        sys.stdout.write(text)


if __name__ == '__main__':
    main()
