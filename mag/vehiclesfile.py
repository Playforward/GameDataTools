#!/usr/bin/env python3
"""Writes a BotBrain sandbox vehicles file (SandboxVehicles.cs) for one MAG level.

    vehiclesfile.py <Plugin.MagGameServer Data dir> <level> <out.json> [--bunker X,Y,TEAM[,YAWDEG]]... [--bunker-near OBJ,TEAM[,OFFSET]]...

From the level's spawn points (mag-spawn-points.json: every point naming a
vehicle type) and the build's vehicle, item, weapon-spread and ammo tables
(v212/). Positions go to the brain's space (x, z on the ground, y up, as
the MAG body's BotMath.ToBrain), raised by the model's Placement_Y_Offset;
a point's yaw a (degrees, MAG's: 0 facing +Z, growing toward +X) is the
brain's pi/2 - a.

The vocabulary is the one the MAG body puts in its manifest
(BotGame.VehicleManifest), so the sandbox and the live game agree:
- seats: VehicleOperatorSeat -> driver/drive, TurretOperatorSeat ->
  gunner/turret, PassengerSeat -> passenger/ride (SeatCount repeats it).
  A turret seat whose gun has yaw limits (the APC's side gunports) gets no
  gun: which way a gunport faces is in the model, which isn't read.
- guns: Weapon1 only (the bunker's rocket waits for vehicles as targets).
  YawLimits "0 0" is read as all the way round [guess]. PitchLimits are
  MAG's, radians, with negative read as up [guess: an APC main gun 57 deg
  down is implausible, 57 deg up is not], so the brain's [lo, hi] is
  [-hi, -lo] in degrees.
- items: ids from 200 up; rounds per second from the refire time, range
  0..300 m (weapons.lua max_range 300 [data]); infinite_ammo is true for
  every turret weapon [data: weapons.lua], so the agent record carries
  "unlimited" rounds. A gun whose bullet's vehicle damage passes the
  lightest armour's rating (mag-vehicles.json armorTypes) lists "vehicle"
  in its targets (the APC main guns, 108-120 [data]; not the side guns, 35),
  as the MAG body's manifest does.

Vehicle damage, for the sandbox only (2026-12-01, bots fighting over
vehicles): each class's armour (armor_sim: rating, prevention, coverage of
its ArmorType [data]; damage up to the rating is stopped by the prevention
share, above it the coverage share is, as VehicleArmor.Reduce), each gun's
bullet vehicle damage (guns_sim vehicle_damage [data]), and the vehicle
damage of the gear's blasts by the MAG body's item ids (blast_vehicle_sim:
frag 450, dumb rocket 1100, guided rocket 1300, anti-tank mine 1500 [data,
mag-ammo.json]). An APC (ArmorType 5: rating 65, coverage 0.95) so takes 55
of its 200 from a rocket and 5.4-6 from a main-gun round.

--bunker adds a defensive emplacement of the team's PMC at a brain-space
point that the level does not have one at; --bunker-near puts one beside an
objective of the objectives file, OFFSET metres (default 10) toward the
other side's nearest spawn, on the floor the sandbox finds there. Both are
synthetic placements, noted as such in the file, for measuring bunkers on a
level whose real bunkers have no bot map yet.
"""
import json, os, sys

REACH = {'VehicleClass_DefensiveEmplacement': 8.0, 'VehicleClass_Wheeled': 4.5}   # [guess] metres from the centre
EYE = {'VehicleClass_DefensiveEmplacement': 2.5, 'VehicleClass_Wheeled': 2.6}     # [guess] the gun's eye above the position
CLASS = {'VehicleClass_DefensiveEmplacement': 'emplacement', 'VehicleClass_Wheeled': 'wheeled', 'VehicleClass_Helo': 'air'}
SPAWN_SHARE = 0.15  # [guess] the share of a team's respawns that go into a bunker it has

