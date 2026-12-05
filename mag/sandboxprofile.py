#!/usr/bin/env python3
"""Writes BotBrain's sandbox profile for MAG (2.12) from the game's own scripts.

    sandboxprofile.py <scripts dir> <mag-items.json> <mag-ammo.json> <mag-game-types.json> <out.json>
                      [--mode Domination]

<scripts dir> is the 2.12 merged run/mag/ps3/scripts (game.psarc.sdat with tpps.psarc over it):
weapons.lua, attachments.lua, character.zpr, character_gameplay.zpr, damagemodel.lua, input_config.zpr,
camera/inputcurves/normal_x.zpr. The JSON files are the server plugin's Data/v212 tables
(items.py, ammo.py, the game types). Every number is read [data] or a guess [guess]; the
profile's "note" says which.

Run in the sandbox with:
    dotnet run --project BotBrain.Sandbox -c Release -- --map-file <mag map>.bbmap \
        --profile iteration/profiles/mag-domination.json --agents 24 --humans 0
"""
import json
import math
import re
import sys
from pathlib import Path

# The armory's weapon category to the brain's gun class, and the band the live MAG body
# declares for that class (Plugin.MagGameServer BotGear.Manifest) [guess there too].
CLASSES = {
    1: ('rifle', [5, 80]),     # kWepCategoryAssaultRifle
    6: ('lmg', [5, 80]),       # kWepCategoryMachineGun
    8: ('shotgun', [3, 20]),   # kWepCategoryShotgun
    10: ('sniper', [20, 150]),  # kWepCategorySniperRifle
    11: ('smg', [3, 40]),      # kWepCategorySubMachineGun (no live band; [guess])
}
FIRE = {'kAuto': ('auto', 0), 'kSemiAuto': ('semi', 0), 'kShotgun': ('semi', 0),
        'kTriple': ('burst', 3), 'kDual': ('burst', 2)}
# damagemodel.lua's armour types, in order (ArmorTypeInfo0..5; 6 is the pre-order copy of 3).
ARMOUR = ['light', 'light_improved', 'medium', 'medium_improved', 'heavy', 'heavy_improved']
REFERENCE_BODY = 'medium'


def kv(text, key):
    m = re.search(r'\b' + re.escape(key) + r'\s*=\s*"([^"]*)"', text)
    return m.group(1) if m else None


def num(text, key, default=None):
    v = kv(text, key)
    return float(v) if v not in (None, '') else default


def section(block, name):
    i = block.find(name + ' = {')
    return '' if i < 0 else block[i:block.find('}', i)]


def weapons_lua(path):
    """weapons.lua blocks by lower-cased id."""
    text = Path(path).read_text(encoding='latin-1')
    out = {}
    for block in text.split('WeaponData = {')[1:]:
        wid = kv(block, 'id')
        if wid:
            out.setdefault(wid.lower(), block)
    return out


def sight_scales(path):
    """attachments.lua: each sight's standing cone_width_rangeScale, by id."""
    out = {}
    for block in Path(path).read_text(encoding='latin-1').split('AttachmentData = {')[1:]:
        aid = kv(block, 'id')
        if aid and kv(block, 'attachment_type') == 'kAttachTypeSight':
            out[aid] = num(section(block, 'reticule_modifier_stand'), 'cone_width_rangeScale', 1.0)
    return out


