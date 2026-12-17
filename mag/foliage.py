#!/usr/bin/env python3
"""Exports non-solid foliage & soft-concealment volumes of a MAG level for BotBrain (--concealment).

    foliage.py stats <level dir>
    foliage.py <level dir> <out.concealment.json> [--no-grass] [--include-trees]

<level dir> is levels/<level>/ as extracted by psarc.py:
  <level>.clv
  resource_blocks/headers.zrb       (GeometryStaticHierachy + Material foliage/tree shaders)
  resource_blocks/globaldata.zrb    (GeometryDecorator standing grass/fern bounding spheres)
  resource_blocks/loadblock_*.zrb   (DecoratorResource patch instance arrays)

Writes {"volumes": [...]} in BotBrain axes (x = MAG X, y = MAG Z, z = MAG Y up):
  - brush:      ground-level static foliage*.fx bushes and low ground-hugging palms/shrubs
  - canopy:     tall trees/elevated canopies (excluded by default; pass --include-trees to emit)
  - tall_grass: standing DecoratorResource clumps (cy >= 0.25 m) aggregated into 4 m x 4 m cells
"""
import argparse
import json
import math
import os
import re
import struct
import sys
import zlib

import numpy as np

try:
    import clv
    import collision
except ImportError:  # imported as mag.foliage
    from . import clv, collision

ENTRY = collision.ENTRY
TYPE_MATERIAL = 0x7CBE7595
TYPE_GSH = 0x80DC0132
TYPE_DEC_RES = 0x03BE92A0
TYPE_GEO_DEC = 0xB9F5747E

BUSH_SHADERS = {
    zlib.crc32(name.encode()): name
    for name in (
        'foliage.fx',
        'foliage_basic.fx',
        'foliage_simple_deco.fx',
        'foliage_translucent.fx',
        'foliage_translucent_basic.fx',
        'foliage_translucent_simple_deco.fx',
        'foliage_translucent_vl.fx',
        'foliage_vl.fx',
        'foliagespec_basic.fx',
        'foliagespec_vl.fx',
    )
}
TREE_SHADERS = {
    zlib.crc32(name.encode()): name
    for name in (
        'tree.fx',
        'tree_basic.fx',
        'tree_vl.fx',
        'treespec_basic.fx',
        'treespec_vl.fx',
    )
}
FOLIAGE_SHADERS = set(BUSH_SHADERS) | set(TREE_SHADERS)
AABB_SENTINEL = b'\xff\xff\xff\x7f'
IDENTITY_ROW3 = b'\x00' * 12 + b'\x3f\x80\x00\x00'


def _u32(buf, off):
    return struct.unpack_from('>I', buf, off)[0]


def _scan_headers(hb):
    """Returns {gsh_hash: [(center3, half3, is_tree), ...]} for static foliage/tree meshes."""
    entries = []
    all_types = {}
    mat_shader = {}
    pos = 0
    end = len(hb)
    while True:
        q = hb.find(ENTRY, pos)
        if q < 0 or q + 0x40 > end:
            break
        entries.append(q)
        th, nh = struct.unpack_from('>II', hb, q + 32)
        all_types[nh] = th
        if th == TYPE_MATERIAL:
            mat_shader[nh] = _u32(hb, q + 0x3A)
        elif th == TYPE_GSH:
            pass
        pos = q + 8

    out = {}
    for idx, q in enumerate(entries):
        th, nh = struct.unpack_from('>II', hb, q + 32)
        if th != TYPE_GSH or q + 0x58 > end:
            continue
        nxt = entries[idx + 1] if idx + 1 < len(entries) else end
        buf = hb[q:nxt]
        elen = len(buf)

        submeshes = []
        seen_mats = set()
        for off in range(0x60, elen - 3, 2):
            mhash = struct.unpack_from('>I', buf, off)[0]
            if all_types.get(mhash) != TYPE_MATERIAL:
                continue
            sh = mat_shader.get(mhash, 0)
            if sh not in FOLIAGE_SHADERS:
                continue
            # Keep LOD0 (first submesh) per material so LOD1+ copies are not stacked twice.
            if mhash in seen_mats:
                continue
            seen_mats.add(mhash)

            center, half = None, None
            s1 = buf.rfind(AABB_SENTINEL, max(0x60, off - 0x90), off)
            if s1 >= 28:
                s2 = buf.rfind(AABB_SENTINEL, max(0x60, s1 - 24), s1)
                if s2 >= 12 and s1 - s2 == 16:
                    c3 = struct.unpack_from('>3f', buf, s2 - 12)
                    h3 = struct.unpack_from('>3f', buf, s2 + 4)
                    if all(math.isfinite(x) for x in c3 + h3) and all(0.0 <= x < 200.0 for x in h3):
                        center, half = c3, h3
            if center is None:
                wc = struct.unpack_from('>6f', buf, 0x40)
                if all(math.isfinite(x) for x in wc) and all(0.0 <= x < 200.0 for x in wc[3:]):
                    center, half = wc[:3], wc[3:]
            if center is not None:
                submeshes.append((center, half, sh in TREE_SHADERS))
        if submeshes:
            out[nh] = submeshes
    return out