# Driving (2026-11-30, BotBrain V2), the same numbers as the MAG body's BotDrive.Handling:
# - APCs: cruise 15 m/s, tightest turn 8 m, 50 deg/s, measured from the owner's own APC
#   driving in three live recordings (2026-11-29/30: speed p90 13.5-15.2 m/s, turn radius
#   p10 7.0-7.9 m, yaw rate p90 47-51 deg/s). Reverse 5, accel 3, brake 6 m/s/s [guess].
# - trucks and transports: Transmission_TopSpeed 40 against the APCs' 30 in their .zpr, so
#   20 m/s; MaxSteeringAngle 35 against 25-30, so 6 m [guess: scaled from the APC].
# - hull: WheelPhantomRadiusDimensions "x y z" in the .zpr read as half width and half
#   length [guess] (Stryker 1.5 / 3.15: a 3.0 x 6.3 m hull; the real one is 2.7 x 7.0).
#   Every ground vehicle's box (2026-12-05), plus BODY_OVERHANG of length: a real Stryker is
#   7.0 m against its 6.3 m box, an HMMWV 4.9 against 4.2 [guess: the same for all].
HULL = {'vehicle/stryker.zpr': (3.0, 6.3), 'vehicle/mrav.zpr': (3.3, 6.8), 'vehicle/btr_80.zpr': (3.0, 7.0),
        'vehicle/m1114_hmmwv_hmg.zpr': (2.7, 4.2), 'vehicle/fennek_hmg.zpr': (2.9, 5.4), 'vehicle/panhard_vbr_hmg.zpr': (2.5, 5.26),
        'vehicle/cougar_hmg.zpr': (2.6, 9.6), 'vehicle/bushmaster_hmg.zpr': (2.7, 6.2), 'vehicle/maultier_hmg.zpr': (2.6, 6.8)}  # cougar: the transport, its objective shape 10.3 m long with the overhang
BODY_OVERHANG = 0.7
def drive_of(type_name, model):
    apc = type_name.lower() == 'apc'
    w, l = HULL.get(model.get('propertiesFile'), (3.0, 6.5) if apc else (2.6, 5.4))
    l = round(l + BODY_OVERHANG, 2)
    return {'top_speed_ms': 15.0 if apc else 20.0, 'reverse_speed_ms': 5.0, 'accel_ms2': 3.0 if apc else 4.0, 'brake_ms2': 6.0,
            'turn_radius_m': 8.0 if apc else 6.0, 'max_yaw_deg_s': 50.0 if apc else 60.0, 'length_m': l, 'width_m': w}
ITEM_BASE = 200


