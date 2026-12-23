#!/usr/bin/env python3
"""Prints the ROS platform key of a decrypted GTA V EBOOT.elf (PS3) as the "PlatformKeys" block of
Configs/RockstarServer.RosConfig.json.

    gta5keys.py <EBOOT.elf> [--title gta5]

The key is a base64 string of 65 bytes: a version byte, a 32-byte RC4 key and two wrapped 16-byte keys. The file is
searched for it, so any update works. Decrypt the EBOOT first: RPCS3's *Utilities > Decrypt PS3 Binaries* does it, and so
does ../mag/unself.py. A Windows .exe of the same engine is searched the same way.

The key is game data: keep it in your server's config, never in a repository.
"""
import argparse
import base64
import json
import re
import sys

KEY = re.compile(rb'(?<![A-Za-z0-9+/])[A-Za-z0-9+/]{87}=(?![A-Za-z0-9+/=])')


def candidates(data):
    found = []
    for m in KEY.finditer(data):
        raw = base64.b64decode(m.group())
        # The version is a small number (11 on GTA V 1.27).
        if len(raw) == 65 and raw[0] < 32 and m.group().decode() not in found:
            found.append(m.group().decode())
    return found


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('file')
    ap.add_argument('--title', default='gta5', help='the ROS title name the key is for')
    a = ap.parse_args()
    data = open(a.file, 'rb').read()
    if data[:3] == b'SCE':
        sys.exit('this file is still encrypted: decrypt it first (see --help)')
    found = candidates(data)
    if len(found) != 1:
        sys.exit(f'expected one key, found {len(found)}' + (': ' + ', '.join(f[:8] + '...' for f in found) if found else ''))
    print(json.dumps({'PlatformKeys': {a.title: found[0]}}, indent=2))


if __name__ == '__main__':
    main()