def _box_from_matrix(mat4, center_local, half_local):
    """Transforms a local MAG Y-up AABB by a 4x4 MAG matrix into a BotBrain Z-up box."""
    r = mat4[:3, :3]
    wc = r @ np.asarray(center_local, dtype=np.float64) + mat4[:3, 3]
    ax = r @ np.array([1.0, 0.0, 0.0])
    yaw = math.atan2(ax[2], ax[0])
    cy, sy = math.cos(yaw), math.sin(yaw)

    signs = np.array([[sx, sy_, sz] for sx in (-1.0, 1.0) for sy_ in (-1.0, 1.0) for sz in (-1.0, 1.0)])
    dw = (signs * np.asarray(half_local, dtype=np.float64)) @ r.T
    db = dw[:, [0, 2, 1]]  # MAG (X, Y, Z) -> BotBrain (X, Z, Y)
    bhx = float(np.max(np.abs(db[:, 0] * cy + db[:, 1] * sy)))
    bhy = float(np.max(np.abs(-db[:, 0] * sy + db[:, 1] * cy)))
    bhz = float(np.max(np.abs(db[:, 2])))
    return (
        [round(float(wc[0]), 3), round(float(wc[2]), 3), round(float(wc[1]), 3)],
        [round(bhx, 3), round(bhy, 3), round(bhz, 3)],
        round(yaw, 4),
    )


def _static_foliage_volumes(clv_bytes, foliage_gsh, include_trees=False):
    """Emits ground-level brush volumes (and optionally tall tree canopies) for foliage/tree Mesh instances."""
    volumes = []
    reader = clv.Level(clv_bytes)
    for kind, _oid, _cls, inst in reader.chunks():
        if kind != 'instance':
            continue
        mesh = inst.get('Mesh', 0)
        submeshes = foliage_gsh.get(mesh)
        if not submeshes:
            continue
        mat4 = collision.instance_matrix(inst)
        for center_local, half_local, is_tree in submeshes:
            center, half_extents, yaw = _box_from_matrix(mat4, center_local, half_local)
            if min(half_extents) < 0.15 or not all(math.isfinite(x) for x in center + half_extents):
                continue
            is_ground_bush = (
                center_local[1] - half_local[1] <= 1.2
                and half_local[1] <= 3.0
                and max(half_extents[0], half_extents[1]) <= 6.0
                and half_extents[2] <= 4.0
            )
            if is_ground_bush:
                v_kind = 'brush'
                density = 0.95 if is_tree else 1.1
            elif include_trees:
                v_kind, density = 'canopy', 0.6
            else:
                continue
            volumes.append({
                'shape': 'box',
                'kind': v_kind,
                'center': center,
                'half_extents': half_extents,
                'yaw': yaw,
                'density': density,
            })
    return volumes


def _scan_globaldata_decorators(gd_bytes):
    """Returns {gdec_hash: (cy, radius)} for standing GeometryDecorator meshes (cy >= 0.25 m)."""
    ds = _u32(gd_bytes, 12)
    out = {}
    p = 0
    while True:
        p = gd_bytes.find(ENTRY, p, ds)
        if p < 0 or p + 0x40 > ds:
            break
        th, nh = struct.unpack_from('>II', gd_bytes, p + 32)
        if th == TYPE_GEO_DEC:
            _cx, cy, _cz, r = struct.unpack_from('>4f', gd_bytes, p + 48)
            if math.isfinite(cy) and math.isfinite(r) and cy >= 0.25 and r >= 0.3:
                out[nh] = (cy, r)
        p += 8
    return out


