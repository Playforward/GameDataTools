#!/usr/bin/env python3
"""Extracts each gun's spread settings from MAG's weapons.lua, for the bot body.

    weaponspread.py <weapons.lua> <mag-items.json> <out.json> [<attachments.lua>]

Per weapon (keyed by the server item name, matched to weapons.lua's `id`
ignoring case): reticule_params_stand/crouch/prone SpreadFire, SpreadMove,
SpreadReturn, MoveSpreadReturn, cone_width_range (min max), and
aim_camera_reticule_modifier cone_width_rangeScale; fire_mode refire_time; and,
given attachments.lua, the required sight's reticule_modifier_stand
cone_width_rangeScale (sightConeScale: iron sights 0.4, scopes 0.001).

The field names are MAG's. How the client turns them into a bullet's
direction was NOT read from its code. The bot body reads them as [guess]:
a spread level 0..1 that each shot raises by SpreadFire, that falls by
SpreadReturn per second, and that moving holds up at SpreadMove (reached at
MoveSpreadReturn per second); the cone's full width is cone_width_range
min..max at that level, in degrees, times cone_width_rangeScale when aiming
down the sight and the sight's own cone_width_rangeScale (the two multiplied);
shots land anywhere in the cone, evenly.
"""
import json, re, sys

STANCES = ('stand', 'crouch', 'prone')

def section(block, name):
    i = block.find(name + ' = {')
    return '' if i < 0 else block[i:block.find('}', i)]

def field(text, key):
    m = re.search(r'\b' + key + r'\s*=\s*"([^"]*)"', text)
    return m.group(1) if m else None

def num(text, key, default=0.0):
    v = field(text, key)
    return float(v) if v not in (None, '') else default

def sight_scales(attachments):
    out = {}
    if attachments:
        for block in open(attachments, encoding='latin-1').read().split('AttachmentData = {')[1:]:
            aid = field(block, 'id')
            if aid and field(block, 'attachment_type') == 'kAttachTypeSight':
                out[aid] = num(section(block, 'reticule_modifier_stand'), 'cone_width_rangeScale', 1.0)
    return out

def main(weapons, items, out, attachments=None):
    text = open(weapons, encoding='latin-1').read()
    sights = sight_scales(attachments)
    names = {i['name'].lower(): i['name'] for i in json.load(open(items))['items']
             if i.get('definedIn') == 'weapons.lua'}
    result, unmatched = {}, []
    for block in text.split('WeaponData = {')[1:]:
        wid = field(block, 'id')
        if not wid:
            continue
        stand = section(block, 'reticule_params_stand')
        cone = (field(stand, 'cone_width_range') or '0 0').split()
        if float(cone[-1]) <= 0:
            continue  # rockets, grenades, knives: no cone
        name = names.get(wid.lower())
        if name is None:
            unmatched.append(wid)
            continue
        entry = {'item': field(block, 'item_name'),
                 'refireTime': num(section(block, 'fire_mode'), 'refire_time', 0.1),
                 'aimConeScale': num(section(block, 'aim_camera_reticule_modifier'), 'cone_width_rangeScale', 1.0)}
        if sights:
            entry['sightConeScale'] = sights.get(field(block, 'required_sight_attachment') or '', 1.0)
        for stance in STANCES:
            s = section(block, 'reticule_params_' + stance)
            lo, hi = (float(x) for x in (field(s, 'cone_width_range') or '0 0').split())
            entry[stance] = {'coneMin': lo, 'coneMax': hi,
                             'spreadFire': num(s, 'SpreadFire'), 'spreadMove': num(s, 'SpreadMove'),
                             'spreadReturn': num(s, 'SpreadReturn'), 'moveSpreadReturn': num(s, 'MoveSpreadReturn')}
        result.setdefault(name, entry)
    json.dump({'source': 'run/mag/ps3/scripts/weapons.lua, by mag/weaponspread.py',
               'notes': [l.strip() for l in __doc__.split('The field names')[1].splitlines() if l.strip()],
               'weapons': result}, open(out, 'w'), indent=1)
    print(f'{len(result)} weapons; weapons.lua ids with no server item: {unmatched}', file=sys.stderr)

if __name__ == '__main__':
    main(*sys.argv[1:5])
