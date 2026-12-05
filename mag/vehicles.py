#!/usr/bin/env python3
"""Extracts MAG's vehicle types: per PMC model, seats, turrets and damage.

    vehicles.py <scripts dir> [out.json]

<scripts dir> is run/mag/ps3/scripts from game.psarc.sdat. vehicles.zpr
lists vehicle types (APC, Truck, Helo, LALO, DefensiveEmplacement, Escort,
test types) with one entry per PMC (Faction_Green/Black/Red), each naming a
properties file under vehicle/ (GroundVehicleProperties,
HeloVehicleProperties, FixedWingVehicleProperties or
DefensiveEmplacementProperties).

A level spawn point with user class Vehicle (or a bunker spawn point) names
its vehicle type by token: "type" here is that name and "token" its hash
(crc32 of the lowercased name, as in clv.py), so mag-level-objects.json's
spawnPoints[].vehicleType joins on either. The PMC's entry is the one for
the team that owns the spawn point.

Bunkers are DefensiveEmplacement vehicles (IsSpawningVehicle: soldiers
spawn in them), spawned at FieldHospital-type spawn points.
"""
import json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from zpr import load, ordered, numbers  # noqa: E402
from clv import token  # noqa: E402
import magenums as E  # noqa: E402

DAMAGE_KEYS = ['ArmorType', 'MaxHitpoints', 'DestroyDamageValue', 'DestroyDamageFullRadius', 'DestroyDamageHalfRadius',
               'DamageCriticalHealthLossRate', 'CanBeRepairedFromDestroyed', 'RepairedHealthPct',
               'TimeToRepairInSeconds']
TURRET_KEYS = re.compile(r'Weapon\d|ShotsToOverheat|TimeToCool|OverheatTime|ChargesToScramble|TimeToUnscramble|'
                         r'ScrambleTime|YawLimits|PitchLimits|IsRemote\w*|TurretType\w*')


def props(path):
    d = load(path)
    kind = next(iter(d))
    p = d[kind]
    seats = p.get('Seats') or {}
    turrets = (p.get('Turrets') or {}).get('TurretProps') or {}
    dmg = p.get('DamageProperties') or {}
    dismounts = (p.get('DisMountPoints') or {}).get('DisMountPointPropertiesList') or {}
    return {
        'kind': kind,
        'isSpawningVehicle': numbers(p.get('IsSpawningVehicle', 'false')),
        'placementYOffset': numbers(p.get('Placement_Y_Offset')),
        'maxOccupancy': numbers(seats.get('MaxOccupancy')),
        'seats': [numbers({k: v for k, v in s['SeatProperties'].items() if k != 'occupantIsVisible'})
                  for s in ordered(seats.get('SeatPropertiesList') or [])],
        'turrets': [numbers({k: v for k, v in t['TurretProperties'].items() if TURRET_KEYS.fullmatch(k)})
                    for t in ordered(turrets)],
        'dismountPoints': [[float(v) for v in d['DisMountPointProperties']['PositionOffset'].split()]
                           for d in ordered(dismounts)],
        'damage': numbers({k: dmg[k] for k in DAMAGE_KEYS if k in dmg}),
        'smokeScreenCoolDownSeconds': numbers(p.get('SmokeScreenCoolDownSeconds')),
    }


def extract(scripts):
    table = load(os.path.join(scripts, 'vehicles.zpr'))['VehicleTable']['Vehicle_Types']
    armor = load(os.path.join(scripts, 'vehicle_damagemodel.lua'))['ArmorTypeInfoList']['ArmorTypes']
    types = []
    for t in ordered(table):
        t = t['VehicleTypeData']
        factions = {}
        for key, v in t.items():
            if not key.startswith('Faction_'):
                continue
            f = E.FACTION['FactionType' + key[len('Faction_'):]]
            out = []
            for vd in ordered(v.get('Vehicle_Data') or []):
                vd = vd['VehicleData']
                pf = os.path.join(scripts, 'vehicle', vd['PropertiesFileName'])
                out.append(dict({'zrb': vd.get('ZRBFileName'), 'class': vd.get('Class'), 'name': vd.get('Name'),
                                 'description': vd.get('Description'), 'hudType': vd.get('HudType'),
                                 'modifierLevel': numbers(vd.get('ModifierLevel')),
                                 'propertiesFile': 'vehicle/' + vd['PropertiesFileName']},
                                **(props(pf) if os.path.exists(pf) else {'missing': True})))
            factions[str(f)] = out
        types.append({'type': t['Type'], 'token': '#%08x' % token(t['Type']), 'factions': factions})
    return {
        'source': 'run/mag/ps3/scripts/vehicles.zpr and vehicle/*.zpr (game.psarc.sdat), by mag/vehicles.py',
        'notes': [
            'factions: by FactionType value; each a list (the first entry is the one in use; commented-out '
            'alternatives are not in the file).',
            'token: hash of the type name, as spawn points carry it ([C] crc32 lowercase, 0x23c46c).',
            'Weapons named in turrets are weapons.lua ids (see mag-items.json; vehicle weapons are not in '
            'item_list.zpr).',
        ],
        'armorTypes': [{'rating': float(a['rating']), 'prevention': float(a['prevention']),
                        'coverage': [float(c) for c in a['m_coverage']]}
                       for a in (e['ArmorTypeInfo'] for e in ordered(armor))],
        'types': types,
    }


def main():
    text = json.dumps(extract(sys.argv[1]), indent=1) + '\n'
    if len(sys.argv) > 2:
        open(sys.argv[2], 'w').write(text)
    else:
        sys.stdout.write(text)


if __name__ == '__main__':
    main()
