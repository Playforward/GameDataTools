#!/usr/bin/env python3
"""Makes BotAgent's games/gci/body.json: what a bot's body plays and how its weapons spread, from the game's own files.

    bodytables.py <USRDIR> <out body.json> [--weapons weapons.json]     make the table
    bodytables.py <USRDIR> --list lower|upper [REGEX]                    print the animation tree's nodes

<USRDIR> is the installed game's (Layer01.Arch01 and TitleUpdate/LayerTU01.Arch01 are read; nothing is written there).

How a console picks a player's animation: it describes the player with 14 properties (action, movement, direction,
posture, weapon, weapon position, ...), and an animation tree (database_anim/anim.anmtree, the title update's) gives the
animation. A player update (client message 100) names, per model tracker, the animation and its global node id; other
consoles take the blend, and the up and down aim poses, from the node [guess]. So a bot needs the right node, not only
the right name.

anim.anmtree, big-endian, 'LTNA', version 7: u32 string size, strings; u32 tree count, per tree (name, offset, size);
u32; the trees (Combos, Player_Upper, Player_Lower, Player_Main). A player tree: header, u32 250 + that many u16 property
name offsets, ..., the animations (24 words each: +0 a running number, +4 words the rate, +9 words the name's offset in the
tree's own strings), then a row of 14 u16 properties per animation (some animations share a row, a few rows are
unused), the search tree, the strings.
Node id = the animation's number in its tree + 31 (the trees before it: Combos and Player_Main [guess]). Checked
2026-12-22 against all 19 ids measured on the host's own player: the ids, names and property rows
all agree. Rows are matched to animations with Anim.gamedb (little-endian 'GADB', else as Siren.gamedb), which lists the
properties each animation is for.
Only animations every body's model has (models/char/anim_3p/<body>, five of them) go into the table: a name a model
lacks makes the agent drop the whole player update.
"""
import json
import re
import struct
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import gamedb  # noqa: E402
import ltar  # noqa: E402

GROUPS = ['Action', 'Client', 'CondAction', 'CondSub', 'Lean', 'Look', 'Movement', 'MDir', 'Posture', 'Weapon', 'WHand', 'WPos', 'MSpeed', 'MMod']
FIELDS = ['Action', 'Client', 'ConditionalAction', 'ConditionalSubAction', 'Lean', 'LookContext', 'Movement', 'MovementDir', 'Posture', 'Weapon',
          'WeaponHand', 'WeaponPosition', 'MovementSpeed', 'MovementModifier']
FIRST_NODE = 31
# Per tree: the first animation's word, how many, their names' offset, and a row boundary a little before the first row.
LAYOUT = {'Player_Lower': (1212, 501, 0x1398c, 52888 - 28 * 6), 'Player_Upper': (8105, 3430, 0xb0a40, 361336 - 28 * 12)}
BODIES = ['burly', 'mighty', 'nimble', 'speedy', 'tough']
DIRS = {'MDIR_Forward': 'F', 'MDIR_ForeRight': 'FR', 'MDIR_Right': 'R', 'MDIR_BackRight': 'BR', 'MDIR_Backward': 'B', 'MDIR_BackLeft': 'BL',
        'MDIR_Left': 'L', 'MDIR_ForeLeft': 'FL'}


def files(usrdir):
    """path -> bytes reader over the two archives, the title update's file first."""
    out = {}
    for name in ('Layer01.Arch01', 'TitleUpdate/LayerTU01.Arch01'):
        f, entries = ltar.read_archive(str(Path(usrdir) / name))
        for path, *where in entries:
            out[path.lower()] = (f, where)
    return out


def open_db(usrdir, path):
    """A game database inside the archives."""
    f, where = files(usrdir)[path]
    with tempfile.NamedTemporaryFile(suffix='.gamedb') as t:
        t.write(ltar.data(f, *where))
        t.flush()
        return gamedb.GameDb(t.name)


