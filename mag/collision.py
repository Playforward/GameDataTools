#!/usr/bin/env python3
"""World collision of a MAG level, from its physics.zrb and .clv.

    collision.py stats <level dir>              resources, instances, triangle counts
    collision.py obj   <level dir> <out.obj>    the whole level as one mesh, to look at
    collision.py npz   <level dir> <out.npz>    vertices (N,3 float32) and triangles (M,3 int32)
    collision.py soup  <level dir> <out.soup> [spawn-points.json [level-objects.json]]
                                                the mesh for BotBrain's map tool, and next to it
                                                <out>.points.json with the level's spawn points

The soup file is 'BBSP', u32 1, u32 vertex count, u32 triangle count, the
vertices as little-endian float32 triples and the triangles as int32
triples, in BotBrain's axes: x = MAG X, y = MAG Z, z = MAG Y (up).

<level dir> is levels/<level>/ as extracted by psarc.py: <level>.clv and
resource_blocks/physics.zrb, and resource_blocks/globaldata.zrb for the
objective structures (without it they are left out).

What is where [all read from the files, 2026-11-15, mag_sver_sup_final 2.x]:

- resource_blocks/physics.zrb: an index, then Havok 6.5.0-r1 packfiles. An
  index entry is `00000006 600DF00D`, the offset of the next entry, u32 13,
  the data offset of its first packfile (relative to the data start, header
  +0x0C), three zero words, the type hash 0x2A8BDF5A, the resource's name
  hash, two zero words, the part count n, 0.5f, then n sizes, n counts,
  n variant hashes (0 for the plain shape), n kinds and two zero words. The
  parts are packfiles one after another, each padded to 16 bytes.
- A packfile holds one hkpMoppBvTreeShape over an
  hkpStorageExtendedMeshShape, whose triangles are in
  hkpStorageExtendedMeshShapeMeshSubpartStorage objects: +0x08 vertex array
  (pointer, count; 16 bytes a vertex: x, y, z, pad), then index arrays
  (pointer, count of indices; four a triangle: a, b, c, pad): 8-bit at
  +0x14 [guess: never seen filled], 16-bit at +0x20 (every shape so far),
  32-bit at +0x2C [guess].
  Pointers are the section's local fixups (havokupgrade.py has the layout).
- Shapes are in the model's own space. The level's terrain is the
  exception: one resource, in world coordinates, that the .clv never names
  (43,222 triangles in mag_sver_sup_final). A few resources are named in
  the .clv only in the packed form (ladders, animated objects [guess]) and
  are left out.
- <level>.clv: after an instance's InstanceProperties comes its collision
  resource's name hash followed by a 4x4 world matrix, row-major, rows
  (r00 r01 r02 tx) (r10 r11 r12 ty) (r20 r21 r22 tz) (0 0 0 s). s is 1, or
  the instance's uniform scale, which r already carries (its columns are s
  long); t is in world units, not divided by s. Scaled instances are common
  (rocks, trees, fences: 125-916 a level), and until 2026-11-23 this tool
  required s = 1 and dropped them all. The same hash and matrix appear once
  more a little earlier in a packed form (quaternion, position, scale); only
  the matrix form is read here. Every resource the .clv names now has its
  hits = 2 x its matrix placements.

- Objective structures (bunkers, AA, mortar, sensor, motor pool, gates,
  vehicle blockers, bridges, towers, uplink consoles) are not named in the
  .clv either [read from mag_baku_final 2.12, 2026-12-05]. An objective
  (Objective*Properties) has `Sequences` (sequence name hashes) and per
  state a `<State>SequenceIndex` into them (-1 none, -2 no change [guess]).
  The sequences are resources in resource_blocks/globaldata.zrb: an index
  entry as in physics.zrb (`00000006 600DF00D`, type hash 0xF27E3DFF at
  +32, name hash at +36, event count at +44), then per event a u32 size
  (to the end of the event), u32 3, u32 class crc and a zreflect object
  (clv.py's format). An `AnimObjectCreationEventDef` has `geometry`,
  `collision` (a physics.zrb resource name) and an optional local
  `position`. The client (2.12 zSeq::AnimObjectCreationEvent start,
  0xd5e960) builds the object's matrix as the event's local transform
  times the sequence owner's world matrix, so the shape sits at the
  objective's Translate/Rotate. The objective's own matrix in the .clv is
  identity; its world matrix is Rz(RotateZ) Ry(RotateY) Rx(RotateX) in
  degrees (fits all 300 rotated instances checked with a stored matrix
  exactly), times its scale [guess: never other than 1 on objectives].
  Only the sequence of the objective's initial state is built (bunker
  whole, tower standing); destroyed and repaired shapes are listed in the
  report, not built. PlayDependentSequence chains, objective-trigger
  sequences (satchels) and the unreferenced debug sequences add none.

Part kinds seen: 9 (the detailed shape), 0x1D (a much simpler shape), 0x0B,
0x1F, 0 (the terrain). What they are for isn't known [guess: 9 is what
characters and bullets collide with]. One part is used per resource: the
first kind-9 part with a zero variant hash (main_part), else the first
part. Most resources list it first, but some list 0x1D first
(mag_kennicott_final's data centre: 18 triangles before 1,927), and some
list a variant first (non-zero variant hash; plausibly a destroyed state).
Until 2026-11-23 the first part was always taken.

MAG's axes: Y is up; the ground plane is X, Z.
"""
import os, re, struct, sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from havokupgrade import Pack, MAGIC, objects

