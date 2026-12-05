#!/usr/bin/env python3
"""Helpers for the decrypted MAG PPC64 ELFs (big-endian, 32-bit pointers).

Usage as a CLI:
  ppc.py <elf> str <text>...        code that loads a C string (via the TOC, optionally + addi)
  ppc.py <elf> refs <value>...      code that loads a value (e.g. a vtable or global) via the TOC
  ppc.py <elf> calls <addr>...      bl call sites of a function (direct, or through a TOC-switch stub)
  ppc.py <elf> start <addr>...      start of the function containing an address (stdu prologue scan)
  ppc.py <elf> layout <addr>[:n]... bit-stream read/write calls of a (de)marshal function
  ppc.py <elf> rtti <vtable>...     class name and first entries of a vtable
  ppc.py <elf> vtables <Name>...    vtables whose RTTI name contains Name, with their entries
  ppc.py <elf> dis <addr> [n]       rizin disassembly with TOC loads resolved to strings/RTTI
"""
import bisect, re, struct, subprocess, sys
import numpy as np

READERS = {0x12de84: 'R_u32', 0x12dcd4: 'W_u32', 0x12e41c: 'R_bool', 0x12e4c8: 'R_u16',
           0x12e530: 'R_32b', 0xed1d40: 'R_string', 0x12deec: 'R_u8', 0x12dbfc: 'W_32b',
           0x12d718: 'W_bool', 0x12dd40: 'W_u16', 0x12db24: 'W_u8', 0x12df58: 'W_u8b',
           0x12e1c8: 'R_u8b', 0x1550e4: 'R_envelope', 0x155270: 'W_envelope',
           0x154ecc: 'R_transid', 0x154f00: 'W_transid', 0x12e2fc: 'R_shortstr'}


