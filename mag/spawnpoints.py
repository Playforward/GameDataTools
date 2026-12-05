#!/usr/bin/env python3
"""Spawn point positions of a MAG level, from its .clv (inside levels/<level>.psarc).

    spawnpoints.py <level>.clv [...]     prints { "<level>": { "0": [x, y, z], ... } }

The .clv is a typed property file. Every level object is an instance record
(header "00000005 <object id> 00000007 cf5d6dce ... deadbeef", then
properties like Name, Mesh, ObjectID, TranslateX/Y/Z, RotateX/Y/Z). A spawn
point's object id is also the key of a "SpawnPointProperties" block: the id
is the 4 bytes 16 bytes before the type name. The client numbers spawn
points (entity type 0x23) in instance order, which is what the server's
CharacterSpawnSelection index refers to. Checked against positions read
live from a client (mag_raven_sup_final, all 16 points).
"""
import json, os, re, struct, sys

INSTANCE = b'\x00\x00\x00\x07\xcf\x5d\x6d\xce'


def spawn_points(data):
    ids = {data[m.start() - 0x10:m.start() - 0xc] for m in re.finditer(b'SpawnPointProperties', data)}
    points = []
    for m in re.finditer(b'\x00\x00\x00\x05(....)' + re.escape(INSTANCE), data, re.S):
        if m.group(1) not in ids:
            continue
        seg = data[m.start():m.start() + 0x800]
        xyz = []
        for axis in (b'TranslateX', b'TranslateY', b'TranslateZ'):
            k = seg.find(axis + b'\x00\x00\x00\x00\x06float\x00\x00\x00\x00\x08')
            xyz.append(round(struct.unpack('>f', seg[k + len(axis) + 15:k + len(axis) + 19])[0], 2))
        points.append(xyz)
    return points


def main():
    out = {}
    for path in sys.argv[1:]:
        level = os.path.splitext(os.path.basename(path))[0]
        out[level] = {str(i): p for i, p in enumerate(spawn_points(open(path, 'rb').read()))}
    json.dump(out, sys.stdout, indent=1)
    print()


if __name__ == '__main__':
    main()