ENTRY = bytes.fromhex('00000006600df00d')
PHYSICS_TYPE = 0x2A8BDF5A
STORAGE = 'hkpStorageExtendedMeshShapeMeshSubpartStorage'


def u32(d, o):
    return struct.unpack_from('>I', d, o)[0]


class Part:
    """One packfile of a resource: its kind, variant hash, and mesh."""
    def __init__(self, kind, variant, vertices, triangles):
        self.kind, self.variant, self.vertices, self.triangles = kind, variant, vertices, triangles


def read_mesh(d, base):
    """(vertices (N,3), triangles (M,3)) of the packfile at `base`."""
    p = Pack(d, base)
    si = p.section('__data__')
    s = p.secs[si]
    local = dict(p.table(s, 'local')[0])
    vertices, triangles, first = [], [], 0
    for off, cls in sorted(objects(p, si).items()):
        if cls != STORAGE:
            continue
        n = u32(d, s.abs + off + 0x0c)
        if n == 0:
            continue
        vp = s.abs + local[off + 0x08]
        v = np.frombuffer(bytes(d[vp:vp + 16 * n]), dtype='>f4').reshape(-1, 4)[:, :3]
        for at, kind in ((0x14, 'u1'), (0x20, '>u2'), (0x2c, '>u4')):
            count = u32(d, s.abs + off + at + 4)
            if count == 0:
                continue
            ip = s.abs + local[off + at]
            width = np.dtype(kind).itemsize
            idx = np.frombuffer(bytes(d[ip:ip + width * count]), dtype=kind).reshape(-1, 4)[:, :3].astype(np.int64)
            idx = idx[(idx < n).all(axis=1)]
            triangles.append(idx + first)
        vertices.append(v)
        first += n
    if not vertices:
        return np.zeros((0, 3), np.float32), np.zeros((0, 3), np.int64)
    return (np.concatenate(vertices).astype(np.float32),
            np.concatenate(triangles) if triangles else np.zeros((0, 3), np.int64))