def main():
    args = [a for a in sys.argv[1:]]
    mode = 'Domination'
    if '--mode' in args:
        i = args.index('--mode')
        mode = args[i + 1]
        del args[i:i + 2]
    if len(args) < 5:
        print(__doc__)
        return 2
    scripts, items_path, ammo_path, types_path, out = (Path(a) for a in args[:5])

    character = (scripts / 'character.zpr').read_text(encoding='latin-1')
    gameplay = (scripts / 'character_gameplay.zpr').read_text(encoding='latin-1')
    armour = (scripts / 'damagemodel.lua').read_text(encoding='latin-1')
    sticks = (scripts / 'input_config.zpr').read_text(encoding='latin-1')
    curve = (scripts / 'camera' / 'inputcurves' / 'normal_x.zpr').read_text(encoding='latin-1')
    items = json.load(open(items_path))
    hitscan = {a['id']: a for a in json.load(open(ammo_path))['hitscan']['ammo']}
    types = json.load(open(types_path))
    blocks = weapons_lua(scripts / 'weapons.lua')
    sights = sight_scales(scripts / 'attachments.lua')

    # Respawn waves: the mode's SpawnInterval (ms) on its first level, both teams [data].
    game_type = next((g for g in types['gameTypes'] if g['displayName'].lower() == mode.lower()), None)
    if game_type is None:
        raise SystemExit(f'no game type {mode}: ' + ', '.join(sorted({g["displayName"] for g in types["gameTypes"]})))
    rules = game_type['levels'][0]['rules']
    wave_s = max(rules['SpawnIntervalTeam0'], rules['SpawnIntervalTeam1']) / 1000.0

    regen_rate = num(gameplay, 'fHPRegenRateNormalPlayer', 0.0)

    # Bodies: one character (100 health, character_class.zpr) in six armours. Armour's coverage
    # read as the share of damage it stops, so the body's health is 100 / (1 - coverage) [guess];
    # its move_rate_modifier scales running [data].
    bodies = []
    infos = re.findall(r'ArmorTypeInfo\d+\s*=\s*\{\s*ArmorTypeInfo\s*=\s*\{(.*?)move_rate_modifier\s*=\s*"([^"]+)"', armour, re.S)
    for label, (body, rate) in zip(ARMOUR, infos):
        cover = [float(x) for x in re.findall(r'"([0-9.]+)",\s*--coverage', body)]
        c = cover[1] if len(cover) > 1 else 0.0  # torso
        bodies.append({'label': label, 'health': round(100.0 / (1.0 - c), 1), 'speed': float(rate), 'share': 1})
    reference = next(b['speed'] for b in bodies if b['label'] == REFERENCE_BODY)
    for b in bodies:
        b['speed'] = round(b['speed'] / reference, 3)

    # Guns: every PrimaryWeapon in the three factions' armories, a DLC re-issue counted once.
    by_id = {i['id']: i for i in items['items']}
    primary = items['armorySlots'].index('PrimaryWeapon')
    names = []
    for faction in items['armory']:
        for e in faction['equipment']:
            item = by_id[e['item']]
            if item['armorySlot'] == primary and not item['name'].endswith('_dlc') and item['name'] not in names:
                names.append(item['name'])
    guns, skipped = [], []
    by_name = {i['name']: i for i in items['items']}
    for name in names:
        item = by_name[name]
        details = item.get('details') or {}
        block = blocks.get(name.lower())
        ammo = hitscan.get(details.get('ammo'))
        cls = CLASSES.get(details.get('category'))
        if block is None or ammo is None or cls is None:
            skipped.append(name)
            continue
        fire, burst = FIRE.get(kv(block, 'initial_fire_mode') or 'kAuto', ('auto', 0))
        refire = num(block, 'refire_time', 0.1)
        damage = ammo['damage']
        pellets = 1
        if cls[0] == 'shotgun':
            pellets = int(ammo.get('shotgun_inner_fragments', 0) + ammo.get('shotgun_middle_fragments', 0)
                          + ammo.get('shotgun_outer_fragments', 0)) or 1
        stand = section(block, 'reticule_params_stand')
        lo, hi = (float(x) for x in (kv(stand, 'cone_width_range') or '1 2').split())
        aim = num(section(block, 'aim_camera_reticule_modifier'), 'cone_width_rangeScale', 1.0)
        aim *= sights.get(kv(block, 'required_sight_attachment') or '', 1.0)
        reload_s = num(block, 'reload_time', 2.5)
        mag = int(num(block, 'magazine_capacity', details.get('magazineCapacity', 30)))
        if num(block, 'bReloadOneRoundAtATime', 0) == 1:
            reload_s *= mag  # a shell at a time: an empty magazine's reload
        max_m = num(block, 'max_range', 300.0)
        guns.append({
            'label': name,
            'item': {
                'id': item['id'], 'class': cls[0], 'fire': fire,
                'mag': mag,
                'reload_s': round(reload_s, 2),
                # A burst gun's refire is between its rounds; a burst a trigger pull [guess: the gap between
                # bursts is not read, so a burst gun's average is its refire rate spread over burst + 1 gaps].
                'rounds_per_s': round(1.0 / refire * (burst / (burst + 1) if burst else 1.0), 2),
                'range_m': [cls[1][0], min(cls[1][1], num(block, 'effective_range', cls[1][1]))],
            },
            'damage': round(damage['character'] * (1 - damage.get('characterARedux', 0)), 2),
            'head': 1.0,
            'pellets': pellets,
            'full_damage_m': max_m,
            'half_damage_m': max_m,
            'max_m': max_m,
            'cone_deg': [round(lo * aim, 3), round(hi * aim, 3)],
            'burst': burst,
            'reserve_mags': max(0, int(details.get('initialMagazineCount', 5)) - 1),
            'share': 1,
        })

    rate = num(character, 'fRotationRate', 3.0)
    pitch = num(character, 'fPitchRate', 2.5)
    profile = {
        'game': 'mag',
        'note': (
            f'MAG 2.12, {mode}, from the game scripts (GameDataTools mag/sandboxprofile.py). '
            '[data]: run, sprint and crouch speed (character.zpr fFwdMoveRate, fFwMoveRate_Sprint, fFwdMoveRate_Crouched, m/s); '
            'turn and pitch rates (character.zpr fRotationRate, fPitchRate) and the stick dead zone (input_config.zpr StickTuning) '
            'and curve power (camera/inputcurves/normal_x.zpr base_speedCurvePower, the standing camera\'s stick curve); no health regeneration (character_gameplay.zpr '
            f'fHPRegenRateNormalPlayer {regen_rate:g}); the respawn wave ({wave_s:g} s, the mode\'s SpawnInterval); each armour\'s '
            'move_rate_modifier (damagemodel.lua) as the body speed, relative to medium armour; the guns: every PrimaryWeapon in '
            'the three armories (a _dlc re-issue once), class from the weapon category, damage = hitscanammo.lua character '
            'damage x (1 - characterARedux) (what our server applies), shotgun pellets (inner+middle+outer fragments), magazine, '
            'reload_time (x the magazine where bReloadOneRoundAtATime), refire_time, initial_fire_mode (kTriple a 3-round burst, '
            'kDual 2), max_range, standing cone_width_range, aim cone_width_rangeScale, the required sight\'s (attachments.lua) '
            'standing cone_width_rangeScale (iron sights 0.4, scopes 0.001), reserve = initial_magazine_count - 1. '
            '[guess]: the rates read as radians a second; the curve power as the stick\'s exponent (MAG\'s stick also ramps its '
            'speed up and boosts a full-stick turn-around, base_speedMax/turnAround_*, not modelled); respawn_s = half a wave (the mean wait; waves are not modelled); '
            'body health = 100 / (1 - the armour\'s torso coverage), reading coverage as the share of damage it stops; '
            'the head multiplier 1 (no head zone is in the data, and our server applies none); no damage falloff to max_range '
            '(none is in the data or applied by our server; effective_range only caps range_m); range_m bands as the live MAG '
            'body declares them (SMG 3-40 m its own guess); a burst gun\'s rounds a second; the cone read as full width in '
            'degrees, and the aimed cone as the weapon\'s cone x its aim scale x its sight\'s scale (how the client combines them is '
            'not read; the live MAG body does the same since 2026-12-04); equal shares for bodies and guns (armory levels and players\' picks not weighed); one gun '
            'a life: no sidearm, gear, vehicles, leaders or incapacitation (fIncapacitatedTime 30 s).'),
        'look': {
            'max_turn_deg_s': round(math.degrees(rate), 1),
            'max_pitch_deg_s': round(math.degrees(pitch), 1),
            'deadzone': num(section(sticks, 'StickTuning'), 'DeadzoneMin', 0.1),
            'curve_exponent': num(curve, 'base_speedCurvePower'),
        },
        'move': {
            'walk_ms': num(character, 'fFwdMoveRate', 4.5),
            'sprint_ms': num(character, 'fFwMoveRate_Sprint', 6.0),
            'crouch_ms': num(character, 'fFwdMoveRate_Crouched', 2.7),
        },
        'respawn_s': round(wave_s / 2, 1),
        'regen': None if not regen_rate else {'delay_s': 0.0, 'per_s': regen_rate},
        'bodies': bodies,
        'guns': guns,
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(profile, indent=1) + '\n')
    print(f'{out}: {len(bodies)} bodies, {len(guns)} guns; skipped (no bullet, class or weapons.lua block): {skipped}',
          file=sys.stderr)
    return 0


if __name__ == '__main__':
    sys.exit(main())
