#!/usr/bin/env python3
"""Builds the bots' map packages for MAG's levels from your own copy of the game.

    build_maps.py --disc <disc USRDIR> --hdd <installed game USRDIR> --out <dir> [level ...]

Needs numpy and the .NET 10 SDK; everything else is in this repository.


--disc      the disc's PS3_GAME/USRDIR (holds run/mag/ps3/levels/*.psarc)
--hdd       the installed game's USRDIR, e.g. RPCS3's dev_hdd0/game/BCUS98110/USRDIR
            (holds patches/patch_r*.psarc and run/mag/ps3/levels/*.psarc for the
            Interdiction and Escalation levels that the 2.x updates added)
--out       where everything goes: levels/ (extracted files), work/ (what is read from
            them) and maps/ (the .bbmap packages and their pictures)

To also play and record a match on each package, with its objectives and vehicles:

--sandbox   how many seconds to play (open the .bbrec in BotBrain's viewer/index.html)
--botbrain  a checkout of BotBrain, whose sandbox plays it
--data      the folder of MAG's tables, Plugin.MagGameServer's Plugin.MagGameServer/Data
            (docs/GAME-DATA.md says how they are made); on its own, it only adds the
            distances to each objective to the build log

With no level named, every level in LEVELS is built. Each level's files come from the
disc first, then the installed game's levels folder, then each patch archive in update
order, so the newest copy wins. Nothing from the game is written anywhere but --out.
"""
import argparse, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'maptool'))
from maptool import command  # noqa: E402

# level: (objectives script, --radius for the map tool). The radius (metres around the line
# between the two sides' spawns) is what the packages on the test server were built with;
# larger levels need more so the whole play area is kept.
LEVELS = {
    # Suppression: no objectives
    'mag_sver_sup_final': (None, 130),
    'mag_raven_sup_final': (None, 130),
    'mag_valour_sup_final': (None, 130),
    # Sabotage
    'mag_kennicott_final': ('sabotage', 130),
    'mag_cosmodrome_final': ('sabotage', 130),
    'mag_remote_comms_final': ('sabotage', 180),
    # Interdiction (added by an update)
    'mag_interdiction_raven_final': ('interdiction', 221),
    'mag_interdiction_sver_final': ('interdiction', 172),
    'mag_interdiction_valor_final': ('interdiction', 434),
    # Escalation (three teams, added by an update)
    'mag_3fsabotage_raven_final': ('mode', 207),
    'mag_3f_sabotage_sver_final': ('mode', 265),
    'mag_3fsabotage_valor_final': ('mode', 315),
    # Acquisition and Domination
    'mag_voz_final': ('mode', 302),
    'mag_panama_military_base_final': ('mode', 405),
    'mag_alaska_subpen_final': ('mode', 487),
    'mag_baku_final': ('mode', 454),
    'mag_canal_final': ('mode', 457),
    'mag_unalaska_final': ('mode', 522),
}


