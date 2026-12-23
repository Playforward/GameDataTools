#!/usr/bin/env python3
"""Reads Gotham City Impostors (PS3, LithTech Jupiter EX "Siren") level files and exports them for BotBrain.

    wld.py info <level.wld>                     what the level holds
    wld.py soup <level.wld> <out prefix> [--mode TDM]
                                                <prefix>.soup: the collision mesh as a BotBrain triangle soup
                                                <prefix>.points.json: spawn and interest points
    BotBrain:  dotnet run --project maptool/BotBrain.MapTool -c Release -- build <prefix>.soup <prefix>.points.json maps/

The level's files come out of the LTAR archives (tools/ltar.py); the title update (TitleUpdate/LayerTU01.Arch01)
holds every map and wins over the base archives. <level>.wldsrvr must sit next to <level>.wld. With
<level>.gamedb there too, points.json also gets "launch_pads": the level's JumpVolumes (trampolines, skate ramps).

PC files have the same layout, little-endian; the PS3 ones are big-endian, so their magics read backwards.

<level>.wld, big-endian, magic 'PDLW' (WLDP), version 0x81:
  0x08  world bounds: 6 f32, then 3 f32, then 6 f32 (centimetres)
  0x44  u32 bit count, then that many bits rounded up to bytes
  then  u32 name count, u32 name-table size, u32 plane count, u32 BSP world-model count,
        u32 total nodes, u32 total points, u32 total vertex references, u32 total polygons, u32 extra,
        extra x u32 (unknown; extra is 1 on most maps),
        name table (NUL-separated), name count x (u32 string offset, u32 world-model index)
        plane normals: plane count x 3 f32
        BSP world models, each: u32 flags, u32 points, u32 polygons, u32 vertex refs, u32 nodes,
          6 f32 (half-size, centre), one u8 vertex count per polygon,
          polygons: u8 flags, u8 0xff, u16 surface, u32 plane, f32 plane distance, u32 x count vertex indices
          nodes: 8 bytes each
          points: 3 f32 each (centimetres)
        World model 0 is the whole static level.
  then  the physics collision mesh, in metres: u32 vertex count, u32 index count, vertices (3 f32 each),
        indices (three per triangle; u16 when the vertex count fits in 16 bits, else u32), then Havok data. Only the static level has one; moving world
        models (doors, platforms) have BSP polygons only and are not exported yet.

<level>.wldsrvr, big-endian, magic 'SDLW', version 0x81: u32 object count, then per object
  u16 length + class, u16 length + name, u32 record, 3 f32 position (centimetres), 3 f32 rotation (radians).
  Object properties (team and so on) are in <level>.gamedb, not here. 'record' is probably the index of the
  object's property record there: objects with identical properties share one (all six team-0 TDM starts on
  Ace Chemical hold 220). Exported ids are the object's position in the file. Spawn teams come from the names,
  which the level designers kept to one scheme: Start<T0|T1><mode>.., Respawn<T0|T1><mode>.., Respawn<mode>..

Axes: the game is y-up in centimetres (physics in metres). BotBrain is z-up in metres:
brain x = game X, brain y = game Z, brain z = game Y (the same swap as MAG).
"""
import json
import os
import re
import struct
import sys

import numpy as np


