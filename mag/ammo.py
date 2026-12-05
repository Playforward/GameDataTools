#!/usr/bin/env python3
"""Extracts MAG's ammo tables (projectiles: grenades, rockets; hitscan: bullets).

    ammo.py <scripts dir> [out.json]

Reads scripts/projectileammo.lua (ProjectileAmmoDataTable) and
scripts/hitscanammo.lua (HitscanAmmoDataTable) from the disc's
game.psarc.sdat. Each entry keeps the file's property names; numbers that
the file quotes are turned into numbers, vectors ("0.0 0.1 0.0") into
lists. Weapons name their ammo by id (mag-items.json details.ammo).
"""
import json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from zpr import parse  # noqa: E402

NUM = re.compile(r'-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?')


def value(v):
    if isinstance(v, dict):
        return {k: value(x) for k, x in v.items()}
    if isinstance(v, list):
        return [value(x) for x in v]
    if isinstance(v, str):
        s = v.strip()
        if s.endswith('f') and NUM.fullmatch(s[:-1]):  # C's "0.0f"
            return float(s[:-1])
        if NUM.fullmatch(s):
            return float(s) if any(c in s for c in '.eE') else int(s)
        parts = s.split()
        if len(parts) > 1 and all(NUM.fullmatch(p) for p in parts):
            return [float(p) for p in parts]
        if s in ('true', 'false'):
            return s == 'true'
    return v


def entries(table, list_key, entry_key):
    data = table[list_key]
    keys = sorted(data, key=lambda k: int(re.sub(r'\D', '', k) or 0))
    return [value(data[k][entry_key]) for k in keys if isinstance(data[k], dict) and entry_key in data[k]]


def extract(scripts):
    projectile = parse(open(os.path.join(scripts, 'projectileammo.lua'), encoding='latin1').read())['ProjectileAmmoDataTable']
    hitscan = parse(open(os.path.join(scripts, 'hitscanammo.lua'), encoding='latin1').read())['HitscanAmmoDataTable']
    return {
        'source': 'run/mag/ps3/scripts/projectileammo.lua and hitscanammo.lua (game.psarc.sdat), by mag/ammo.py',
        'projectile': {
            'settings': {k: value(v) for k, v in projectile.items() if k != 'ProjectileAmmoDataList'},
            'ammo': entries(projectile, 'ProjectileAmmoDataList', 'ProjectileAmmoData'),
        },
        'hitscan': {
            'settings': {k: value(v) for k, v in hitscan.items() if k != 'HitscanAmmoDataList'},
            'ammo': entries(hitscan, 'HitscanAmmoDataList', 'HitscanAmmoData'),
        },
    }


def main():
    text = json.dumps(extract(sys.argv[1]), indent=1) + '\n'
    if len(sys.argv) > 2:
        open(sys.argv[2], 'w').write(text)
    else:
        sys.stdout.write(text)


if __name__ == '__main__':
    main()