def run(cmd, cwd=None, log=None):
    print('  $', ' '.join(cmd), flush=True)
    out = subprocess.run(cmd, cwd=cwd, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if log:
        with open(log, 'w') as f:
            f.write(out.stdout)
    if out.returncode != 0:
        sys.exit(f'failed ({out.returncode}):\n{out.stdout[-3000:]}')
    return out.stdout


def py(script, *args, log=None):
    return run([sys.executable, os.path.join(HERE, script), *map(str, args)], log=log)


def patches(hdd):
    """patch_r<from>_<to>.psarc in update order."""
    folder = os.path.join(hdd, 'patches')
    found = []
    for name in os.listdir(folder) if os.path.isdir(folder) else []:
        m = re.fullmatch(r'patch_r(\d+)_(\d+)\.psarc', name)
        if m:
            found.append((int(m.group(1)), os.path.join(folder, name)))
    return [p for _, p in sorted(found)]


def extract(level, disc, hdd, levels_dir):
    # globaldata.zrb holds objective sequences and GeometryDecorator spheres; headers.zrb + loadblock_*.zrb hold foliage.
    wanted = rf'{level}/({level}\.clv|resource_blocks/(physics|globaldata|headers|loadblock_[^/]+)\.zrb)$'
    sources = [os.path.join(disc, 'run/mag/ps3/levels', level + '.psarc'),
               os.path.join(hdd, 'run/mag/ps3/levels', level + '.psarc')]
    archives = [s for s in sources if os.path.isfile(s)]
    if not archives:
        sys.exit(f'{level}: no {level}.psarc on the disc or in the installed game (is the game updated?)')
    for archive in archives + patches(hdd):
        py('psarc.py', archive, levels_dir, wanted)
    folder = os.path.join(levels_dir, 'run/mag/ps3/levels', level)
    for need in (level + '.clv', 'resource_blocks/physics.zrb', 'resource_blocks/globaldata.zrb'):
        if not os.path.isfile(os.path.join(folder, need)):
            sys.exit(f'{level}: {need} was not in any archive')
    return folder


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--disc', required=True)
    ap.add_argument('--hdd', required=True)
    ap.add_argument('--botbrain')
    ap.add_argument('--data')
    ap.add_argument('--out', required=True)
    ap.add_argument('--sandbox', type=int, default=0)
    ap.add_argument('--no-build', action='store_true')
    ap.add_argument('levels', nargs='*')
    a = ap.parse_args()
    if a.sandbox and not (a.botbrain and a.data):
        ap.error('--sandbox needs --botbrain and --data')
    data = os.path.abspath(a.data) if a.data else ''
    if a.sandbox and not os.path.isfile(os.path.join(data, 'mag-objectives.json')):
        sys.exit(f'--data {a.data}: no mag-objectives.json there')
    unknown = [l for l in a.levels if l not in LEVELS]
    if unknown:
        sys.exit(f'unknown level(s) {unknown}; known: {", ".join(LEVELS)}')
    out = os.path.abspath(a.out)
    levels_dir, work, maps, recs = (os.path.join(out, d) for d in ('levels', 'work', 'maps', 'recordings'))
    for d in (levels_dir, work, maps):
        os.makedirs(d, exist_ok=True)
    maptool = command(build=not a.no_build)

    for level in a.levels or LEVELS:
        kind, radius = LEVELS[level]
        print(f'== {level}', flush=True)
        root = os.path.join(levels_dir, level)     # each level on its own, so that only it is read below
        folder = extract(level, os.path.abspath(a.disc), os.path.abspath(a.hdd), root)
        soup = os.path.join(work, level + '.soup')
        # What is placed in the level. Names stay hashes: only the sandbox's tables need them.
        objects, spawns = os.path.join(work, level + '.objects.json'), os.path.join(work, level + '.spawns.json')
        py('levelobjects.py', os.path.dirname(folder), os.path.join(root, 'run/mag/ps3'), objects)
        py('spawntable.py', objects, spawns)
        py('collision.py', 'soup', folder, soup, spawns, objects)

        # With the tables, the build log also says how far each objective is from the spawns.
        objectives = os.path.join(work, level + '.objectives.json') if data and kind else None
        if objectives and kind == 'sabotage':
            py('sabotageobjectives.py', os.path.join(data, 'mag-objectives.json'), level, objectives, os.path.join(data, 'v212/mag-game-types.json'))
        elif objectives and kind == 'interdiction':
            py('interdictionobjectives.py', os.path.join(data, 'mag-objectives.json'), level, objectives, os.path.join(data, 'v212/mag-game-types.json'))
        elif objectives and kind == 'mode':
            py('modeobjectives.py', data, level, objectives)

        # --max-drop 5.5: MAG's fall damage starts above 5.5 m (character_gameplay.zpr fImpactDamageMinHeight),
        # so players step off platforms that high; at the tool's 4 m, spawns on Canal's and Baku's were traps.
        # The level's own play areas (each side's boundary): out of bounds is no ground for bots (2026-12-05).
        bounds = os.path.join(work, level + '.bounds.json')
        py('boundaries.py', folder, objects, bounds)
        concealment = os.path.join(work, level + '.concealment.json')
        said_fol = py('foliage.py', folder, concealment)
        has_foliage = ': 0 foliage volumes' not in said_fol and os.path.isfile(concealment)
        barriers_file = soup + '.barriers.json'
        has_barriers = os.path.isfile(barriers_file)
        build = [*maptool, 'build', soup, soup + '.points.json', maps, '--radius', str(radius), '--max-drop', '5.5', '--bounds', bounds,
                       *(['--objectives', objectives] if objectives else []),
                       *(['--concealment', concealment] if has_foliage else []),
                       *(['--barriers', barriers_file] if has_barriers else [])]
        said = run(build, log=os.path.join(maps, level + '.build.log'))
        package = sorted((f for f in os.listdir(maps) if f.startswith(level + '-') and f.endswith('.bbmap')),
                         key=lambda f: os.path.getmtime(os.path.join(maps, f)))[-1]
        for line in said.splitlines():
            if line.startswith(('seeds:', 'grid:', 'navigation mesh:')):
                print('   ', line)
        print(f'  package  {os.path.join(maps, package)}')
        print(f'  picture  {os.path.join(maps, level + ".png")} (check it looks like the level)')

        if a.sandbox:
            vehicles = os.path.join(work, level + '.vehicles.json')
            said = py('vehiclesfile.py', data, level, vehicles)
            if ' 0 placed' in said:
                os.remove(vehicles)
                vehicles = None

            os.makedirs(recs, exist_ok=True)
            match = ['dotnet', 'run', '--project', os.path.join(os.path.abspath(a.botbrain), 'BotBrain.Sandbox'), '-c', 'Release', '--',
                           '--agents', '31', '--humans', '1', '--seconds', str(a.sandbox), '--seed', '1',
                           '--map-file', os.path.join(maps, package), '--record', recs,
                           *(['--objectives', objectives] if objectives else []),
                           *(['--vehicles', vehicles] if vehicles else [])]
            run(match, log=os.path.join(recs, level + '.sandbox.log'))
            print(f'  match    recorded in {recs}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