class World:
    def __init__(self, path):
        b = open(path, 'rb').read()
        e = self.endian = {b'PDLW': '>', b'WLDP': '<'}.get(b[:4])  # PS3 big-endian, PC little-endian
        assert e, f'{path}: not a Siren world (magic {b[:4]!r})'
        self.version = struct.unpack(e + 'I', b[4:8])[0]
        self.bounds = struct.unpack(e + '6f', b[8:0x20])
        bits = struct.unpack(e + 'I', b[0x44:0x48])[0]
        o = 0x48 + (bits + 7) // 8
        (self.name_count, table_size, plane_count, wm_count, self.total_nodes, self.total_points,
         self.total_refs, self.total_polys, extra) = struct.unpack(e + '9I', b[o:o + 36])
        o += 36 + 4 * extra  # extra u32s of unknown use before the name table
        name_blob = b[o:o + table_size]
        self.names = [n.decode('latin1') for n in name_blob.split(b'\0') if n]
        o_pairs = o + table_size
        self.name_to_model = {}
        for i in range(self.name_count):
            str_off, wm_idx = struct.unpack_from(e + 'II', b, o_pairs + 8 * i)
            nul = name_blob.find(b'\0', str_off)
            nm = name_blob[str_off:nul if nul != -1 else len(name_blob)].decode('latin1')
            self.name_to_model[nm] = wm_idx
        o = o_pairs + 8 * self.name_count
        self.normals = np.frombuffer(b[o:o + 12 * plane_count], dtype=e + 'f4').reshape(-1, 3)
        o += 12 * plane_count
        self.models = []
        for _ in range(wm_count):
            flags, points, polys, refs, nodes = struct.unpack(e + '5I', b[o:o + 20])
            extent = struct.unpack(e + '6f', b[o + 20:o + 44])
            o += 44
            counts = np.frombuffer(b[o:o + polys], dtype=np.uint8)
            if int(counts.sum()) != refs:
                raise ValueError(f'{path}: world model {len(self.models)} at {o:#x}: vertex counts do not add up')
            o += polys
            poly_at = o
            o += 12 * polys + 4 * refs + 8 * nodes
            pts = np.frombuffer(b[o:o + 12 * points], dtype=e + 'f4').reshape(-1, 3)
            o += 12 * points
            self.models.append({'flags': flags, 'points': pts, 'polys': polys, 'nodes': nodes, 'extent': extent,
                                'counts': counts, 'poly_at': poly_at})
        self.models_end = o
        self.mesh_at, self.vertices, self.triangles = self._physics_mesh(b, o, e)

    @staticmethod
    def _physics_mesh(b, start, e):
        """The collision mesh follows the world models after a short header whose layout is not known;
        it is found as the first vertex/index block that checks out (finite metres, every index in range)."""
        for o in range(start, min(len(b) - 8, start + 0x10000), 4 if start % 4 == 0 else 1):
            nv, ni = struct.unpack(e + 'II', b[o:o + 8])
            if not (3 <= nv < 1 << 22 and 3 <= ni < 1 << 24 and ni % 3 == 0):
                continue
            width = 2 if nv <= 0xFFFF else 4  # indices are u16 when they fit
            end = o + 8 + 12 * nv + width * ni
            if end > len(b):
                continue
            v = np.frombuffer(b[o + 8:o + 8 + 12 * nv], dtype=e + 'f4').reshape(-1, 3)
            if not np.isfinite(v).all() or np.abs(v).max() > 1e4:
                continue
            idx = np.frombuffer(b[o + 8 + 12 * nv:end], dtype=e + ('u2' if width == 2 else 'u4'))
            if idx.max() >= nv:
                continue
            return o, v.astype(np.float32), idx.reshape(-1, 3).astype(np.int32)
        raise ValueError('no physics collision mesh after the world models')


def read_objects(path):
    b = open(path, 'rb').read()
    e = {b'SDLW': '>', b'WLDS': '<'}.get(b[:4])
    assert e, f'{path}: not a Siren server world (magic {b[:4]!r})'
    count = struct.unpack(e + 'I', b[8:12])[0]
    o, objects = 12, []
    for _ in range(count):
        n = struct.unpack(e + 'H', b[o:o + 2])[0]
        cls = b[o + 2:o + 2 + n].decode('latin1')
        o += 2 + n
        n = struct.unpack(e + 'H', b[o:o + 2])[0]
        name = b[o + 2:o + 2 + n].decode('latin1')
        o += 2 + n
        record, x, y, z, rx, ry, rz = struct.unpack(e + 'I6f', b[o:o + 28])
        o += 28
        objects.append({'class': cls, 'name': name, 'id': len(objects), 'record': record,
                        'pos': (x, y, z), 'rot': (rx, ry, rz)})
    if o != len(b):
        raise ValueError(f'{path}: {len(b) - o} bytes after {count} objects')
    return objects


SPAWN = re.compile(r'^(?P<kind>Start|Respawn)(?:T(?P<team>[01]))?(?P<mode>[A-Za-z]+?)\d')
# Objects bots should know about when there is nothing to capture, and what BotBrain calls them.
INTEREST = {'ControlPoint': 'control_point', 'CTFFlagBase': 'flag_base', 'RefillStation': 'supply'}


def brain(pos, scale):
    x, y, z = pos
    return round(x * scale, 3), round(z * scale, 3), round(y * scale, 3)


