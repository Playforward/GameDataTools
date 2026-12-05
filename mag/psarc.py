#!/usr/bin/env python3
"""Lists or extracts a PlayStation archive (.psarc), such as MAG's game.psarc and levels/*.psarc.

    psarc.py <archive>                      lists entries (size, name)
    psarc.py <archive> <outdir> [regex]     extracts the entries whose name matches
    psarc.py pack <base> <out> <dir>        rebuilds <base> with the files under <dir> added or
                                            replaced (name = "/" + path relative to <dir>)

Layout (big-endian): a 32-byte header ('PSAR', version, compression 'zlib',
TOC length, entry size, entry count, block size, flags), the entries (md5,
u32 first block index, u40 size, u40 offset), then one 2/3/4-byte
compressed size per block (0 = a full uncompressed block). Entry 0 is the
newline-separated list of names of the other entries. A block whose data
starts with a zlib header (any window size) is inflated; anything else is stored.
"""
import os, re, struct, sys, zlib

def zlib_header(b):
    """A zlib stream header: deflate (CM 8), window up to 32K, FCHECK so the u16 is a multiple of 31.
    MAG's DLS patches use 4K windows (0x48c7), not only the usual 0x78xx."""
    return len(b) >= 2 and b[0] & 0x0f == 8 and b[0] >> 4 <= 7 and (b[0] << 8 | b[1]) % 31 == 0


class Psarc:
    def __init__(self, b):
        magic, _ver, _comp, toc_len, ent_size, count, self.block, _flags = struct.unpack('>4sI4sIIIII', b[:32])
        assert magic == b'PSAR', magic
        self.b, o, self.entries = b, 32, []
        for _ in range(count):
            e = b[o:o + ent_size]
            o += ent_size
            self.entries.append((struct.unpack('>I', e[16:20])[0], int.from_bytes(e[20:25], 'big'),
                                 int.from_bytes(e[25:30], 'big')))
        width = {0x10000: 2, 0x1000000: 3}.get(self.block, 4)
        self.zsizes = [int.from_bytes(b[p:p + width], 'big') for p in range(o, toc_len - width + 1, width)]
        self.names = self.read(0).decode('latin1').split('\n')

    def read(self, i):
        zi, size, p = self.entries[i]
        out = bytearray()
        while len(out) < size:
            z = self.zsizes[zi]
            zi += 1
            chunk = self.b[p:p + (z or self.block)]
            p += z or self.block
            if z and zlib_header(chunk):
                try:
                    chunk = zlib.decompress(chunk)
                except zlib.error:
                    pass  # stored data that happens to start like a zlib header
            out += chunk
        return bytes(out[:size])


def pack(names, files, block=0x10000, flags=2, manifest_newline=False):
    """A PSARC 1.3 (zlib) of `files` (name -> bytes) in `names` order: entry 0
    is the manifest, entries keep the order the base archive had (MAG's
    reader doesn't need them sorted by hash), names are hashed as written."""
    import hashlib
    manifest = '\n'.join(names) + ('\n' if manifest_newline else '')
    bodies = [manifest.encode('latin1')] + [files[n] for n in names]
    sizes, blobs, first = [], [], []
    for body in bodies:
        first.append(len(sizes))
        for i in range(0, max(len(body), 1), block):
            raw = body[i:i + block]
            z = zlib.compress(raw, 9)
            if len(z) < len(raw):
                blobs.append(z)
                sizes.append(len(z))
            else:
                blobs.append(raw)
                sizes.append(0 if len(raw) == block else len(raw))
    width = {0x10000: 2, 0x1000000: 3}.get(block, 4)
    toc_len = 32 + 30 * len(bodies) + width * len(sizes)
    out, offset, k = bytearray(), toc_len, 0
    entries = bytearray()
    for i, body in enumerate(bodies):
        md5 = b'\0' * 16 if i == 0 else hashlib.md5(names[i - 1].encode('latin1')).digest()
        entries += md5 + struct.pack('>I', first[i]) + len(body).to_bytes(5, 'big') + offset.to_bytes(5, 'big')
        nblocks = (first[i + 1] if i + 1 < len(bodies) else len(sizes)) - first[i]
        offset += sum(len(blobs[j]) for j in range(k, k + nblocks))
        k += nblocks
    out += struct.pack('>4sI4sIIIII', b'PSAR', 0x10003, b'zlib', toc_len, 30, len(bodies), block, flags)
    out += entries + b''.join(s.to_bytes(width, 'big') for s in sizes) + b''.join(blobs)
    return bytes(out)


def main():
    if sys.argv[1] == 'pack':
        base_path, out_path, root = sys.argv[2:5]
        b = open(base_path, 'rb').read()
        base = Psarc(b)
        files = {n: base.read(i + 1) for i, n in enumerate(base.names)}
        names = list(base.names)
        for dp, _, fs in os.walk(root):
            for f in sorted(fs):
                n = '/' + os.path.relpath(os.path.join(dp, f), root).replace(os.sep, '/')
                if n not in files:
                    names.append(n)
                files[n] = open(os.path.join(dp, f), 'rb').read()
                print('added' if n not in base.names else 'replaced', n)
        flags = struct.unpack('>I', b[28:32])[0]
        open(out_path, 'wb').write(pack(names, files, base.block, flags, base.read(0).endswith(b'\n')))
        check = Psarc(open(out_path, 'rb').read())
        assert check.names == names and all(check.read(i + 1) == files[n] for i, n in enumerate(names))
        print(f'{out_path}: {len(names)} entries, verified')
        return
    a = Psarc(open(sys.argv[1], 'rb').read())
    if len(sys.argv) < 3:
        for name, e in zip(a.names, a.entries[1:]):
            print(e[1], name)
        return
    pat = re.compile(sys.argv[3]) if len(sys.argv) > 3 else None
    for i, name in enumerate(a.names):
        if pat and not pat.search(name):
            continue
        path = os.path.join(sys.argv[2], name.lstrip('/'))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        open(path, 'wb').write(a.read(i + 1))


if __name__ == '__main__':
    main()
