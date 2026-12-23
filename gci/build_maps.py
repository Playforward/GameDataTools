#!/usr/bin/env python3
"""Builds everything Gotham City Impostors' bots need, from your installed game: one command, one folder.

    build_maps.py <USRDIR> [--out gci-out] [--mode TDM] [--only acechemical ...]

<USRDIR> is dev_hdd0/game/NPUB30252/USRDIR in RPCS3's folder, with update 1.06 installed.
Writes <out>/maps/*.bbmap (one map per level) and <out>/gci-profile.json (how players move and what guns do).
Needs numpy and the .NET 10 SDK; everything else is in this repository.
"""
import argparse
import glob
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'maptool'))
from maptool import command  # noqa: E402


def tool(script, *args):
    r = subprocess.run([sys.executable, os.path.join(HERE, script), *args], capture_output=True, text=True)
    if r.returncode:
        sys.exit(f'{script} failed:\n{r.stdout}{r.stderr}')
    return r.stdout.strip()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('usrdir')
    ap.add_argument('--out', default='gci-out')
    ap.add_argument('--mode', default='TDM')
    ap.add_argument('--only', nargs='*', help='level names, such as acechemical')
    a = ap.parse_args()
    update, base = os.path.join(a.usrdir, 'TitleUpdate', 'LayerTU01.Arch01'), os.path.join(a.usrdir, 'Layer04.Arch01')
    if not os.path.isfile(update):
        sys.exit(f'{update} is not there: give the game\'s USRDIR folder, with update 1.06 installed')
    work, maps = os.path.join(a.out, 'work'), os.path.join(a.out, 'maps')
    os.makedirs(maps, exist_ok=True)

    print('Reading the game...', flush=True)
    if os.path.isfile(base):    # first, so that the update's newer files replace these
        tool('ltar.py', base, work, r'\.wldsrvr$')
    tool('ltar.py', update, work, r'\.(wld|wldsrvr|gamedb)$')
    levels = {os.path.basename(p)[:-4]: p for p in glob.glob(os.path.join(work, 'worlds', '*', '*.wld'))}
    levels.pop('tutorial', None)
    if a.only:
        levels = {k: v for k, v in levels.items() if k in a.only}
    if not levels:
        sys.exit('no levels found')
    maptool = command()

    for n, (level, path) in enumerate(sorted(levels.items()), 1):
        print(f'Map {n} of {len(levels)}: {level}...', flush=True)
        prefix = os.path.join(work, f'gci_{level}_{a.mode.lower()}')
        tool('wld.py', 'soup', path, prefix, '--mode', a.mode)
        r = subprocess.run([*maptool, 'build', prefix + '.soup', prefix + '.points.json', maps],
                           capture_output=True, text=True)
        if r.returncode:
            sys.exit(f'the map tool failed on {level}:\n{r.stdout}{r.stderr}')

    db = next((p for p in glob.glob(os.path.join(work, '**', '*.gamedb'), recursive=True)
               if os.path.basename(p).lower() == 'siren.gamedb'), None)
    print(tool('sandboxprofile.py', db, os.path.join(a.out, 'gci-profile.json'), '--mode', 'TeamDeathMatch'))
    print(f'Done: {len(levels)} maps and gci-profile.json are in {os.path.abspath(a.out)}')


if __name__ == '__main__':
    main()
