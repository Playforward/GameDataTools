#!/usr/bin/env python3
"""Makes everything an Uncharted 2 server needs from your own copy of the game: one command, one folder.

    make_files.py <game folder> <disc> [--eboot EBOOT.elf] [--out uc2-out]

<game folder>  dev_hdd0/game/BCUS98123 in RPCS3's folder, with update 1.09 installed.
<disc>         your disc: the .iso, or the folder that holds PS3_GAME. An .iso needs 7z.
--eboot        the game's decrypted EBOOT.elf (RPCS3: Utilities > Decrypt PS3 Binaries, on <game folder>/USRDIR/EBOOT.BIN).
               Also writes keys.json with the two keys the server needs.

Writes <out>/naughtydog/: net.bin (the multiplayer module) and content/ (what the game downloads when it signs in,
with spawn points for its maps). The steps are uc2data.py, uc2spawnpak.py and uc2keys.py, which can be run alone.
"""
import argparse
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def tool(script, *args, quiet=False):
    r = subprocess.run([sys.executable, os.path.join(HERE, script), *args], stdout=subprocess.PIPE if quiet else None, text=True)
    if r.returncode:
        sys.exit(f'{script} failed')
    return r.stdout


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('game')
    ap.add_argument('disc')
    ap.add_argument('--eboot')
    ap.add_argument('--out', default='uc2-out')
    a = ap.parse_args()
    if not os.path.isfile(os.path.join(a.game, 'PARAM.SFO')):
        sys.exit(f'{a.game} has no PARAM.SFO: give the game\'s folder, such as dev_hdd0/game/BCUS98123')
    if not os.path.exists(a.disc):
        sys.exit(f'{a.disc} is not there')
    if os.path.isfile(a.disc) and not shutil.which('7z'):
        sys.exit('7z is needed to read an .iso: install it (p7zip), or give a folder with the disc\'s files')
    out = os.path.join(a.out, 'naughtydog')
    os.makedirs(out, exist_ok=True)
    for f in ('title.json', 'spawns.json'):
        shutil.copyfile(os.path.join(HERE, f), os.path.join(out, f))
    print('The multiplayer module...', flush=True)
    tool('uc2data.py', a.game, out)
    print('What the game downloads...', flush=True)
    tool('uc2data.py', 'content', a.disc, out, a.game)
    print('Spawn points...', flush=True)
    tool('uc2spawnpak.py', a.disc, out)
    if a.eboot:
        keys = tool('uc2keys.py', a.eboot, quiet=True)
        with open(os.path.join(a.out, 'keys.json'), 'w') as f:
            f.write(keys)
        print(f'The keys are in {a.out}/keys.json. Keep that file to yourself.')
    print(f'Done: {os.path.abspath(out)}')


if __name__ == '__main__':
    main()
