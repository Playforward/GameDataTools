#!/usr/bin/env python3
"""List / extract entries of a psarc embedded at a byte offset inside a big file (e.g. an ISO),
reading only the TOC and the wanted blocks.

    psarc_at.py <file> <offset> list
    psarc_at.py <file> <offset> extract <outdir> <regex>
"""
import os, re, struct, sys, zlib

ZH = (b'\x78\xda', b'\x78\x9c', b'\x78\x01', b'\x78\x5e')


class P:
    def __init__(self, f, base):
        self.f, self.base = f, base
        h = self.read(0, 32)
        magic, _v, _c, toc_len, ent_size, count, self.block, _fl = struct.unpack('>4sI4sIIIII', h)
        assert magic == b'PSAR', magic
        toc = self.read(0, toc_len)
        o, self.entries = 32, []
        for _ in range(count):
            e = toc[o:o + ent_size]; o += ent_size
            self.entries.append((struct.unpack('>I', e[16:20])[0], int.from_bytes(e[20:25], 'big'), int.from_bytes(e[25:30], 'big')))
        nblocks = (toc_len - o)
        width = 2 if self.block <= 0x10000 else 3 if self.block <= 0x1000000 else 4
        self.zs = [int.from_bytes(toc[o + i:o + i + width], 'big') for i in range(0, nblocks - nblocks % width, width)]
        self.names = [''] + self.data(0).decode('utf-8', 'replace').split('\n')

    def read(self, off, n):
        self.f.seek(self.base + off); return self.f.read(n)

    def data(self, i):
        blk, size, off = self.entries[i]
        out = bytearray()
        while len(out) < size:
            z = self.zs[blk]
            raw = self.read(off, z or self.block)
            off += z or self.block
            if z and raw[:2] in ZH:
                try:
                    raw = zlib.decompress(raw)
                except zlib.error:
                    pass
            out += raw; blk += 1
        return bytes(out[:size])


def main():
    path, base, cmd = sys.argv[1], int(sys.argv[2], 0), sys.argv[3]
    with open(path, 'rb') as f:
        p = P(f, base)
        for i in range(1, len(p.entries)):
            name = p.names[i] if i < len(p.names) else f'#{i}'
            if cmd == 'list':
                print(p.entries[i][1], name)
            elif re.search(sys.argv[5], name, re.I):
                dst = os.path.join(sys.argv[4], name.lstrip('/'))
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                open(dst, 'wb').write(p.data(i))


if __name__ == '__main__':
    main()