def _decorator_origins(clv_bytes, dec_hashes):
    """Finds {dec_hash: (tx, ty, tz)} for DecoratorResource patches in the .clv in a single scan."""
    origins = {}
    for m in re.finditer(re.escape(IDENTITY_ROW3), clv_bytes):
        row3_at = m.start()
        if row3_at < 52:
            continue
        nh = _u32(clv_bytes, row3_at - 52)
        if nh not in dec_hashes or nh in origins:
            continue
        tx, ty, tz = (
            struct.unpack_from('>f', clv_bytes, row3_at - 36)[0],
            struct.unpack_from('>f', clv_bytes, row3_at - 20)[0],
            struct.unpack_from('>f', clv_bytes, row3_at - 4)[0],
        )
        if all(math.isfinite(v) and abs(v) < 1e5 for v in (tx, ty, tz)):
            origins[nh] = (tx, ty, tz)
    missing = dec_hashes - set(origins)
    if missing:
        for nh, mat4 in collision.placements(clv_bytes, missing):
            if nh not in origins:
                origins[nh] = (float(mat4[0, 3]), float(mat4[1, 3]), float(mat4[2, 3]))
    return origins


def _tall_grass_volumes(level_dir, clv_bytes, gdecs, cell_size=4.0):
    """Aggregates standing DecoratorResource clumps into compact 4 m x 4 m tall_grass boxes."""
    rb_dir = os.path.join(level_dir, 'resource_blocks')
    loadblocks = sorted(f for f in os.listdir(rb_dir) if f.startswith('loadblock_') and f.endswith('.zrb'))
    if not loadblocks or not gdecs:
        return [], 0

    patches = []
    dec_hashes = set()
    for fn in loadblocks:
        zb = open(os.path.join(rb_dir, fn), 'rb').read()
        if len(zb) < 40 or b'\x03\xbe\x92\xa0' not in zb:
            continue
        ds = _u32(zb, 12)
        s1_base = _u32(zb, 36)
        p = 0
        while True:
            p = zb.find(ENTRY, p, ds)
            if p < 0 or p + 0x38 > ds:
                break
            th, nh = struct.unpack_from('>II', zb, p + 32)
            if th == TYPE_DEC_RES:
                s1_off = _u32(zb, p + 0x1C)
                cnt, gdec = struct.unpack_from('>II', zb, p + 0x2C)
                if cnt > 0 and gdec in gdecs and s1_base + s1_off + cnt * 16 <= len(zb):
                    dec_hashes.add(nh)
                    patches.append((zb, s1_base + s1_off, cnt, gdec, nh))
            p += 0x40

    if not patches:
        return [], 0

    origins = _decorator_origins(clv_bytes, dec_hashes)
    cells = {}
    clump_count = 0
    for zb, off, cnt, gdec, nh in patches:
        origin = origins.get(nh)
        if origin is None:
            continue
        tx, ty, tz = origin
        cy, r = gdecs[gdec]
        raw = np.frombuffer(zb[off:off + cnt * 16], dtype='>f2').reshape(cnt, 8).astype(np.float64)
        clump_r = min(r, 0.9)
        for dx, dy, dz, scale in raw[:, :4]:
            if not (math.isfinite(dx) and math.isfinite(dy) and math.isfinite(dz) and math.isfinite(scale)):
                continue
            s = max(0.35, min(2.0, float(scale)))
            bx = tx + float(dx)
            by = tz + float(dz)
            bz = ty + float(dy)
            h = max(0.35, min(1.5, 2.0 * cy * s))
            area = math.pi * (clump_r * s) ** 2
            key = (math.floor(bx / cell_size), math.floor(by / cell_size))
            cells.setdefault(key, []).append((bx, by, bz, h, area))
            clump_count += 1

    volumes = []
    for (gx, gy), pts in sorted(cells.items()):
        pts.sort(key=lambda t: t[2])
        bands = []
        cur = [pts[0]]
        for pt in pts[1:]:
            if pt[2] - cur[-1][2] > 2.5:
                bands.append(cur)
                cur = [pt]
            else:
                cur.append(pt)
        bands.append(cur)

        cell_x0, cell_x1 = gx * cell_size - 0.5, (gx + 1) * cell_size + 0.5
        cell_y0, cell_y1 = gy * cell_size - 0.5, (gy + 1) * cell_size + 0.5
        for band in bands:
            total_area = sum(p[4] for p in band)
            if len(band) < 2 and total_area < 1.0:
                continue
            xs = [p[0] for p in band]
            ys = [p[1] for p in band]
            zs = [p[2] for p in band]
            hs = [p[3] for p in band]
            x0 = max(cell_x0, min(xs) - 0.45)
            x1 = min(cell_x1, max(xs) + 0.45)
            y0 = max(cell_y0, min(ys) - 0.45)
            y1 = min(cell_y1, max(ys) + 0.45)
            hx = max(0.45, (x1 - x0) * 0.5)
            hy = max(0.45, (y1 - y0) * 0.5)
            z_base = float(np.median(zs))
            h_med = float(np.median(hs))
            hz = max(0.2, h_med * 0.5)
            cov = total_area / (4.0 * hx * hy)
            density = max(0.35, min(1.05, 0.35 + 0.45 * min(cov, 1.6)))
            volumes.append({
                'shape': 'box',
                'kind': 'tall_grass',
                'center': [round((x0 + x1) * 0.5, 2), round((y0 + y1) * 0.5, 2), round(z_base + hz, 2)],
                'half_extents': [round(hx, 2), round(hy, 2), round(hz, 2)],
                'yaw': 0.0,
                'density': round(density, 2),
            })
    return volumes, clump_count