def resources(zrb):
    """{name hash: [Part, ...]} of a physics.zrb."""
    d = bytearray(zrb)
    data_start = u32(d, 0x0c)
    out = {}
    for m in re.finditer(re.escape(ENTRY), bytes(d[:data_start])):
        a = m.start()
        if u32(d, a + 32) != PHYSICS_TYPE:
            continue
        name, n = u32(d, a + 36), u32(d, a + 48)
        sizes = [u32(d, a + 56 + 4 * i) for i in range(n)]
        variants = [u32(d, a + 56 + 8 * n + 4 * i) for i in range(n)]
        kinds = [u32(d, a + 56 + 12 * n + 4 * i) for i in range(n)]
        at, parts = data_start + u32(d, a + 16), []
        for size, variant, kind in zip(sizes, variants, kinds):
            if bytes(d[at:at + 8]) != MAGIC:
                raise ValueError('resource %08x: no packfile at 0x%x' % (name, at))
            parts.append(Part(kind, variant, *read_mesh(d, at)))
            at += (size + 15) & ~15
        out[name] = parts
    return out


def placements(clv, names):
    """[(name hash, 4x4 matrix)] for every collision instance in a .clv."""
    out = []
    for name in names:
        key = struct.pack('>I', name)
        i = clv.find(key)
        while i >= 0:
            if i + 68 <= len(clv):
                with np.errstate(invalid='ignore', over='ignore'):
                    m = np.frombuffer(clv[i + 4:i + 68], dtype='>f4').reshape(4, 4).astype(np.float64)
                # The last row is (0, 0, 0, s): s is 1, or the instance's uniform scale,
                # which the rotation part already carries (its columns are s long). The
                # translation is in world units either way, not to be divided by s.
                if np.all(np.isfinite(m)) and np.allclose(m[3, :3], 0, atol=1e-4) and 0.01 < m[3, 3] < 100:
                    r = m[:3, :3]
                    lengths = np.linalg.norm(r, axis=0)
                    # A rotation times a scale: columns at right angles, sensible lengths.
                    if (lengths > 0.01).all() and (lengths < 100).all() and \
                            (abs(m[3, 3] - 1) < 1e-4 or np.allclose(lengths, m[3, 3], rtol=1e-2)):
                        unit = r / lengths
                        if np.allclose(unit.T @ unit, np.eye(3), atol=1e-2) and np.abs(m[:3, 3]).max() < 1e5:
                            out.append((name, m))
            i = clv.find(key, i + 1)
    return out


def main_part(parts):
    """The part to export: the first kind-9 part (the detailed shape), else the first part.
    Most resources list kind 9 first, but some list the much simpler 0x1D shape first
    (mag_kennicott_final's data centre: 18 triangles before 1,927)."""
    for part in parts:
        if part.kind == 9 and part.variant == 0:
            return part
    return parts[0]


SEQUENCE_TYPE = 0xF27E3DFF
CREATE = 'AnimObjectCreationEventDef'
# ObjectiveInitialActiveState (magenums.py) -> the state whose sequence the objective starts in.
INITIAL_STATE = {0: 'Deactivated', 1: 'Completed', 2: 'Inactive', 3: 'Locked', 4: 'Neutral'}
BARRIER_SUBTYPES = {4: 'Bridge', 5: 'Fortification', 7: 'Gate'}


