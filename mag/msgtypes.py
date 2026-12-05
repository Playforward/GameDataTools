#!/usr/bin/env python3
"""Message type ids of one MAG build, read from its code.

  msgtypes.py scan <mage_g.elf> [<EBOOT.elf>] > build.json
  msgtypes.py merge <build.json>... > Plugin.Medius/Extensions/Mag/Data/mag-message-types.json
  msgtypes.py diff <old.json> <new.json>       classes whose id changed, appeared or went

`scan` reads, from each ELF:

- **protocol** and **build**: the global NetClientImpl::CheckNetworkProtocol
  compares against, found through the code that logs "network protocol
  mismatch" (1.00 only; 2.x strips it) or formats the replay file name
  ("replay_%s_protocol_%d_..."), and the `ABmagprod<n>` build string.
- **classes**: every zNetwork message class with the type its constructor
  gives it. A constructor passes the type to the NetMessage base
  constructor (`li r4, TYPE; ... bl base`) and then stores the class's
  vtable, loaded through the TOC (docs/RE-METHODS.md, "Message type ->
  class"). The base constructor is found as the call target that most
  vtable loads follow. Each call to it with `li r4` belongs to the
  most-derived message class (by the RTTI base pointers) whose vtable is
  loaded before the function returns or starts the next message: abstract
  bases (NetPluginClientMessage, NetMessagePing) are stored first and
  overwritten by the derived vtable. Vtables are named by
  their RTTI. A class whose constructor calls another message constructor
  instead of the base (e.g. MagNetMessageCharacterListResponse) gets that
  one's type, with `via`. A class built with more than one type keeps the
  one from the function that calls the base constructor soonest (its own
  constructor), with all of them in `types` and `ambiguous: true`.
- **kernel**: transport messages that have no class (the client builds
  them by hand). Their ids are the NetMessageType enum's; `scan` checks
  that the game-connection dispatcher (found by its `type - 5` jump table
  below 0x1F4) handles the same cases, and records its address.

Run `scan` on each build, then `merge` the results into the table both
server plugins embed. Never commit the ELFs.
"""
import json, os, re, struct, sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ppc import Elf  # noqa: E402
import numpy as np  # noqa: E402

NAMESPACES = ('N8zNetwork',)

# Transport (kernel) messages without a class. The first block of the
# NetMessageType enum; ids [C] from the 1.00 client: senders and handlers
# listed in the MAG server's protocol notes ("Message ids"). Hello/ProtocolInfo/KeepAlive
# have classes too and are cross-checked against them.
KERNEL = {
    'Hello': 0x01, 'ProtocolInfo': 0x02, 'KeepAlive': 0x03,
    'ClientClaimReservation': 0x04, 'ClientGameInfo': 0x05, 'ClientReady': 0x06,
    'ClientEnterGame': 0x07, 'FieldUpdate': 0x08, 'CorrectionAck': 0x09,
    'NetTimeRequest': 0x0B, 'NetTimeResponse': 0x0C, 'PluginId': 0x11,
}
# Cases of the game-connection dispatcher (1.00 0x1be88c) that have a handler,
# by type: ClientGameInfo, FieldUpdate, 0x0A, JoinGameUpdate, 0x2C.
GAME_DISPATCH_CASES = [0x05, 0x08, 0x0A, 0x14, 0x2C]


def short_name(mangled):
    """N8zNetwork30NetMessageCharacterListRequestE -> NetMessageCharacterListRequest."""
    m = re.fullmatch(r'N(\d+)(\w+?)(\d+)(\w+)E', mangled)
    if not m or len(m.group(2)) != int(m.group(1)) or len(m.group(4)) != int(m.group(3)):
        return None
    return m.group(4)


def simm(x):
    v = x & 0xffff
    return v - 0x10000 if v >= 0x8000 else v


