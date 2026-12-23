#!/usr/bin/env python3
"""Where a bot can fly from each launch pad (trampoline): one-way links for the map build, and the pads for the body.

    launchlinks.py <prefix> <game.json> <pads dir> [--radius 14] [--step 2] [--per-pad 8]

<prefix>.soup and <prefix>.points.json are tools/wld.py output (the points need "launch_pads"). game.json is
BotAgent's games/gci/game.json: bridge "launch" kinds give each pad kind's measured flight (speed up, gravity, the part
of the run speed kept, steering in the air). Only pads of a listed kind are used.

For every pad this flies the bot body's own flight model (BotAgent bridge, Match.Fly) at floors around it: candidate
spots on a grid every --step m within --radius m, on every floor at least 1 m above the pad's and under the top of
the arc, with 1.8 m of room above. Each flight starts on the pad's floor, goes up at speed_up, steers toward the
spot, and lands on the first floor it comes down on. A flight that hits a wall or a ceiling on the way, or lands
more than 1 m from the spot, does not count. The spots reached become links (one-way, pad floor -> spot), kept at
least 4 m apart, the highest first, at most --per-pad per pad.

Writes: <prefix>.points.json "links" ([{"from": [x, y, z], "to": [x, y, z], "kind": "launch", "pad": id}]; the
BotBrain map tool adds them to the navigation mesh), and <pads dir>/<level>.json (each pad's floor, half size and kind,
read by the bridge to launch a bot that steps on it). Brain axes: x, y across, z up, metres.
"""
import argparse
import json
import math
import os
import struct

import numpy as np

DT = 1 / 30
FLOOR_NZ = 0.7  # a triangle this level or more is a floor (45 deg)
CELL = 2.0


class Mesh:
    def __init__(self, path):
        b = open(path, 'rb').read()
        assert b[:4] == b'BBSP', path
        _, nv, nt = struct.unpack_from('<III', b, 4)
        self.v = np.frombuffer(b, '<f4', nv * 3, 16).reshape(-1, 3).astype(np.float64)
        self.t = np.frombuffer(b, '<i4', nt * 3, 16 + nv * 12).reshape(-1, 3)
        a, b_, c = self.v[self.t[:, 0]], self.v[self.t[:, 1]], self.v[self.t[:, 2]]
        n = np.cross(b_ - a, c - a)
        ln = np.linalg.norm(n, axis=1)
        ok = ln > 1e-9
        self.a, self.e1, self.e2 = a[ok], (b_ - a)[ok], (c - a)[ok]
        self.nz = np.abs(n[ok, 2] / ln[ok])
        lo = np.minimum(np.minimum(a, b_), c)[ok]
        hi = np.maximum(np.maximum(a, b_), c)[ok]
        self.cells = {}
        for i in range(len(self.a)):
            for cx in range(int(math.floor(lo[i, 0] / CELL)), int(math.floor(hi[i, 0] / CELL)) + 1):
                for cy in range(int(math.floor(lo[i, 1] / CELL)), int(math.floor(hi[i, 1] / CELL)) + 1):
                    self.cells.setdefault((cx, cy), []).append(i)
        self.cells = {k: np.array(v) for k, v in self.cells.items()}

    def near(self, x0, y0, x1, y1):
        ids = []
        for cx in range(int(math.floor(min(x0, x1) / CELL)), int(math.floor(max(x0, x1) / CELL)) + 1):
            for cy in range(int(math.floor(min(y0, y1) / CELL)), int(math.floor(max(y0, y1) / CELL)) + 1):
                c = self.cells.get((cx, cy))
                if c is not None:
                    ids.append(c)
        return np.unique(np.concatenate(ids)) if ids else np.zeros(0, int)

    def hits(self, p0, p1, ids=None):
        """Möller-Trumbore: (fraction along p0->p1, triangle index) of every triangle the segment crosses."""
        p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
        if ids is None:
            ids = self.near(p0[0], p0[1], p1[0], p1[1])
        if len(ids) == 0:
            return np.zeros(0), ids
        d = p1 - p0
        e1, e2, a = self.e1[ids], self.e2[ids], self.a[ids]
        h = np.cross(d, e2)
        det = np.einsum('ij,ij->i', e1, h)
        ok = np.abs(det) > 1e-12
        inv = np.where(ok, 1 / np.where(ok, det, 1), 0)
        s = p0 - a
        u = np.einsum('ij,ij->i', s, h) * inv
        q = np.cross(s, e1)
        v = (q @ d) * inv
        t = np.einsum('ij,ij->i', e2, q) * inv
        m = ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (t >= 0) & (t <= 1)
        return t[m], ids[m]

    def floors(self, x, y, top, bottom):
        """Heights of the floors on a vertical line between top and bottom, highest first."""
        t, ids = self.hits((x, y, top), (x, y, bottom))
        z = top + t * (bottom - top)
        return sorted(z[self.nz[ids] >= FLOOR_NZ], reverse=True)