def barrier_obb_and_mesh(inst_matrix, shapes, res, is_bridge):
    """Computes BotBrain-axes OBB (x, y, z, half_x, half_y, half_z, yaw) and optional triangle mesh."""
    verts_list, tris_list, first = [], [], 0
    for name, m in shapes:
        part = main_part(res[name])
        if len(part.triangles) == 0:
            continue
        v_mag = part.vertices.astype(np.float64) @ m[:3, :3].T + m[:3, 3]
        v_bb = v_mag[:, [0, 2, 1]]  # MAG (X, Y, Z) -> BotBrain (X, Z, Y)
        verts_list.append(v_bb)
        tris_list.append(part.triangles + first)
        first += len(v_bb)
    if not verts_list:
        return None
    v_all = np.concatenate(verts_list)
    t_all = np.concatenate(tris_list).astype(np.int32)

    ux = np.array([inst_matrix[0, 0], inst_matrix[2, 0]], dtype=np.float64)
    norm = float(np.linalg.norm(ux))
    if norm > 1e-6:
        ux /= norm
    else:
        ux = np.array([1.0, 0.0], dtype=np.float64)
    uy = np.array([-ux[1], ux[0]], dtype=np.float64)
    yaw = float(np.arctan2(ux[1], ux[0]))

    xy = v_all[:, :2]
    lx = xy @ ux
    ly = xy @ uy
    min_lx, max_lx = float(lx.min()), float(lx.max())
    min_ly, max_ly = float(ly.min()), float(ly.max())
    min_z, max_z = float(v_all[:, 2].min()), float(v_all[:, 2].max())

    center_xy = 0.5 * (min_lx + max_lx) * ux + 0.5 * (min_ly + max_ly) * uy
    hx = max(0.5 * (max_lx - min_lx), 0.15)
    hy = max(0.5 * (max_ly - min_ly), 0.15)
    hz = max(0.5 * (max_z - min_z), 0.25)
    if is_bridge:
        # Leave ~2 m of abutment walkable at each end of the bridge span for repairers.
        if hx >= hy and hx > 4.0:
            hx = max(2.0, hx - 2.0)
        elif hy > hx and hy > 4.0:
            hy = max(2.0, hy - 2.0)

    return {
        'obb': {
            'x': round(float(center_xy[0]), 4),
            'y': round(float(center_xy[1]), 4),
            'z': round(0.5 * (min_z + max_z), 4),
            'half_x': round(hx, 4),
            'half_y': round(hy, 4),
            'half_z': round(hz, 4),
            'yaw': round(yaw, 6),
        },
        'vertices': [] if is_bridge else np.round(v_all, 4).tolist(),
        'triangles': [] if is_bridge else t_all.tolist(),
    }


def sequences(globaldata):
    """{sequence name hash: [(event class, props), ...]} of a globaldata.zrb."""
    from clv import Level
    d = bytes(globaldata)
    reader, out = Level(d), {}
    for m in re.finditer(re.escape(ENTRY), d):
        a = m.start()
        if a + 48 > len(d) or u32(d, a + 32) != SEQUENCE_TYPE:
            continue
        name, at, events = u32(d, a + 36), a + 48, []
        for _ in range(u32(d, a + 44)):
            size = u32(d, at)
            (cls, props), end = reader.object(at + 12)
            if end != at + size:
                raise ValueError('sequence %08x: event at 0x%x ends at 0x%x, not 0x%x' % (name, at, end, at + size))
            events.append((cls, props))
            at = end
        out[name] = events
    return out


def instance_matrix(inst):
    """4x4 world matrix of a .clv instance from its Translate/Rotate (degrees)/Scale:
    Rz Ry Rx, the same as the matrices the .clv stores for meshes."""
    def rot(axis, degrees):
        c, s = np.cos(np.radians(degrees)), np.sin(np.radians(degrees))
        i, j = {'x': (1, 2), 'y': (2, 0), 'z': (0, 1)}[axis]
        r = np.eye(3)
        r[i, i], r[i, j], r[j, i], r[j, j] = c, -s, s, c
        return r
    m = np.eye(4)
    # .clv stores the uniform scale in both Scale and ScaleX/Y/Z (verified against stored 4x4 physics matrices).
    s = inst.get('Scale', 1.0)
    scale = np.array([inst.get('ScaleX', s), inst.get('ScaleY', s), inst.get('ScaleZ', s)])
    m[:3, :3] = rot('z', inst.get('RotateZ', 0.0)) @ rot('y', inst.get('RotateY', 0.0)) @ rot('x', inst.get('RotateX', 0.0)) * scale
    m[:3, 3] = [inst.get('TranslateX', 0.0), inst.get('TranslateY', 0.0), inst.get('TranslateZ', 0.0)]
    return m


def state_sequence(props, state):
    """The sequence an objective plays in `state`, or None."""
    seqs = props.get('Sequences') or []
    index = props.get(state + 'SequenceIndex', -1)
    return seqs[index] if 0 <= index < len(seqs) else None


