#!/usr/bin/env python3
"""Where each multiplayer map's care stations stand, for BotAgent's GCI bridge (games/gci/supply.json).

    supplypoints.py <extracted dir> <out supply.json>

<extracted dir> holds worlds/retail0N/<level>.wldsrvr and <level>.gamedb, from the title update archive first and
the base Layer04 for the levels it lacks (see README.md):
    ltar.py TitleUpdate/LayerTU01.Arch01 <dir> '(retail0[1-4])/[a-z0-9]+\\.(wldsrvr|gamedb)$'
    ltar.py Layer04.Arch01 <dir> '(retail0[1-4])/(crimealley|thedocks|gothampower)\\.wldsrvr$'

Writes {"maps": {"gci_<level>_tdm": [{"name", "station", "pos": [x, y, z]}]}}: every RefillStation object, its
RefillStation record (the level ObjectDB's "RefillStation" link; all CareStation on 2026-12-15) and its position in
game units (cm, y up), as the .wldsrvr stores it. What a station gives is weapons.json "refill" / "care_station"
(weapontable.py, Siren.gamedb Arsenal/RefillStations). Only names and positions are written, no game files.
"""
import glob
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gamedb  # noqa: E402
import wld  # noqa: E402


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    maps = {}
    for srv in sorted(glob.glob(os.path.join(sys.argv[1], 'worlds', '*', '*.wldsrvr'))):
        level = os.path.basename(srv)[:-len('.wldsrvr')]
        if level == 'tutorial':
            continue
        db = gamedb.GameDb(srv[:-len('.wldsrvr')] + '.gamedb')
        recs = next(c for c in db.categories if c['name'] == 'ObjectDB')['records']
        out = []
        for o in wld.read_objects(srv):
            if o['class'] != 'RefillStation':
                continue
            station = db.values(recs[o['record']]).get('RefillStation')
            out.append({'name': o['name'], 'station': (station or '').rsplit('/', 1)[-1],
                        'pos': [round(c, 2) for c in o['pos']]})
        maps[f'gci_{level}_tdm'] = sorted(out, key=lambda p: p['name'])
    json.dump({'source': 'GameDataTools gci/supplypoints.py from the 1.06 levels (.wldsrvr + level .gamedb)',
               'maps': maps}, open(sys.argv[2], 'w'), indent=1)
    print(', '.join(f'{m} {len(p)}' for m, p in maps.items()) + f' -> {sys.argv[2]}')


if __name__ == '__main__':
    main()