def points(objects, mode):
    """Spawn points with a team for the mode, and the level's objectives.

    BotBrain splits spawn points into two sides by team, so team-less respawns (TDM and Doomsday pick them
    by safety at run time) are left out: they would all count as one side. When the mode has no start
    points for a team (Asylum TDM), the level's other modes' team start points mark each side's base.
    """
    spawns, other = [], []
    for o in objects:
        if o['class'] == 'GameStartPoint':
            m = SPAWN.match(o['name'])
            if m and m['team'] is not None:
                spawns.append((m, o))
        elif o['class'] in INTEREST:
            x, y, z = brain(o['pos'], 0.01)
            other.append({'kind': INTEREST[o['class']], 'x': x, 'y': y, 'z': z, 'name': o['name']})
    mine = [(m, o) for m, o in spawns if m['mode'].upper() == mode.upper()]
    if {m['team'] for m, _ in mine} != {'0', '1'}:
        mine = [(m, o) for m, o in spawns if m['kind'] == 'Start']
    out = []
    for m, o in sorted(mine, key=lambda mo: (mo[0]['team'], mo[1]['id'])):
        x, y, z = brain(o['pos'], 0.01)
        out.append({'kind': 'spawn', 'team': int(m['team']), 'id': o['id'], 'x': x, 'y': y, 'z': z, 'name': o['name'],
                    'record': o['record']})
    return out + other


def launch_pads(objects, gamedb_path):
    """The level's JumpVolumes (trampolines, skate ramps) with their properties from <level>.gamedb (ObjectDB, record =
    the object's record): position (brain axes, m), rotation (radians, as stored), Dims (cm, as stored: [guess] half
    extents), LaunchVector (as stored; units not known yet [guess]: measure a bounce live) and JumpFX."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import gamedb
    db = gamedb.GameDb(gamedb_path)
    recs = next(c for c in db.categories if c['name'] == 'ObjectDB')['records']
    out = []
    for o in objects:
        if o['class'] != 'JumpVolume':
            continue
        v = db.values(recs[o['record']])
        x, y, z = brain(o['pos'], 0.01)
        out.append({'id': o['id'], 'name': o['name'], 'x': x, 'y': y, 'z': z, 'rot': [round(r, 6) for r in o['rot']],
                    'dims': v.get('Dims'), 'launch_vector': v.get('LaunchVector'), 'fx': v.get('JumpFX'),
                    'record': o['record']})
    return out


def main():
    if len(sys.argv) < 3 or sys.argv[1] not in ('info', 'soup'):
        print(__doc__)
        return 2
    path = sys.argv[2]
    w = World(path)
    objects = read_objects(re.sub(r'\.wld$', '.wldsrvr', path))
    if sys.argv[1] == 'info':
        print(f'version {w.version:#x}, bounds {w.bounds}')
        print(f'{len(w.models)} BSP world models, {len(w.normals)} planes; model 0: {w.models[0]["polys"]} polygons, '
              f'{len(w.models[0]["points"])} points')
        print(f'collision mesh at {w.mesh_at:#x}: {len(w.vertices)} vertices, {len(w.triangles)} triangles, '
              f'from {w.vertices.min(0)} to {w.vertices.max(0)} m')
        kinds = {}
        for o in objects:
            if o['class'] == 'GameStartPoint':
                m = SPAWN.match(o['name'])
                key = f"{m['kind']} {m['mode']} team {m['team'] or '-'}" if m else f"other ({o['name']})"
                kinds[key] = kinds.get(key, 0) + 1
        print(f'{len(objects)} objects; spawn points:')
        for k, n in sorted(kinds.items()):
            print(f'  {n:4} {k}')
        return 0

    prefix = sys.argv[3]
    mode = sys.argv[sys.argv.index('--mode') + 1] if '--mode' in sys.argv else 'TDM'
    v = w.vertices
    soup_v = np.stack([v[:, 0], v[:, 2], v[:, 1]], axis=1).astype('<f4')  # y-up -> z-up
    with open(prefix + '.soup', 'wb') as f:
        f.write(b'BBSP' + struct.pack('<III', 1, len(soup_v), len(w.triangles)))
        f.write(soup_v.tobytes())
        f.write(w.triangles.astype('<i4').tobytes())
    level = re.sub(r'\.wld$', '', path.replace('\\', '/').split('/')[-1])
    pts = points(objects, mode)
    out = {'level': f'gci_{level}_{mode.lower()}', 'points': pts}
    gdb = re.sub(r'\.wld$', '.gamedb', path)
    if os.path.exists(gdb):
        out['launch_pads'] = launch_pads(objects, gdb)
    with open(prefix + '.points.json', 'w') as f:
        json.dump(out, f, indent=1)
    spawns = [p for p in pts if p['kind'] == 'spawn']
    print(f'{level}: {len(w.triangles)} triangles; mode {mode}: {len(spawns)} spawns '
          f'(team 0: {sum(p["team"] == 0 for p in spawns)}, team 1: {sum(p["team"] == 1 for p in spawns)}), '
          f'{len(pts) - len(spawns)} other points')
    return 0


if __name__ == '__main__':
    sys.exit(main())
