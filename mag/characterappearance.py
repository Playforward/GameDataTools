#!/usr/bin/env python3
"""Extracts what a MAG soldier can look like: heads, armor, uniforms, apparel.

    characterappearance.py <scripts dir> [out.json]

<scripts dir> is run/mag/ps3/scripts from game.psarc.sdat. Reads
character_heads.zpr (the heads a character record's headID chooses from),
armor_items.lua, uniform_items.lua, simple_items.lua (head and face
apparel, with the armor each fits), streamed_character_class.zpr and
item_list.zpr (item ids, as in items.py).

headID indexes CharacterHeadDataList [guess: the creation screen's head
count comes from Cmd_SurfaceGetNumHeads, 0x57b89c, not read]. There is no
voice table on the disc: the voiceID's range lives in the client or its UI
(open question). Skin tones are the client's (kSkinTone*, magenums.py).
"""
import json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from zpr import load, ordered, number  # noqa: E402
from characterclasses import item_ids  # noqa: E402
import magenums as E  # noqa: E402


def faction(name):
    return E.FACTION.get(name)  # None for FactionTypeAll


def extract(scripts):
    p = lambda f: load(os.path.join(scripts, f))
    ids = item_ids(os.path.join(scripts, 'item_list.zpr'))
    heads = p('character_heads.zpr')['CharacterHeadDataTable']
    armor = [e['ArmorItemData'] for e in ordered(p('armor_items.lua')['ArmorItemDataTable']['ArmorItemDataList'])]
    uniforms = [e['UniformItemData'] for e in
                ordered(p('uniform_items.lua')['UniformItemDataTable']['UniformItemDataList'])]
    simple = [e['SimpleItemData'] for e in ordered(p('simple_items.lua')['SimpleItemDataTable']['SimpleItemDataList'])]
    streamed = [e['StreamedCharacterClassInfo'] for e in
                ordered(p('streamed_character_class.zpr')['StreamedCharacterClassTable']['StreamedClasses'])]
    slot = {'kCharAttachTypeApparelHead': E.ITEM_SLOT['kItemSlotApparelHead'],
            'kCharAttachTypeApparelFace': E.ITEM_SLOT['kItemSlotApparelFace']}
    return {
        'source': 'run/mag/ps3/scripts/character_heads.zpr, armor_items.lua, uniform_items.lua, simple_items.lua, '
                  'streamed_character_class.zpr, item_list.zpr (game.psarc.sdat), by mag/characterappearance.py',
        'notes': [
            'heads[i] is head i [guess: headID indexes this list]; voices have no table on the disc.',
            'item: client item id (items.py); null when the item is not in item_list.zpr.',
            'uniforms and apparel name the armor they fit (armorDependency / validArmor).',
        ],
        'enums': {'SKIN_TONE': {str(v): n for n, v in E.SKIN_TONE.items()},
                  'FACTION': {str(v): n for n, v in E.FACTION.items()}},
        'heads': [{'index': i, 'modelIndex': number(h['CharacterHeadData']['head_model_index']),
                   'skinTone': E.SKIN_TONE[h['CharacterHeadData']['skin_tone']]}
                  for i, h in enumerate(ordered(heads['CharacterHeadDataList']))],
        'armor': [{'item': ids.get(a['id']), 'name': a['id'], 'faction': faction(a['faction']),
                   'armorType': number(a['armor_type']), 'displayName': a.get('item_name') or None}
                  for a in armor],
        'uniforms': [{'item': ids.get(u['id']), 'name': u['id'], 'faction': faction(u['faction']),
                      'armorDependency': u.get('armor_dependency') or None,
                      'streamedCharacterClass': u.get('streamed_character_class_id') or None,
                      'displayName': u.get('item_name') or None} for u in uniforms],
        'apparel': [{'item': ids.get(s['id']), 'name': s['id'], 'faction': faction(s['faction']),
                     'itemSlot': slot.get(s.get('character_attachment_type')),
                     'validArmor': [x['name'] for x in ordered(s.get('valid_armor_list') or [])],
                     'displayName': s.get('item_name') or None}
                    for s in simple if s.get('simpleitem_type') == 'kSimpleItemApparel'],
        'streamedCharacterClasses': [s['Id'] for s in streamed],
    }


def main():
    text = json.dumps(extract(sys.argv[1]), indent=1) + '\n'
    if len(sys.argv) > 2:
        open(sys.argv[2], 'w').write(text)
    else:
        sys.stdout.write(text)


if __name__ == '__main__':
    main()
