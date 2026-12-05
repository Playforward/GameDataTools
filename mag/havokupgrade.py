#!/usr/bin/env python3
"""Make MAG's pre-6.5 Havok packfiles loadable by patch 2.x's mage_g.

  havokupgrade.py scan  <dir>                         packfiles per Havok version, and the old ones' classes
  havokupgrade.py check <mage_g-1.00.elf> <file.zrb>  what 1.00's version updaters do to each old class
  havokupgrade.py fix   <mage_g-1.00.elf> <in.zrb> <out.zrb> [--skip]
                        (--skip: leave a packfile it can't convert as it is, and say why)

Why: 1.00's mage_g carries Havok's version updaters from 3.3.0 to 6.5.0-r1;
patch 2.12's keeps none for 6.x below 6.5.0-r1 (only the version strings
4.0.0-b1, 5.0.0, 5.1.0, 6.5.0-r1 remain), so a 6.0/6.1 packfile makes its
loader return no class registry and the game reads address 0 (2.12 crash at
0x171448, called from 0xe90f3c with "hkRootLevelContainer"). The 1.00 disc's
main.psarc has five such packfiles; retail 2.x replaced them
through its DLS download, which isn't archived.

What `fix` does, per packfile older than 6.5.0-r1, without changing any size
(a .zrb bundle holds many packfiles at fixed offsets):

- For each class in `__classnames__` it looks up 1.00's version updater
  entry for that (class, signature): the ClassAction tables are
  {u32 oldSignature, u32 newSignature, u32 flags, char* name, func*}
  (e.g. hkMemoryResourceContainer 0xec536340 -> 0x93561016, flags 8 =
  copy members by name, at 0x1ab542c) [C]. A class with no entry, or one
  whose entry keeps the signature (flags 0x20, e.g. hkRootLevelContainer at
  0x1ab4a90 and hkxNode: they hold variants/pointers to follow), is
  unchanged up to 6.5.
- A changed class is handled only if every object of it is empty (no
  pointer fixups out of it, no non-zero words besides hkArray's
  capacity-and-flags) and only the root-level container refers to it: its
  NamedVariant is removed from hkRootLevelContainer (later variants move
  up, fixups follow) and its object entry dropped from the virtual fixups.
  Anything else is refused.
- The version label ("Havok-6.x.0-r1", 16 bytes at header +0x28) becomes
  "Havok-6.5.0-r1". The file version (6) and layout are the same.

Packfile layout (Havok 6.x, big-endian, 32-bit pointers): 0x40-byte header
(magic 57E0E057 10C0C010, userTag, fileVersion, layout[4], numSections,
contents section/offset, contents classname section/offset, version[16],
flags, pad), then 0x30 bytes per section (tag[20], absoluteDataStart, and
the local/global/virtual fixup, exports, imports and end offsets relative
to it). Local fixups are (src, dst) pairs in the section, global ones
(src, dstSection, dst), virtual ones (objectOffset, classnameSection,
classnameOffset); unused entries are 0xFFFFFFFF.
"""
import os, struct, sys

MAGIC = bytes.fromhex('57e0e05710c0c010')
TARGET = b'Havok-6.5.0-r1'
VERSION_COPY = 8          # hkVersionRegistry flag seen on the 6.0 -> 6.5 entries


class Section:
    def __init__(self, pack, i):
        o = pack.base + 0x40 + i * 0x30
        self.header = o
        self.tag = pack.d[o:o + 20].split(b'\0')[0].decode()
        (self.start, self.local, self.glob, self.virt, self.exports, self.imports, self.end) = \
            struct.unpack('>7I', pack.d[o + 20:o + 48])
        self.abs = pack.base + self.start