class Scan:
    def __init__(self, path):
        self.e = Elf(path)
        self.e.path = path
        self.T = self.e.T

    def vtables(self):
        """vtable address -> class short name, for message classes."""
        out = {}
        for ns in NAMESPACES:
            for full, vt in self.e.vtables(ns):
                name = short_name(full)
                if name and ('Message' in name or name.startswith('Net')) and not name.startswith('NetClientState'):
                    out[vt] = name
        return out

    def parents(self, name):
        """The RTTI base classes of a class (single inheritance: __si_class_type_info's third word)."""
        out = []
        ti = self.typeinfo.get(name)
        while ti:
            base = self.e.u32(ti + 8)
            nm = self.e.u32(base + 4) if base and self.e.v2o(base) is not None else None
            full = self.e.cstr(nm) if nm and self.e.v2o(nm) is not None else None
            if not full or not (full[:1] == 'N' and full.endswith('E')):
                break
            out.append(short_name(full))
            ti = base
        return out

    def most_derived(self, names):
        """The class the others are all bases of; abstract bases are stored first and overwritten."""
        for n in names:
            if all(o == n or o in self.parents(n) for o in names):
                return n
        return names[-1] if names else None

    def toc_loads(self, values):
        """Code sites that load one of `values` from the TOC: [(addr, value, reg)]."""
        T, e = self.T, self.e
        lw = np.nonzero(((T >> 26) == 32) & (((T >> 16) & 31) == 2))[0]
        out = []
        for k in lw:
            a = e.tva + 4 * int(k)
            v = e.u32(e.toc_at(a) + simm(int(T[k])))
            if v in values:
                out.append((a, v, (int(T[k]) >> 21) & 31))
        return out

    def bl_target(self, a):
        x = self.e.word(a)
        if x >> 26 != 18 or not x & 1:
            return None
        li = x & 0x3fffffc
        if li & 0x2000000:
            li -= 0x4000000
        return self.e.resolve(a + li)

    def call_before(self, a, window=48):
        """The nearest bl before a, within the function."""
        for j in range(1, window):
            b = a - 4 * j
            x = self.e.word(b)
            if x == 0x4e800020 or (x >> 16) == 0xf821:   # blr / stdu prologue
                return None
            if self.bl_target(b) is not None:
                return b
        return None

    def r4_imm_before(self, call, window=16):
        """The `li r4, imm` that sets the call's second argument, if any."""
        for j in range(1, window):
            b = call - 4 * j
            x = self.e.word(b)
            # the scheduler may hoist the li above the prologue's stdu, so only blr ends the search
            if x == 0x4e800020 or self.bl_target(b) is not None:
                return None
            rd = (x >> 21) & 31
            if x >> 26 == 14 and rd == 4 and ((x >> 16) & 31) == 0:
                return simm(x) & 0xffff
            if rd == 4 and x >> 26 in (14, 15, 24, 25, 32, 34, 40, 58):
                return None          # r4 set some other way
            if x >> 26 == 31 and ((x >> 16) & 31) == 4 and ((x >> 1) & 0x3ff) == 444:
                return None          # mr r4, rX
        return None

    def classes(self):
        vts = self.vtables()
        self.typeinfo = {name: self.e.u32(vt - 4) for vt, name in vts.items()}
        loads = sorted(self.toc_loads(set(vts)))
        load_at = {a: vts[v] for a, v, _ in loads}
        # the base constructor: the call most often found just before a vtable load
        targets = Counter(self.bl_target(c) for c in (self.call_before(a) for a, _, _ in loads) if c is not None)
        base = targets.most_common(1)[0][0]
        isbl, tgt = self.e.bl_targets()
        cands = [int(t) for t in np.unique(tgt[isbl]) if self.e.resolve(int(t)) == base]
        base_calls = [self.e.tva + 4 * int(i) for i in np.nonzero(isbl & np.isin(tgt, cands))[0]]
        ids = defaultdict(set)
        ctor = {}
        for c in base_calls:
            t = self.r4_imm_before(c)
            if t is None:
                continue
            # the class is the last message vtable loaded before the object is
            # done: the function returns, or the next message is started
            seen = []
            for j in range(1, 160):
                a = c + 4 * j
                x = self.e.word(a)
                if x == 0x4e800020 or self.bl_target(a) == base:
                    break
                if a in load_at and load_at[a] not in seen:
                    seen.append(load_at[a])
            last = self.most_derived(seen)
            if last:
                ids[last].add(t)
                f = self.e.start(c)
                # a class's own constructor calls the base right away; a type
                # seen deep inside some other function is a weaker reading
                if last not in ctor or c - f < ctor[last][1]:
                    ctor[last] = (t, c - f, hex(f))
        # a constructor that calls another message's constructor inherits its type
        ctor_of = defaultdict(set)
        for k, (_, _, f) in ctor.items():
            ctor_of[int(f, 16)].add(k)
        via = {}
        for a, v, _ in loads:
            name = vts[v]
            if name in ids:
                continue
            c = self.call_before(a)
            parents = ctor_of.get(self.bl_target(c), set()) if c is not None else set()
            parents = [p for p in parents if p != name and len(ids[p]) == 1 and name not in self.parents(p)]
            if len(parents) == 1:
                via[name] = parents[0]
        out = {}
        for name in sorted(set(ids) | set(via)):
            if name in via:
                out[name] = {'type': next(iter(ids[via[name]])), 'via': via[name]}
                continue
            s = sorted(ids[name])
            if not s:
                continue
            entry = {'type': ctor[name][0], 'ctor': ctor[name][2]}
            if len(s) > 1:
                entry['ambiguous'] = True
                entry['types'] = s
            out[name] = entry
        return out, hex(base)

    def protocol(self):
        """The protocol global CheckNetworkProtocol compares the server's against."""
        refs = []
        for text in ('NetClientImpl::CheckNetworkProtocol: network protocol mismatch; local=%d remote=%d',
                     'replay_%s_protocol_%d_%d%02d%02d_%02d-%02d.bin', 'replay_%s_protocol_%d_'):
            refs += self.e.string_refs(text)[1]
        cands = Counter()
        for r in refs:
            f = self.e.start(r)
            for a in range(f, r + 0x200, 4):
                x = self.e.word(a)
                if x >> 26 == 32 and ((x >> 16) & 31) == 2:
                    g = self.e.u32(self.e.toc_at(a) + simm(x))
                    val = self.e.u32(g) if g else None
                    if val and 1000 <= val < 10000:
                        cands[(g, val)] += 1
        if not cands:
            return None, None
        (g, val), _ = cands.most_common(1)[0]
        return val, hex(g)

    def build(self):
        m = re.search(rb'ABmagprod\d+', self.e.b)
        return m.group().decode() if m else None

    def game_dispatcher(self):
        """The game-connection dispatcher: cmplwi 0x1f3, addi rX, type, -5, cmplwi bound, jump table."""
        T, e = self.T, self.e
        for k in np.nonzero(((T >> 26) == 10) & ((T & 0xffff) == 0x1f3))[0]:
            for j in range(1, 4):
                x = int(T[k + j])
                if x >> 26 == 14 and simm(x) == -5:
                    for jj in range(j + 1, j + 4):
                        y = int(T[k + jj])
                        if y >> 26 == 10:
                            n = (y & 0xffff) + 1
                            tab = self.jump_table(e.tva + 4 * int(k + jj))
                            if tab:
                                return e.start(e.tva + 4 * int(k)), self.handled_cases(tab, n, 5)
        return None, None

    def jump_table(self, a):
        """The table of the bctr after the bound check at a (falling through, or at a `ble` target)."""
        x = self.e.word(a + 4)
        if x >> 26 == 16:                           # bc: the in-range case may be the branch
            bd = x & 0xfffc
            t = self.jump_table_at(a + 4 + (bd - 0x10000 if bd & 0x8000 else bd) - 4)
            if t:
                return t
        return self.jump_table_at(a)

    def jump_table_at(self, a):
        for j in range(1, 12):
            b = a + 4 * j
            x = self.e.word(b)
            if x == 0x4e800420:                     # bctr
                for jj in range(1, 10):
                    y = self.e.word(b - 4 * jj)
                    if y >> 26 == 32 and ((y >> 16) & 31) == 2:
                        return self.e.u32(self.e.toc_at(b) + simm(y))
        return None

    def handled_cases(self, tab, n, bias):
        targets = []
        for i in range(n):
            off = struct.unpack('>i', struct.pack('>I', self.e.u32(tab + 4 * i)))[0]
            targets.append(tab + off)
        default = Counter(targets).most_common(1)[0][0]
        return [i + bias for i, t in enumerate(targets) if t != default]

    def run(self):
        classes, base = self.classes()
        protocol, glob = self.protocol()
        disp, cases = self.game_dispatcher()
        return {'elf': os.path.basename(self.e.path), 'build': self.build(), 'protocol': protocol,
                'protocolGlobal': glob, 'messageBaseCtor': base,
                'gameDispatcher': hex(disp) if disp else None, 'gameDispatcherCases': cases,
                'classes': classes}