class Elf:
    def __init__(self, path):
        self.b = b = open(path, 'rb').read()
        phoff = struct.unpack('>Q', b[0x20:0x28])[0]
        n = struct.unpack('>H', b[0x38:0x3a])[0]
        self.segs = [struct.unpack('>IIQQQQQQ', b[phoff + i * 56:phoff + i * 56 + 56]) for i in range(n)]
        _, _, self.toff, self.tva, _, self.tsz, _, _ = self.segs[0]
        _, _, self.doff, self.dva, _, self.dsz, _, _ = self.segs[1]
        self.T = np.frombuffer(b[self.toff:self.toff + self.tsz - self.tsz % 4], dtype='>u4').astype(np.int64)
        D = np.frombuffer(b[self.doff:self.doff + self.dsz - self.dsz % 8], dtype='>u4').astype(np.int64)
        f, t = D[:-1], D[1:]
        m = (f >= self.tva) & (f < self.tva + self.tsz) & (t >= self.dva) & (t < self.dva + self.dsz) & (f % 4 == 0)
        pairs = sorted(set(zip(f[m].tolist(), t[m].tolist())))
        self.opd_code = [p[0] for p in pairs]
        self.opd_toc = [p[1] for p in pairs]

    # address helpers
    def v2o(self, v):
        for t, fl, off, va, pa, fs, ms, al in self.segs:
            if t == 1 and va <= v < va + fs:
                return off + v - va

    def o2v(self, o):
        for t, fl, off, va, pa, fs, ms, al in self.segs:
            if t == 1 and off <= o < off + fs:
                return va + o - off

    def u32(self, v):
        o = self.v2o(v)
        return struct.unpack('>I', self.b[o:o + 4])[0] if o is not None else None

    def cstr(self, v):
        o = self.v2o(v)
        if o is None:
            return None
        e = self.b.find(b'\0', o)
        return self.b[o:e].decode('latin1') if e != -1 else None

    def word(self, a):
        return int(self.T[(a - self.tva) // 4])

    def toc_at(self, a):
        i = bisect.bisect_right(self.opd_code, a) - 1
        return self.opd_toc[max(i, 0)]

    def rtti(self, vt):
        ti = self.u32(vt - 4)
        p = self.u32(ti + 4) if ti else None
        s = self.cstr(p) if p else None
        return s if s and s[:1] == 'N' and s.endswith('E') else None

    # code analysis
    def resolve(self, t):
        """Follows a TOC-switch stub (std r2; addis; addi; b target) to its target."""
        if not (self.tva <= t < self.tva + self.tsz - 16):
            return t
        w = [self.word(t + 4 * k) for k in range(4)]
        if w[0] == 0xf8410028 and w[3] >> 26 == 18:
            li = w[3] & 0x3fffffc
            if li & 0x2000000:
                li -= 0x4000000
            return t + 12 + li
        return t

    def bl_targets(self):
        T = self.T
        isbl = ((T >> 26) == 18) & ((T & 3) == 1)
        li = T & 0x3fffffc
        li = np.where(li >= 0x2000000, li - 0x4000000, li)
        return isbl, self.tva + 4 * np.arange(len(T)) + li

    def calls(self, target):
        isbl, tgt = self.bl_targets()
        cands = [int(t) for t in np.unique(tgt[isbl]) if int(t) == target or self.resolve(int(t)) == target]
        return [self.tva + 4 * int(i) for i in np.nonzero(isbl & np.isin(tgt, cands))[0]]

    def start(self, a):
        while a > self.tva and (self.word(a) >> 16) != 0xf821:
            a -= 4
        return a

    def string_refs(self, text):
        i = self.b.find(b'\0' + text.encode() + b'\0')
        if i < 0:
            return None, []
        tv = self.o2v(i + 1)
        T = self.T
        lw = np.nonzero(((T >> 26) == 32) & (((T >> 16) & 31) == 2))[0]
        res = []
        for k in lw:
            a = self.tva + 4 * int(k)
            d = int(T[k]) & 0xffff
            d = d - 0x10000 if d >= 0x8000 else d
            v = self.u32(self.toc_at(a) + d)
            if v is None or not (tv - 0x8000 < v <= tv):
                continue
            if v == tv:
                res.append(a)
                continue
            rt = (int(T[k]) >> 21) & 31
            for j in range(1, 12):
                x = int(T[k + j])
                if x >> 26 == 14 and ((x >> 16) & 31) == rt and (x & 0xffff) == tv - v:
                    res.append(a)
                    break
        return tv, res

    def value_refs(self, tv):
        """Code that loads tv (or a nearby base plus addi) from the TOC."""
        T = self.T
        lw = np.nonzero(((T >> 26) == 32) & (((T >> 16) & 31) == 2))[0]
        res = []
        for k in lw:
            a = self.tva + 4 * int(k)
            d = int(T[k]) & 0xffff
            d = d - 0x10000 if d >= 0x8000 else d
            v = self.u32(self.toc_at(a) + d)
            if v is None or not (tv - 0x8000 < v <= tv):
                continue
            if v == tv:
                res.append(a)
                continue
            rt = (int(T[k]) >> 21) & 31
            for j in range(1, 12):
                x = int(T[k + j])
                if x >> 26 == 14 and ((x >> 16) & 31) == rt and (x & 0xffff) == tv - v:
                    res.append(a)
                    break
        return res

    def layout(self, fn, n=200):
        out = []
        last = ''
        for a in range(fn, fn + 4 * n, 4):
            x = self.word(a)
            if x == 0x4e800020 and a != fn:
                out.append((a, 'blr', ''))
                break
            op = x >> 26
            if op in (14, 32, 40, 34, 58) and ((x >> 21) & 31) == 4:
                last = f'r4 <- {"addi" if op == 14 else "load"} 0x{x & 0xffff:x}'
            if op == 31 and (x >> 1) & 0x3ff == 444 and ((x >> 16) & 31) == 4:
                last = 'r4 <- mr'
            if op == 18 and x & 1:
                li = x & 0x3fffffc
                if li & 0x2000000:
                    li -= 0x4000000
                t = self.resolve(a + li)
                out.append((a, READERS.get(t, hex(t)), last))
                last = ''
        return out

    def vtables(self, name):
        res = []
        start = 0
        while True:
            i = self.b.find(name.encode(), start)
            if i < 0:
                break
            start = i + 1
            s = self.b.rfind(b'\0', 0, i) + 1
            full = self.b[s:self.b.find(b'\0', i)].decode('latin1')
            if not (full.startswith('N') and full.endswith('E')):
                continue
            sv = self.o2v(s)
            j = self.b.find(struct.pack('>I', sv))
            while j != -1:
                ti = self.o2v(j - 4)
                k = self.b.find(struct.pack('>I', ti))
                while k != -1:
                    res.append((full, self.o2v(k) + 4))
                    k = self.b.find(struct.pack('>I', ti), k + 1)
                j = self.b.find(struct.pack('>I', sv), j + 1)
        return res

    def entries(self, vt, n=12):
        out = []
        for i in range(n):
            e = self.u32(vt + 4 * i)
            c = self.u32(e) if e else None
            out.append(hex(c) if c else '-')
        return out

    def dis(self, a, n=60):
        txt = subprocess.run(['rizin', '-q', '-a', 'ppc', '-b', '64', '-E', 'big', '-c',
                              f'e asm.bytes=false; e asm.lines=false; e asm.comments=false; pd {n} @ {a:#x}', self.path],
                             capture_output=True, text=True).stdout
        toc = self.toc_at(a)
        lines = []
        for line in txt.splitlines():
            m = re.search(r'(0x[0-9a-f]+)\s+lwz\s+r\d+, (-?0x[0-9a-f]+)\(r2\)', line)
            if m:
                v = self.u32(toc + int(m.group(2), 16))
                note = ''
                if v:
                    s = self.cstr(v)
                    r = self.rtti(v)
                    note = f' ; ->{hex(v)}' + (f' vt {r}' if r else (f" '{s[:70]}'" if s and len(s) > 3 and s.isprintable() else ''))
                line += note
            lines.append(line)
        return '\n'.join(lines)


def main():
    elf = Elf(sys.argv[1])
    elf.path = sys.argv[1]
    cmd, args = sys.argv[2], sys.argv[3:]
    if cmd == 'str':
        for text in args:
            tv, refs = elf.string_refs(text)
            print(text[:60], hex(tv) if tv else None, [hex(r) for r in refs])
    elif cmd == 'refs':
        for a in args:
            print(a, [hex(r) for r in elf.value_refs(int(a, 16))])
    elif cmd == 'calls':
        for a in args:
            print(a, [hex(c) for c in elf.calls(int(a, 16))])
    elif cmd == 'start':
        for a in args:
            print(a, hex(elf.start(int(a, 16))))
    elif cmd == 'layout':
        for spec in args:
            a, _, n = spec.partition(':')
            print('==', a)
            for addr, name, note in elf.layout(int(a, 16), int(n or 200)):
                print(f'  {addr:#x} {name:12} {note}')
    elif cmd == 'rtti':
        for a in args:
            v = int(a, 16)
            print(a, elf.rtti(v), elf.entries(v))
    elif cmd == 'vtables':
        for name in args:
            for full, vt in elf.vtables(name):
                print(full, hex(vt), elf.entries(vt))
    elif cmd == 'dis':
        print(elf.dis(int(args[0], 16), int(args[1]) if len(args) > 1 else 60))


if __name__ == '__main__':
    main()