def fly(mesh, start, target, k):
    """The body's flight (Match.Fly): returns where it lands, or None (blocked, or no floor within 6 s)."""
    x, y, z = start
    vx = vy = 0.0
    vz = k['speed_up']
    g, accel, vmax = k['gravity'], k['air_accel'], k['air_max']
    for _ in range(int(6 / DT)):
        # Steering: the speed across that gets there as the arc comes down through the spot's height.
        disc = vz * vz + 2 * g * (z - target[2])
        t_left = (vz + math.sqrt(disc)) / g if disc >= 0 else vz / g
        dx, dy = target[0] - x, target[1] - y
        wx, wy = dx / max(t_left, DT), dy / max(t_left, DT)
        w = math.hypot(wx, wy)
        if w > vmax:
            wx, wy = wx * vmax / w, wy * vmax / w
        cx, cy = wx - vx, wy - vy
        c = math.hypot(cx, cy)
        if c > accel * DT:
            cx, cy = cx * accel * DT / c, cy * accel * DT / c
        vx, vy = vx + cx, vy + cy
        nx, ny, nz = x + vx * DT, y + vy * DT, z + vz * DT
        vz -= g * DT
        ids = mesh.near(min(x, nx) - 0.3, min(y, ny) - 0.3, max(x, nx) + 0.3, max(y, ny) + 0.3)
        # Walls and ceilings: the body's middle and top.
        for lift in (0.9, 1.7):
            t, hit = mesh.hits((x, y, z + lift), (nx, ny, nz + lift), ids)
            if len(t):
                return None
        # Coming down onto a floor: the feet's path crosses it.
        if nz < z:
            t, hit = mesh.hits((x, y, z + 0.05), (nx, ny, nz), ids)
            fl = t[mesh.nz[hit] >= FLOOR_NZ]
            if len(fl):
                f = fl.min()
                return (x + (nx - x) * f, y + (ny - y) * f, z + 0.05 + (nz - z - 0.05) * f)
        x, y, z = nx, ny, nz
    return None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('prefix')
    ap.add_argument('game_json')
    ap.add_argument('pads_dir')
    ap.add_argument('--radius', type=float, default=14)
    ap.add_argument('--step', type=float, default=2)
    ap.add_argument('--per-pad', type=int, default=8)
    a = ap.parse_args()
    kinds = json.load(open(a.game_json))['bridge']['launch']['kinds']
    pts_path = a.prefix + '.points.json'
    pts = json.load(open(pts_path))
    mesh = Mesh(a.prefix + '.soup')
    links, pads = [], []
    for pad in pts.get('launch_pads', []):
        lv = (pad.get('launch_vector') or [None])[0]
        kind = next((k for k in kinds if lv is not None and 'launch_vector' in k and abs(k['launch_vector'] - lv) < 1e-4), None)
        if kind is None:
            continue
        fl = mesh.floors(pad['x'], pad['y'], pad['z'] + 1.0, pad['z'] - 3.0)
        if not fl:
            print(f"  {pad['name']}: no floor under it")
            continue
        floor = fl[0]
        top = floor + kind['speed_up'] ** 2 / (2 * kind['gravity'])
        pads.append({'id': pad['id'], 'name': pad['name'], 'kind': kind['name'], 'x': pad['x'], 'y': pad['y'],
                     'floor': round(floor, 3), 'half': [pad['dims'][0] / 100, pad['dims'][2] / 100],
                     'height': pad['dims'][1] / 100, 'centre_z': pad['z']})
        reached = []
        n = int(a.radius / a.step)
        for i in range(-n, n + 1):
            for j in range(-n, n + 1):
                x, y = pad['x'] + i * a.step, pad['y'] + j * a.step
                if math.hypot(x - pad['x'], y - pad['y']) > a.radius or (i == 0 and j == 0):
                    continue
                for z in mesh.floors(x, y, top - 0.5, floor + 1.0):
                    t, _ = mesh.hits((x, y, z + 0.05), (x, y, z + 1.8))
                    if len(t):
                        continue  # no room to stand
                    land = fly(mesh, (pad['x'], pad['y'], floor), (x, y, z), kind)
                    if land and math.hypot(land[0] - x, land[1] - y) < 1.0 and abs(land[2] - z) < 0.3:
                        reached.append((z, x, y))
        kept = []
        for z, x, y in sorted(reached, reverse=True):
            if all(math.dist((x, y, z), k) >= 4 for k in kept):
                kept.append((x, y, z))
            if len(kept) >= a.per_pad:
                break
        for x, y, z in kept:
            links.append({'from': [pad['x'], pad['y'], round(floor, 3)], 'to': [round(x, 3), round(y, 3), round(z, 3)],
                          'kind': 'launch', 'pad': pad['id']})
        print(f"  {pad['name']} ({kind['name']}): floor {floor:.2f} m, top {top:.1f} m; {len(reached)} spots reached, "
              f"{len(kept)} links" + (f" (up {min(k[2] for k in kept) - floor:.1f}-{max(k[2] for k in kept) - floor:.1f} m)" if kept else ''))
    pts['links'] = [l for l in pts.get('links', []) if l.get('kind') != 'launch'] + links
    with open(pts_path, 'w') as f:
        json.dump(pts, f, indent=1)
    os.makedirs(a.pads_dir, exist_ok=True)
    out = os.path.join(a.pads_dir, pts['level'] + '.json')
    with open(out, 'w') as f:
        json.dump({'level': pts['level'], 'pads': pads}, f, indent=1)
    print(f"{pts['level']}: {len(pads)} pads, {len(links)} launch links -> {pts_path}, {out}")


if __name__ == '__main__':
    main()