def export_foliage(level_dir, include_grass=True, include_trees=False):
    """Extracts ground-level brush meshes (optionally tall trees) and tall-grass decorator cells from <level dir>."""
    level = os.path.basename(os.path.normpath(level_dir))
    clv_path = os.path.join(level_dir, level + '.clv')
    rb_dir = os.path.join(level_dir, 'resource_blocks')
    headers_path = os.path.join(rb_dir, 'headers.zrb')
    globaldata_path = os.path.join(rb_dir, 'globaldata.zrb')

    clv_bytes = open(clv_path, 'rb').read()
    foliage_gsh = _scan_headers(open(headers_path, 'rb').read()) if os.path.isfile(headers_path) else {}
    static_vols = _static_foliage_volumes(clv_bytes, foliage_gsh, include_trees=include_trees) if foliage_gsh else []

    grass_vols, clump_count = [], 0
    if include_grass and os.path.isfile(globaldata_path):
        gdecs = _scan_globaldata_decorators(open(globaldata_path, 'rb').read())
        grass_vols, clump_count = _tall_grass_volumes(level_dir, clv_bytes, gdecs)

    volumes = static_vols + grass_vols
    counts = {k: sum(1 for v in volumes if v['kind'] == k) for k in ('brush', 'canopy', 'tall_grass')}
    return volumes, counts, clump_count


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('args', nargs='+', help='<level dir> <out.json> or stats <level dir>')
    ap.add_argument('--no-grass', action='store_true', help='Skip tall-grass DecoratorResource aggregation')
    ap.add_argument('--include-trees', action='store_true', help='Also emit tall trees and elevated canopies')
    ns = ap.parse_args(argv)

    if ns.args[0] == 'stats':
        if len(ns.args) != 2:
            ap.error('usage: foliage.py stats <level dir>')
        level_dir, out_path = ns.args[1], None
    else:
        if len(ns.args) != 2:
            ap.error('usage: foliage.py <level dir> <out.concealment.json>')
        level_dir, out_path = ns.args

    volumes, counts, clump_count = export_foliage(
        level_dir, include_grass=not ns.no_grass, include_trees=ns.include_trees)
    level = os.path.basename(os.path.normpath(level_dir))
    print(f'{level}: {len(volumes)} foliage volumes '
          f'(brush {counts["brush"]}, canopy {counts["canopy"]}, tall_grass {counts["tall_grass"]} from {clump_count} clumps)')
    if out_path:
        with open(out_path, 'w') as f:
            json.dump({'volumes': volumes}, f)
    return 0


if __name__ == '__main__':
    sys.exit(main())