def scan(paths):
    parts = [Scan(p).run() for p in paths]
    game = parts[0]
    if game['gameDispatcherCases'] != GAME_DISPATCH_CASES:
        sys.exit(f"{game['elf']}: game dispatcher {game['gameDispatcher']} handles {game['gameDispatcherCases']}, "
                 f"expected {GAME_DISPATCH_CASES}; the kernel ids need re-checking")
    kernel = dict(KERNEL)
    for cls, k in (('NetMessageHello', 'Hello'), ('NetMessageProtocolInfo', 'ProtocolInfo'), ('NetMessageKeepAlive', 'KeepAlive')):
        got = game['classes'].get(cls, {}).get('type')
        if got != kernel[k]:
            sys.exit(f'{cls} is {got} in {game["elf"]}, the kernel table says {kernel[k]}')
    return {'build': game['build'], 'protocol': game['protocol'], 'protocolGlobal': game['protocolGlobal'],
            'gameDispatcher': game['gameDispatcher'],
            # the ones with a class are listed (and were checked) there
            'kernel': {k: v for k, v in kernel.items() if k not in ('Hello', 'ProtocolInfo', 'KeepAlive')},
            'executables': {p['elf']: {k: p[k] for k in ('build', 'protocol', 'protocolGlobal', 'messageBaseCtor')} for p in parts},
            # the game's classes win over the launcher's (it only adds the patch check)
            'classes': {**{k: {**v, 'elf': p['elf']} for p in reversed(parts) for k, v in p['classes'].items()}}}


def merge(paths):
    versions = [json.load(open(p)) for p in paths]
    versions.sort(key=lambda v: v['protocol'])
    return {'source': 'mag/msgtypes.py scan of each build\'s mage_g.elf and EBOOT.elf (message constructors, RTTI)',
            'versions': versions}


def diff(a, b):
    ca, cb = a['classes'], b['classes']
    for k in sorted(set(ca) | set(cb), key=lambda k: cb.get(k, ca.get(k))['type']):
        ta, tb = ca.get(k, {}).get('type'), cb.get(k, {}).get('type')
        if ta != tb:
            print(f"{'-' if ta is None else hex(ta):>6} {'-' if tb is None else hex(tb):>6}  {k}")


def main():
    cmd, args = sys.argv[1], sys.argv[2:]
    if cmd == 'scan':
        json.dump(scan(args), sys.stdout, indent=1)
    elif cmd == 'merge':
        json.dump(merge(args), sys.stdout, indent=1)
    elif cmd == 'diff':
        diff(json.load(open(args[0])), json.load(open(args[1])))
    else:
        sys.exit(__doc__)
    print()


if __name__ == '__main__':
    main()