def objective_structures(clv, seqs, res):
    """([(name hash, 4x4 matrix)] of every objective's static initial-state shapes, report lines,
    and separated toggleable barrier geometries for Gates/Fortifications/Bridges)."""
    from clv import Level
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from levelobjects import OBJECTIVE_CLASSES

    placed, other, owners, barriers = [], {}, 0, []
    obj_idx = -1
    for obj in Level(clv).objects():
        if obj.cls in OBJECTIVE_CLASSES:
            obj_idx += 1
        if not (obj.cls or '').startswith('Objective') or not obj.props.get('Sequences'):
            continue
        props = obj.props
        initial = INITIAL_STATE.get(props.get('InitialActiveState', 0), 'Deactivated')
        start = state_sequence(props, initial) or state_sequence(props, 'Deactivated') or props['Sequences'][0]
        m = instance_matrix(obj.inst)
        sub_type_id = props.get('SubType')
        is_barrier = (
            obj.cls == 'ObjectiveDemolitionStructuralProperties'
            and bool(props.get('CanRepair'))
            and sub_type_id in BARRIER_SUBTYPES
        )
        sub_type = BARRIER_SUBTYPES.get(sub_type_id) if is_barrier else None
        is_bridge = sub_type == 'Bridge'

        barrier_shapes = []
        built = False
        for cls, event in seqs.get(start, []):
            if cls != CREATE or event.get('collision', 0) not in res:
                continue
            local = np.eye(4)
            local[:3, 3] = event.get('position', [0.0, 0.0, 0.0])
            shape = (event['collision'], m @ local)
            if is_barrier and not is_bridge:
                # Gates and Fortifications stay out of static .soup so Recast builds walkable floor through them
                # and runtime NavOverlay + BarrierGeometryMap controls both movement and LOS/bullets.
                barrier_shapes.append(shape)
            else:
                placed.append(shape)
                if is_bridge:
                    barrier_shapes.append(shape)
            built = True

        if is_barrier and barrier_shapes and obj_idx >= 0:
            geom = barrier_obb_and_mesh(m, barrier_shapes, res, is_bridge)
            if geom is not None:
                barriers.append({
                    'id': obj_idx,
                    'sub_type': sub_type,
                    'blocks_sight': not is_bridge,
                    **geom,
                })

        owners += built
        for key in props:
            state = key[:-len('SequenceIndex')]
            s = state_sequence(props, state) if key.endswith('SequenceIndex') else None
            for cls, event in seqs.get(s, []) if s != start else []:
                if cls == CREATE and event.get('collision', 0) in res:
                    other.setdefault(state, set()).add(event['collision'])
    report = {
        'objectives with a structure': owners,
        'objective shapes placed': len(placed),
        'barriers separated': len(barriers),
    }
    built = {name for name, _ in placed}
    for state, names in sorted(other.items()):
        if names - built:
            report['not built (%s)' % state] = ['%08x' % n for n in sorted(names - built)]
    return placed, report, barriers