class Tree:
    def __init__(self, blob, name):
        strings = blob[12:12 + struct.unpack('>I', blob[8:12])[0]]
        text = lambda b, o: b[o:b.index(b'\0', o)].decode('latin1')
        o = 12 + len(strings)
        n = struct.unpack('>I', blob[o:o + 4])[0]
        base = o + 4 + 12 * n + 4
        for i in range(n):
            nm, off, size = struct.unpack('>III', blob[o + 4 + 12 * i:o + 16 + 12 * i])
            if text(strings, nm) == name:
                t = blob[base + off:base + off + size]
        w = struct.unpack(f'>{len(t) // 4}I', t)
        nprops = w[57]
        assert nprops == 250, nprops
        self.props = [text(strings, x) for x in struct.unpack(f'>{nprops}H', t[58 * 4:58 * 4 + 2 * nprops])]
        # Where the parts are in the 1.06 title update's file (found by hand; checked here by what is there).
        start, count, base, rows = LAYOUT[name]
        offsets = [w[start + 24 * k + 9] for k in range(count)]
        self.names = [text(t, base + x) for x in offsets]
        if not all(re.fullmatch(r'[A-Za-z][A-Za-z0-9_]+', x) for x in self.names):
            raise ValueError(f'{name}: not the 1.06 anim.anmtree (animation names)')
        self._raw, self._first, self.count = t, rows, count

    def align(self, wanted):
        """Matches the property rows to the animations, in order (both lists run in the same order; some animations
        have no row of their own)."""
        rows = []
        for k in range(self.count + 30):
            q = struct.unpack('>14H', self._raw[self._first + 28 * k:self._first + 28 * k + 28])
            rows.append([self.props[x] if x < 250 else '?' for x in q])
        fits = lambda i, j: any(all(rows[j][g] in p[g] for g in range(14)) for p in wanted.get(self.names[i], ()))
        band, cur, back = 45, {j: 0 for j in range(45)}, []
        for i in range(self.count):
            nxt, how = {}, {}
            for j, v in cur.items():
                if j < len(rows) and abs(j - i) < band:
                    c = v + (3 if fits(i, j) else -2)
                    if c > nxt.get(j + 1, -1e9):
                        nxt[j + 1], how[j + 1] = c, ('row', j)
                if v - 1 > nxt.get(j, -1e9):
                    nxt[j], how[j] = v - 1, ('none', j)
            for j in sorted(nxt):
                if nxt[j] - 1 > nxt.get(j + 1, -1e9):
                    nxt[j + 1], how[j + 1] = nxt[j] - 1, ('skip', j)
            back.append(how)
            cur = nxt
        j, out = max(cur, key=cur.get), [None] * self.count
        for i in range(self.count - 1, -1, -1):
            while back[i][j][0] == 'skip':
                j = back[i][j][1]
            kind, j2 = back[i][j]
            if kind == 'row' and fits(i, j2):
                out[i] = dict(zip(GROUPS, rows[j2]))
            j = j2
        return [(FIRST_NODE + i, self.names[i], out[i]) for i in range(self.count)]


def wanted(db, tree):
    norm = lambda v: 'Any' if isinstance(v, str) and v.startswith('Any') else v
    out = defaultdict(list)
    for c in db.categories:
        if c['name'].startswith(tree + '/Animations'):
            for r in c['records']:
                v = db.expanded(r)
                p = [[norm(x) for x in (v[f] if isinstance(v[f], list) else [v[f]])] for f in FIELDS]
                for a in v['Animation'] if isinstance(v['Animation'], list) else [v['Animation']]:
                    if isinstance(a, dict) and a.get('name'):
                        out[a['name']].append(p)
    return out


def load(usrdir):
    f = files(usrdir)
    read = lambda p: ltar.data(f[p][0], *f[p][1])
    blob, db = read('database_anim/anim.anmtree'), open_db(usrdir, 'database_anim/anim.gamedb')
    trees = {k: Tree(bytes(blob), n).align(wanted(db, n)) for k, n in (('lower', 'Player_Lower'), ('upper', 'Player_Upper'))}
    names = None
    for body in BODIES:
        have = set()
        for p in f:
            if p.startswith(f'models/char/anim_3p/{body}/') and p.endswith('.mdl') and '_ui' not in p:
                have |= {x.decode() for x in re.findall(rb'mp[A-Za-z0-9_]{2,40}', bytes(read(p)))}
        names = have if names is None else names & have
    return trees, names


