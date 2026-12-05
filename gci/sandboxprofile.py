#!/usr/bin/env python3
"""Writes BotBrain's sandbox profile for Gotham City Impostors from the game's own database.

    sandboxprofile.py <Siren.gamedb> <out.json> [--mode TeamDeathMatch]

Needs no attribute-name list: the names it reads are looked up by their hash.

Use the title update's database (1.06). Every number is either read from the database [data] or a guess [guess];
the profile's "note" says which. The guesses are the ones the database cannot answer: rounds a second and reload
times are set by animations, not the database, and stick turn rates are not in it.
Run in the sandbox with:
    dotnet run --project BotBrain.Sandbox -c Release -- --map-file <gci map> --profile <out.json> --agents 12 --humans 0
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gamedb  # noqa: E402

# The guns a TDM player picks from as a primary (a secondary pistol is not modelled: one gun a life), with the
# brain's class for each, and the numbers the database has no field for [guess]: rounds a second (a burst gun's
# average), reload seconds.
GUNS = [
    # record          class      fire     rps   reload
    ('AssaultRifle',  'rifle',   'auto',  8.0,  2.2),
    ('RifleBurst',    'rifle',   'burst', 4.0,  2.4),
    ('SportRifle',    'rifle',   'semi',  3.0,  2.2),
    ('SMG',           'smg',     'auto',  11.0, 2.0),
    ('SMGCompact',    'smg',     'auto',  13.0, 1.8),
    ('ShotgunPump',   'shotgun', 'semi',  1.0,  3.0),
    ('ShotgunAuto',   'shotgun', 'auto',  3.0,  2.6),
    ('SniperSemiAuto', 'sniper', 'semi',  1.5,  2.6),
    ('HMG',           'lmg',     'auto',  8.0,  3.5),
    ('BBGun',         'lmg',     'auto',  12.0, 3.0),
]
# Body types players pick (Customization/BodyTypes), one each: the Tough body is the reference for the manifest's speed.
BODIES = ['BM_Mighty', 'BM_Burly', 'BM_Tough', 'BM_Nimble', 'BM_Speedy']
REFERENCE = 'BM_Tough'


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    mode = sys.argv[sys.argv.index('--mode') + 1] if '--mode' in sys.argv else 'TeamDeathMatch'
    db = gamedb.GameDb(sys.argv[1])

    def rec(path):
        cat, _, name = path.rpartition('/')
        for c in db.categories:
            if c['name'] == cat:
                for r in c['records']:
                    if r['name'] == name:
                        return db.expanded(r)
        raise KeyError(path)

    def tail(link):
        return link.rpartition('/')[2]

    player = rec('Server/Player/Player')
    movement = rec('Client/PlayerMovement/PlayerMovement')
    rules = rec(f'GameModes/{mode}')
    regen = rec('Server/Regeneration/Multiplayer')

    bodies = []
    rates = {}
    for b in BODIES:
        body = rec(f'Customization/BodyTypes/{b}')
        model = rec(body['Model'])
        rate = rec(model['Modifiers']).get('MovementRate', 0)
        rates[b] = rate
        bodies.append({'label': b, 'health': model['HitPoints'], 'rate': rate})
    ref = 1 + rates[REFERENCE] / 100
    run = player['RunSpeed'] / 100 * ref * rules['RunSpeed']['default']
    sprint_mult = movement['SprintMovementMultiplierMax']
    for b in bodies:
        b['speed'] = round((1 + b.pop('rate') / 100) / ref, 3)
        b['share'] = 1

    guns = []
    for i, (name, cls, fire, rps, reload_s) in enumerate(GUNS, start=1):
        w = rec(f'Arsenal/Weapons/Default/{name}')
        ammo = rec(f'Arsenal/Ammo/Default/{tail(w["AmmoName"])}')
        mode_rec = rec(w['FireModes'])
        acc = rec(w['WeaponAccuracy'])
        head = [m['DamageFactor'] for m in (ammo.get('NodeDamageModifiers') or [])
                if isinstance(m, dict) and 'Head' in str(m.get('NodeHit'))]
        base = acc.get('ShotPerturbBaseAngles') or [0.0, 0.0]
        aimed = (acc.get('Aiming') or {}).get('ShotPerturbAnglesMult') or [1.0, 1.0]
        full_m = w['EffectiveVectorRange'] / 100
        half_m = w['VectorHalfDamageDist'] / 100
        max_m = min(150.0, max(full_m + 3 * half_m, 10.0))
        burst = mode_rec.get('BurstSize', 0)
        guns.append({
            'label': name,
            'item': {'id': i, 'class': cls, 'fire': fire, 'mag': w['ShotsPerClip'], 'reload_s': reload_s,
                     'rounds_per_s': rps,
                     'range_m': [0 if cls in ('shotgun', 'smg') else 5, round(min(full_m + half_m, max_m), 1)]},
            'damage': ammo['InstDamage'], 'head': head[0] if head else 1.0, 'pellets': w['VectorsPerRound'],
            'full_damage_m': full_m, 'half_damage_m': half_m, 'max_m': max_m,
            'cone_deg': [round(base[0] * aimed[0], 3), round(base[1] * aimed[1], 3)],
            'burst': burst if burst > 1 else 0, 'reserve_mags': 4, 'share': 1,
        })

    profile = {
        'game': 'gci',
        'note': (
            f"Gotham City Impostors 1.06, mode {mode}, from Siren.gamedb (GameDataTools gci/sandboxprofile.py). "
            "[data]: run speed Server/Player RunSpeed (cm/s) x the mode's RunSpeed default; sprint x "
            "PlayerMovement SprintMovementMultiplierMax; crouch from CrawlSpeed; each body's health "
            "(Character/Models HitPoints); respawn = the mode's RespawnWaitTime default (respawn waves not modelled); "
            "regen delay; guns' damage (Ammo InstDamage), head multiplier (NodeDamageModifiers), pellets (VectorsPerRound), "
            "magazine (ShotsPerClip), burst (FireModes BurstSize), full-damage and half-damage distances "
            "(EffectiveVectorRange, VectorHalfDamageDist), cone (WeaponAccuracy ShotPerturbBaseAngles x Aiming "
            "ShotPerturbAnglesMult). "
            "[guess]: bodies' speed = 1 + Character/Modifiers MovementRate percent, relative to the Tough body "
            "(how the game applies MovementRate is not read); regen per_s = Server/Regeneration/Multiplayer "
            "BaseRegeneration read as health a second (unit not known); the damage curve between the two distances "
            "(the sandbox halves damage every half-damage distance past full, never under a quarter); the cone read as "
            "full width in degrees; rounds a second and reload seconds (set by animations); look (the sandbox's); "
            "reserve magazines; a 150 m reach cap; one gun a life, no pistol, gadgets or melee."),
        'look': {'max_turn_deg_s': 220, 'max_pitch_deg_s': 140, 'deadzone': 0.1, 'curve_exponent': 2},
        'move': {'walk_ms': round(run, 3), 'sprint_ms': round(run * sprint_mult, 3),
                 'crouch_ms': round(player['CrawlSpeed'] / 100 * ref, 3)},
        'respawn_s': float(rules['RespawnWaitTime']['default']),
        'regen': {'delay_s': regen['Delay'], 'per_s': regen['BaseRegeneration']},
        'bodies': bodies,
        'guns': guns,
    }
    Path(sys.argv[2]).write_text(json.dumps(profile, indent=1))
    print(f"{sys.argv[2]}: run {profile['move']['walk_ms']} m/s, sprint {profile['move']['sprint_ms']} m/s, "
          f"respawn {profile['respawn_s']} s, {len(bodies)} bodies, {len(guns)} guns")
    return 0


if __name__ == '__main__':
    sys.exit(main())