def world_and_barriers(level_dir):
    """(vertices, triangles, report, barriers) for the level."""
    level = os.path.basename(os.path.normpath(level_dir))
    res = resources(open(os.path.join(level_dir, 'resource_blocks', 'physics.zrb'), 'rb').read())
    clv = open(os.path.join(level_dir, level + '.clv'), 'rb').read()
    placed = placements(clv, res)
    # Objective structures: placed by their objective's sequences (globaldata.zrb).
    structures, structure_report, barriers = [], {'objective structures': 'no globaldata.zrb: left out'}, []
    from_sequences = set()
    globaldata = os.path.join(level_dir, 'resource_blocks', 'globaldata.zrb')
    if os.path.isfile(globaldata):
        seqs = sequences(open(globaldata, 'rb').read())
        structures, structure_report, barriers = objective_structures(clv, seqs, res)
        # Shapes only sequences create (other states, debug sequences) are in model space too.
        from_sequences = {event.get('collision') for events in seqs.values() for cls, event in events if cls == CREATE}
    placed += structures
    # The terrain: a resource the level never names (and no sequence creates) is in world coordinates.
    unnamed = [name for name in res if struct.pack('>I', name) not in clv and name not in from_sequences]
    placed += [(name, np.eye(4)) for name in unnamed]
    vertices, triangles, first, used = [], [], 0, set()
    for name, m in placed:
        part = main_part(res[name])
        if len(part.triangles) == 0:
            continue
        v = part.vertices.astype(np.float64) @ m[:3, :3].T + m[:3, 3]
        vertices.append(v.astype(np.float32))
        triangles.append(part.triangles + first)
        first += len(v)
        used.add(name)
    report = {
        'resources': len(res),
        'parts': sum(len(p) for p in res.values()),
        'kinds': sorted({'%x' % part.kind for p in res.values() for part in p}),
        'instances': len(placed),
        'resources placed': len(used),
        'resources never placed': len(res) - len(used),
        'taken as world space': ['%08x' % name for name in unnamed],
    }
    report.update(structure_report)
    if not vertices:
        return np.zeros((0, 3), np.float32), np.zeros((0, 3), np.int32), report, barriers
    v, t = np.concatenate(vertices), np.concatenate(triangles).astype(np.int32)
    report.update(vertices=len(v), triangles=len(t), min=v.min(axis=0).round(1).tolist(), max=v.max(axis=0).round(1).tolist())
    return v, t, report, barriers


def world(level_dir):
    """(vertices, triangles, report) for the level: every placed first part, in world space."""
    v, t, report, _ = world_and_barriers(level_dir)
    return v, t, report


def main():
    cmd, level_dir = sys.argv[1], sys.argv[2]
    v, t, report, barriers = world_and_barriers(level_dir)
    for key, value in report.items():
        print('%-24s %s' % (key, value))
    if cmd == 'obj':
        with open(sys.argv[3], 'w') as f:
            for x, y, z in v:
                f.write('v %.3f %.3f %.3f\n' % (x, y, z))
            for a, b, c in t + 1:
                f.write('f %d %d %d\n' % (a, b, c))
    elif cmd == 'npz':
        np.savez_compressed(sys.argv[3], vertices=v, triangles=t)
    elif cmd == 'soup':
        import json
        level = os.path.basename(os.path.normpath(level_dir))
        with open(sys.argv[3], 'wb') as f:
            f.write(b'BBSP' + struct.pack('<III', 1, len(v), len(t)))
            f.write(np.ascontiguousarray(v[:, [0, 2, 1]], dtype='<f4').tobytes())
            f.write(np.ascontiguousarray(t, dtype='<i4').tobytes())
        points = []
        if len(sys.argv) > 4:
            for index, p in sorted(json.load(open(sys.argv[4])).get(level, {}).items(), key=lambda kv: int(kv[0])):
                x, y, z = p['position']
                points.append({'kind': 'spawn', 'id': int(index), 'team': p.get('team', 255), 'x': x, 'y': z, 'z': y,
                               'type': p.get('typeName', ''), 'active': p.get('active', True)})
        if len(sys.argv) > 5:
            # Supply points mark where a Suppression match is fought over.
            objects = json.load(open(sys.argv[5]))['levels'].get(level, {})
            for p in objects.get('supplyPoints', []):
                x, y, z = p['position']
                points.append({'kind': 'supply', 'x': x, 'y': z, 'z': y})
        with open(sys.argv[3] + '.points.json', 'w') as f:
            json.dump({'level': level, 'points': points}, f, indent=1)
        print('%-24s %d' % ('points', len(points)))
        if barriers:
            with open(sys.argv[3] + '.barriers.json', 'w') as f:
                json.dump({'level': level, 'barriers': barriers}, f)
            print('%-24s %d' % ('barriers', len(barriers)))


if __name__ == '__main__':
    main()