def main():
    usrdir = sys.argv[1]
    trees, have = load(usrdir)
    if sys.argv[2] == '--list':
        rx = sys.argv[4] if len(sys.argv) > 4 else '.'
        for node, name, p in trees[sys.argv[3]]:
            line = f"{node} {name}{'' if name in have else ' (not on every body)'} " + (
                ' '.join(f'{k}={v}' for k, v in p.items() if v not in ('Any', 'None')) if p else '(no properties)')
            if re.search(rx, line):
                print(line)
        return 0

    out_path = Path(sys.argv[2])
    weapons_path = Path(sys.argv[sys.argv.index('--weapons') + 1]) if '--weapons' in sys.argv else out_path.parent / 'weapons.json'

    def pick(tree, posture, **want):
        """The first animation other players see for these properties: exact ones before 'Any'."""
        found = []
        for node, name, p in trees[tree]:
            if not p or name not in have or p['Client'] == 'CLIENT_Local' or p['MMod'] not in ('Any', 'None') or p['Posture'] not in (posture, 'Any'):
                continue
            want_all = {'WPos': 'None', **want} if tree == 'upper' else want
            if all(p[k] == v or (p[k] == 'Any' and v != 'None') or (v == 'None' and p[k] == 'Any') for k, v in want_all.items()):
                found.append((sum(p[k] != v for k, v in want_all.items()), node, name))
        return [min(found)[2], min(found)[1]] if found else None

    lower = {'stand': {}, 'crouch': {}}
    for key, move, extra in (('walk', 'MOV_Walk', {}), ('run', 'MOV_Run', {}), ('sprint', 'MOV_Sprint', {})):
        lower['stand'][key] = {}
        for d, short in DIRS.items():
            a = (pick('lower', 'POS_Stand', Movement=move, MDir=d, MSpeed='MSPD_Fast') if key == 'run' else None) or pick('lower', 'POS_Stand', Movement=move, MDir=d, **extra)
            if a:
                lower['stand'][key][short] = a
    lower['crouch']['walk'] = {short: a for d, short in DIRS.items() if (a := pick('lower', 'POS_Crouch', Movement='MOV_Walk', MDir=d))}
    lower['stand']['idle'] = pick('lower', 'POS_Stand', Movement='MOV_Idle', MDir='Any')
    lower['crouch']['idle'] = pick('lower', 'POS_Crouch', Movement='MOV_Idle', MDir='Any')
    lower['stand']['jump'] = pick('lower', 'POS_Stand', Movement='MOV_Jump', MDir='Any')
    lower['stand']['fall'] = pick('lower', 'POS_Stand', Movement='MOV_Fall', MDir='Any')

    states = {
        'aim': dict(Action='None', Movement='MOV_Idle'), 'aim_run': dict(Action='None', Movement='MOV_Run'),
        'sprint': dict(Action='None', Movement='MOV_Sprint', WPos='WPOS_Down'),
        'sight': dict(Action='None', Movement='MOV_Idle', WPos='WPOS_Up'),
        'fire': dict(Action='ACT_Fire', Movement='MOV_Idle'), 'fire_run': dict(Action='ACT_Fire', Movement='MOV_Run'),
        'fire_sight': dict(Action='ACT_Fire', Movement='MOV_Idle', WPos='WPOS_Up'),
        'reload': dict(Action='ACT_Reload', Movement='MOV_Idle'), 'select': dict(Action='ACT_Select', Movement='MOV_Idle')}
    names = json.loads(weapons_path.read_text())['weapons']
    siren = open_db(usrdir, 'database/siren.gamedb')
    recs = {r: v for _, r, v in siren.find('^Arsenal/Weapons$')}
    defaults = {r: v for _, r, v in siren.find('^Arsenal/Weapons/Default$')}
    acc = {r: v for _, r, v in siren.find('^Arsenal/WeaponAccuracy$')}
    weapon_anim, accuracy, upper = [], [], {}
    for n in names:
        d = defaults.get(str(recs.get(n, {}).get('default') or '').split('/')[-1])
        prop = d and d.get('AnimationProperty')
        weapon_anim.append(prop if isinstance(prop, str) and prop.startswith('WEAP_') else None)
        a = d and acc.get(str(d.get('WeaponAccuracy') or '').split('/')[-1])
        if a:
            st = a['StanceMovement']
            accuracy.append({
                'cone': a['ShotPerturbBaseAngles'], 'aimed': a['Aiming']['ShotPerturbAnglesMult'],
                'still': st['StandStillShotPerturbMult'], 'walk': st['StandWalkShotPerturbMult'], 'run': st['StandRunShotPerturbMult'],
                'air': st['StandJumpShotPerturbMult'], 'crouch_still': st['CrouchStillShotPerturbMult'], 'crouch_walk': st['CrouchWalkShotPerturbMult'],
                'up_per_s': a['ShotPerturbIncreaseRate'], 'down_per_s': a['ShotPerturbDecreaseRate']})
        else:
            accuracy.append(None)
    for prop in sorted({p for p in weapon_anim if p}):
        s = {}
        for posture, key in (('POS_Stand', 'stand'), ('POS_Crouch', 'crouch')):
            got = {k: a for k, w in states.items() if (a := pick('upper', posture, Weapon=prop, **w))}
            if 'aim' in got:
                s[key] = got
        if 'stand' in s:
            upper[prop] = s
    out = {
        'source': 'GameDataTools gci/bodytables.py from the 1.06 title update (database_anim/anim.anmtree, Anim.gamedb) and Siren.gamedb',
        'what': 'lower / upper: [animation, animation-tree node id] for what other players see (CLIENT_NonLocal), by posture and state; '
                'lower walk, run and sprint by direction (F, FR, R, BR, B, BL, L, FL). weapon_anim: each arsenal index\'s animation set (upper key). '
                'accuracy, by arsenal index: cone = the hip cone\'s [least, most] degrees, aimed = what aiming multiplies them by, and the bloom each '
                'stance goes to (0..1 of the way from least to most) and how fast a second [data; that the console\'s bloom works so is a guess from the names].',
        'lower': lower, 'upper': upper, 'weapon_anim': weapon_anim, 'accuracy': accuracy}
    out_path.write_text(json.dumps(out, indent=1) + '\n')
    print(f'{len(upper)} weapon sets; missing states: ' + str({p: [k for k in states if k not in s['stand']] for p, s in upper.items() if len(s['stand']) < len(states)}))
    return 0


if __name__ == '__main__':
    sys.exit(main())