def main(argv):
    if len(argv) < 4:
        print(__doc__)
        return 2
    data, level, out = argv[1], argv[2], argv[3]
    bunkers, near = [], []
    i = 4
    while i < len(argv):
        if argv[i] == '--bunker':
            bunkers.append([float(v) for v in argv[i + 1].split(',')])
            i += 2
        elif argv[i] == '--bunker-near':
            near.append([float(v) for v in argv[i + 1].split(',')])
            i += 2
        else:
            print('unknown option', argv[i])
            return 2
    load = lambda name: json.load(open(os.path.join(data, name)))
    vehicles = load('v212/mag-vehicles.json')
    items = {it['name']: it for it in load('v212/mag-items.json')['items']}
    spread = load('v212/mag-weapon-spread.json')['weapons']
    ammo = load('v212/mag-ammo.json')
    hitscan = {a['id']: a for a in ammo['hitscan']['ammo']}
    points = load('mag-spawn-points.json')[level]
    types = {t['type'].lower(): t for t in vehicles['types']}
    # Valor, Raven, SVER by team, as the level's PMCs (team 0 attacks with one PMC; the MAG body's factionOf decides live).
    faction_of = {0: 0, 1: 1, 2: 2}

    classes, class_of, item_ids, out_items, guns_sim, placed = [], {}, {}, [], {}, []
    armor_types = vehicles['armorTypes']
    lightest_armor = min(a['rating'] for a in armor_types)
    armor_sim = {}
    projectile = {a['id']: a for a in ammo['projectile']['ammo']}
    def vehicle_blast(item_name):
        a = projectile.get(((items.get(item_name) or {}).get('details') or {}).get('ammo'), {})
        return (a.get('damage') or {}).get('vehicle', 0)
    # The MAG body's gear ids (BotGear: Frag 12, Rocket 15, GuidedRocket 16, AntiTankMine 20).
    blast_vehicle_sim = {'12': vehicle_blast('grenade_frag_green'), '15': vehicle_blast('smaw_dumb'),
                         '16': vehicle_blast('smaw'), '20': vehicle_blast('anti_tank_mine_green')}

    def item_id(name):
        if name in item_ids:
            return item_ids[name]
        n = ITEM_BASE + len(item_ids)
        item_ids[name] = n
        sp = spread.get(name, {})
        refire = sp.get('refireTime', 0.1)
        out_items.append({'id': n, 'class': 'lmg', 'fire': 'auto', 'mag': 250, 'rounds_per_s': round(1 / refire, 2), 'range_m': [0, 300]})
        bullet = hitscan.get(((items.get(name) or {}).get('details') or {}).get('ammo'), {})
        stand = sp.get('stand', {})
        vehicle_damage = (bullet.get('damage') or {}).get('vehicle', 0)
        if vehicle_damage > lightest_armor:
            out_items[-1]['targets'] = ['person', 'vehicle']
        guns_sim[str(n)] = {'damage': (bullet.get('damage') or {}).get('character', 30), 'vehicle_damage': vehicle_damage, 'refire_s': refire,
                            'cone_min': stand.get('coneMin', 0.5), 'cone_max': stand.get('coneMax', 1.0),
                            'per_shot': stand.get('spreadFire', 0.1), 'recover': stand.get('spreadReturn', 4.0),
                            'aim_scale': sp.get('aimConeScale', 1.0), 'name': name}
        return n

    def class_for(type_name, faction):
        key = (type_name.lower(), faction)
        if key in class_of:
            return class_of[key]
        t = types.get(type_name.lower())
        if t is None or str(faction) not in t['factions']:
            return None
        m = t['factions'][str(faction)][0]
        if m.get('class') not in CLASS or m.get('class') == 'VehicleClass_Helo':
            return None  # helicopters aren't made by the server
        guns, gun_of = [], {}
        seats = []
        for s in m.get('seats') or []:
            kind = s.get('SeatType')
            count = s.get('SeatCount') or 1
            if kind == 'VehicleOperatorSeat':
                seats.append({'role': 'driver', 'mode': 'drive', 'count': count})
            elif kind == 'PassengerSeat':
                seats.append({'role': 'passenger', 'mode': 'ride', 'count': count})
            elif kind in ('TurretOperatorSeat', 'VehicleAndTurretOperatorSeat'):
                props = (m.get('turrets') or [])[s.get('TurretIndex', 0)]
                yaw = [float(v) for v in props.get('YawLimits', '0 0').split()]
                gun = None
                if yaw == [0.0, 0.0]:
                    ti = s.get('TurretIndex', 0)
                    if ti not in gun_of:
                        pitch = [float(v) for v in props.get('PitchLimits', '-1 1').split()]
                        gun_of[ti] = len(guns)
                        guns.append({'items': [item_id(props['Weapon1'])], 'yaw_deg': None,
                                     'pitch_deg': [round(-pitch[1] * 57.29578, 1), round(-pitch[0] * 57.29578, 1)],
                                     'shots_to_overheat': props.get('ShotsToOverheat', 0), 'cool_s': props.get('TimeToCool', 0),
                                     'overheat_s': props.get('OverheatTime', 0)})
                    gun = gun_of[ti]
                seats.append({'role': 'gunner', 'mode': 'turret', 'gun': gun, 'count': count})
        cid = len(classes)
        moves = m['class'] != 'VehicleClass_DefensiveEmplacement'
        entry = {'id': cid, 'class': CLASS[m['class']], 'moves': moves,
                 'health': (m.get('damage') or {}).get('MaxHitpoints', 100), 'reach_m': REACH[m['class']],
                 'seats': seats, 'guns': guns, 'name': m.get('name')}
        if moves and any(x['role'] == 'driver' for x in seats):
            entry['drive'] = drive_of(type_name, m)
        classes.append(entry)
        armor = (m.get('damage') or {}).get('ArmorType')
        # ArmorType counts from 1, as the server's VehicleArmor lookup (Vehicles.ArmorOf: ArmorTypes[type - 1]).
        if armor is not None and 1 <= armor <= len(armor_types):
            armor_sim[str(cid)] = armor_types[armor - 1]
        class_of[key] = (cid, m)
        return class_of[key]

    # An APC is itself a spawn point (SpawnPointAPC [data]) that the server puts people in
    # wherever it has been driven: the share of a team's respawns at each, by its points
    # (the sandbox rolls each vehicle in turn, so k APCs of N points take 1-(1-s)^k = k/N).
    team_points = {}
    for p in points.values():
        team_points.setdefault(p.get('team'), []).append(p)
    def apc_share(team):
        pts = team_points.get(team, [])
        k = sum(1 for p in pts if p.get('typeName') == 'SpawnPointAPC')
        return 0 if k == 0 else round(1 - (1 - k / len(pts)) ** (1 / k), 4)
    # Acquisition's transports (SpawnPointEscortVehicle) stay shut until the attackers have hacked
    # them: the hack objective whose ForwardSpawnPoint is the transport's point opens it (the MAG
    # server's Mountable, 2.12 [C]; that the forward spawn is what opens it is the server's guess).
    level_objectives = load('mag-objectives.json').get(level, [])
    opens_with = {o['forwardSpawnPoint']: o['index'] for o in level_objectives
                  if o.get('forwardSpawnPoint') is not None and o.get('subTypeName') == 'Generic' and o.get('categoryName') == 'PrimarySub'}
    for index, p in sorted(points.items(), key=lambda kv: int(kv[0])):
        vt = p.get('vehicleType')
        if not vt or vt == 'VehicleType_NONE' or p.get('team') not in faction_of:
            continue
        got = class_for(vt, faction_of[p['team']])
        if got is None:
            continue
        cid, m = got
        x, y, z = p['position']
        yaw = p.get('yaw') or 0
        placed.append({'class': cid, 'team': p['team'], 'x': x, 'y': z, 'z': y + (m.get('placementYOffset') or 0),
                       'yaw_deg': round(90 - yaw, 2), 'eye_m': EYE[m['class']],
                       'spawn_share': SPAWN_SHARE if m.get('isSpawningVehicle') else apc_share(p['team']) if p.get('typeName') == 'SpawnPointAPC' else 0,
                       'point': int(index), 'note': f'spawn point {index} ({vt}, {p.get("typeName")})'})
        if p.get('typeName') == 'SpawnPointEscortVehicle' and int(index) in opens_with:
            placed[-1]['opens_with'] = opens_with[int(index)]
    for b in bunkers:
        x, y, team = b[0], b[1], int(b[2])
        got = class_for('DefensiveEmplacement', faction_of[team])
        cid, m = got
        placed.append({'class': cid, 'team': team, 'x': x, 'y': y, 'yaw_deg': b[3] if len(b) > 3 else 0,
                       'eye_m': EYE[m['class']], 'spawn_share': SPAWN_SHARE, 'note': 'synthetic: not in the level'})

    for b in near:
        team = int(b[1])
        cid, m = class_for('DefensiveEmplacement', faction_of[team])
        placed.append({'class': cid, 'team': team, 'near_objective': int(b[0]), 'offset_m': b[2] if len(b) > 2 else 10,
                       'eye_m': EYE[m['class']], 'spawn_share': SPAWN_SHARE, 'note': 'synthetic: not in the level'})
    json.dump({'source': f'{level}: mag-spawn-points.json, v212 vehicles/items/weapon-spread/ammo, by vehiclesfile.py',
               'vehicles': classes, 'items': out_items, 'guns_sim': guns_sim, 'armor_sim': armor_sim,
               'blast_vehicle_sim': blast_vehicle_sim, 'respawn_s': 20, 'placed': placed},
              open(out, 'w'), indent=1)
    print(f'{out}: {len(classes)} classes, {len(out_items)} gun weapons, {len(placed)} placed')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