class Pack:
    def __init__(self, d, base):
        self.d, self.base = d, base
        self.nsec = struct.unpack('>i', d[base + 0x14:base + 0x18])[0]
        self.version = bytes(d[base + 0x28:base + 0x38]).split(b'\0')[0].decode()
        self.secs = [Section(self, i) for i in range(self.nsec)]

    def section(self, tag):
        return next(i for i, s in enumerate(self.secs) if s.tag == tag)

    def table(self, s, kind):
        lo, hi, width = {'local': (s.local, s.glob, 2), 'global': (s.glob, s.virt, 3),
                         'virtual': (s.virt, s.exports, 3)}[kind]
        raw = self.d[s.abs + lo:s.abs + hi]
        rows = [struct.unpack('>%dI' % width, raw[i:i + 4 * width]) for i in range(0, len(raw) - 4 * width + 1, 4 * width)]
        return [r for r in rows if r[0] != 0xffffffff], (s.abs + lo, hi - lo, width)

    def write_table(self, where, rows):
        start, length, width = where
        out = b''.join(struct.pack('>%dI' % width, *r) for r in rows)
        if len(out) > length:
            raise ValueError('fixup table grew')
        self.d[start:start + length] = out + b'\xff' * (length - len(out))

    def classnames(self):
        s = self.secs[self.section('__classnames__')]
        out, p, end = {}, s.abs, s.abs + s.local
        while p + 5 <= end and self.d[p + 4] == 0x09:
            e = self.d.index(b'\0', p + 5)
            out[p + 5 - s.abs] = (self.d[p + 5:e].decode(), struct.unpack('>I', self.d[p:p + 4])[0])
            p = e + 1
        return out


def packs(d):
    i = d.find(MAGIC)
    while i >= 0:
        yield Pack(d, i)
        i = d.find(MAGIC, i + 8)


class Updaters:
    """1.00's ClassAction entries, by (class name, old signature)."""
    def __init__(self, elf):
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from ppc import Elf
        self.e = Elf(elf)

    def action(self, name, sig):
        b, e = self.e.b, self.e
        pat = struct.pack('>I', sig)
        i = b.find(pat)
        while i >= 0:
            v = e.o2v(i)
            if v is not None:
                new, flags, nameptr, func = (e.u32(v + 4), e.u32(v + 8), e.u32(v + 12), e.u32(v + 16))
                if nameptr and e.v2o(nameptr) is not None and e.cstr(nameptr) == name:
                    return {'at': v, 'new': new, 'flags': flags, 'func': func}
            i = b.find(pat, i + 1)
        return None


def objects(p, si):
    """Object offsets in a section and their class names, from the virtual fixups."""
    names = p.classnames()
    rows, _ = p.table(p.secs[si], 'virtual')
    return {src: names[off][0] for src, sec, off in rows}


def pointer_at(p, si, off):
    s = p.secs[si]
    for src, dst in p.table(s, 'local')[0]:
        if src == off:
            return si, dst
    for src, sec, dst in p.table(s, 'global')[0]:
        if src == off:
            return sec, dst
    return None


def empty_object(p, si, off, end):
    """No pointer leaves it and every word is zero, or a hkArray capacity-and-flags word (0x80000000 | 0x40000000 | 0)."""
    s = p.secs[si]
    if any(off <= src < end for src, _ in p.table(s, 'local')[0]) or any(off <= r[0] < end for r in p.table(s, 'global')[0]):
        return False
    words = struct.unpack('>%dI' % ((end - off) // 4), p.d[s.abs + off:s.abs + end - (end - off) % 4])
    return all(w in (0, 0xc0000000, 0x80000000) for w in words[1:])


def drop_root_variant(p, si, target):
    """Removes the NamedVariant whose object is `target` from the root-level container."""
    s = p.secs[si]
    objs = objects(p, si)
    root = next(o for o, n in objs.items() if n == 'hkRootLevelContainer')
    arr = pointer_at(p, si, root)
    count = struct.unpack('>i', p.d[s.abs + root + 4:s.abs + root + 8])[0]
    if not arr or arr[0] != si:
        raise ValueError('root variants not in the data section')
    a = arr[1]
    k = next((i for i in range(count) if pointer_at(p, si, a + 16 * i + 8) == (si, target)), None)
    if k is None:
        raise ValueError('object is not a root variant')
    lo, hi = a + 16 * k, a + 16 * count
    p.d[s.abs + lo:s.abs + hi - 16] = p.d[s.abs + lo + 16:s.abs + hi]
    p.d[s.abs + hi - 16:s.abs + hi] = b'\0' * 16
    p.d[s.abs + root + 4:s.abs + root + 8] = struct.pack('>i', count - 1)

    def move(src):
        if lo <= src < lo + 16:
            return None
        return src - 16 if lo + 16 <= src < hi else src
    local, where = p.table(s, 'local')
    p.write_table(where, [(m, dst) for src, dst in local if (m := move(src)) is not None])
    glob, where = p.table(s, 'global')
    p.write_table(where, [(m, sec, dst) for src, sec, dst in glob if (m := move(src)) is not None])
    virt, where = p.table(s, 'virtual')
    p.write_table(where, [r for r in virt if r[0] != target])
    return k


def fix(updaters, data, log=print, skip=False):
    """Converts every old packfile; with skip, one it can't convert is left as it is and reported."""
    d = bytearray(data)
    changed, skipped = 0, []
    for p in list(packs(d)):
        if not p.version.startswith('Havok-') or p.version == TARGET.decode():
            continue
        if skip:
            trial = bytearray(d)
            try:
                fix_one(updaters, Pack(trial, p.base), lambda *_: None)
            except ValueError as error:
                skipped.append((p.base, p.version, str(error)))
                log(f'  @{p.base:#x} {p.version}: skipped, {error}')
                continue
        fix_one(updaters, p, log)
        changed += 1
    return bytes(d), changed, skipped


def fix_one(updaters, p, log):
    d = p.d
    if True:
        si = p.section('__data__')
        objs = objects(p, si)
        order = sorted(objs)
        for off, (name, sig) in p.classnames().items():
            act = updaters.action(name, sig)
            if act is None or act['new'] == sig:
                continue        # unchanged (flag 0x20 entries keep the signature: only their pointers are followed)
            if act['func'] or act['flags'] != VERSION_COPY:
                raise ValueError(f'{p.version} {name} {sig:#x}: updater needs a conversion function ({act})')
            for o in [o for o, n in objs.items() if n == name]:
                nxt = next((x for x in order if x > o), p.secs[si].local)
                if not empty_object(p, si, o, nxt):
                    raise ValueError(f'{name} at {o:#x} is not empty; a real member copy is needed')
                k = drop_root_variant(p, si, o)
                log(f'  @{p.base:#x} {p.version}: dropped empty {name} ({sig:#x} -> {act["new"]:#x}, updater {act["at"]:#x}), root variant {k}')
        log(f'  @{p.base:#x} {p.version} -> {TARGET.decode()}')
        d[p.base + 0x28:p.base + 0x38] = TARGET.ljust(16, b'\0')


def main():
    cmd, args = sys.argv[1], sys.argv[2:]
    if cmd == 'scan':
        from collections import Counter
        count = Counter()
        for dp, _, fs in os.walk(args[0]):
            for f in fs:
                d = open(os.path.join(dp, f), 'rb').read()
                for p in packs(d):
                    count[p.version] += 1
                    if p.version != TARGET.decode():
                        print(f'{os.path.join(dp, f)} @{p.base:#x} {p.version}:',
                              ', '.join(f'{n} {s:#x}' for n, s in p.classnames().values()))
        print(dict(count))
    elif cmd == 'check':
        u = Updaters(args[0])
        for p in packs(open(args[1], 'rb').read()):
            if p.version == TARGET.decode():
                continue
            print(f'@{p.base:#x} {p.version}')
            for name, sig in p.classnames().values():
                a = u.action(name, sig)
                print(f'   {name:32} {sig:#010x} ' + ('unchanged' if a is None else
                      f"-> {a['new']:#010x} flags {a['flags']:#x} func {a['func']:#x} (entry {a['at']:#x})"))
    elif cmd == 'fix':
        skip = '--skip' in args
        args = [a for a in args if a != '--skip']
        u = Updaters(args[0])
        out, n, skipped = fix(u, open(args[1], 'rb').read(), skip=skip)
        os.makedirs(os.path.dirname(os.path.abspath(args[2])), exist_ok=True)
        open(args[2], 'wb').write(out)
        print(f'{args[1]}: {n} packfile(s) relabelled' + (f', {len(skipped)} left as they were' if skipped else ''))
    else:
        sys.exit(__doc__)


if __name__ == '__main__':
    main()
