#!/usr/bin/env python3
"""Lists or extracts a Gotham City Impostors (LithTech Jupiter EX) .Arch01 archive.

  ltar.py <archive>                    file list (size, path)
  ltar.py <archive> <outdir> [regex]   extract files whose path matches

Layout (the PS3 build is big-endian, so its magic 'LTAR' reads as 'PATL';
the PC build is the same layout, little-endian):
  header 0x30: magic, version(3), name-table size, dir count, file count,
               u32 1, u32 0, u32 0, 16-byte hash
  name table   NUL-terminated names, offsets relative to its start (0x30)
  files        0x20 each: u32 name, u64 data offset, u64 stored size,
               u64 size, u32 flags (9 = chunked deflate, 0 = stored)
  dirs         0x10 each: u32 name, u32 first subdir, u32 next sibling,
               u32 file count; dir 0 is the root; files are assigned to
               dirs in table order.
Chunked data: repeated {u32 stored, u32 size, data padded to 4}; a chunk whose
stored size equals its size is raw, otherwise deflate: raw deflate on PS3,
zlib-wrapped (with its 2-byte header and checksum) on PC.
"""
import os, re, struct, sys, zlib


def read_archive(path):
    f = open(path, 'rb')
    head = f.read(20)
    f.endian = {b'PATL': '>', b'LTAR': '<'}.get(head[:4])
    assert f.endian, head[:4]
    magic, ver, nts, ndirs, nfiles = struct.unpack(f.endian + '4sIIII', head)
    assert ver == 3, ver
    f.seek(0x30)
    names = f.read(nts)
    name = lambda o: names[o:names.index(b'\0', o)].decode('latin-1')
    files = [struct.unpack(f.endian + 'IQQQI', f.read(32)) for _ in range(nfiles)]
    dirs = [struct.unpack(f.endian + 'IIII', f.read(16)) for _ in range(ndirs)]
    out, fi = [], 0
    for d in dirs:
        dname = name(d[0]).replace('\\', '/')
        for _ in range(d[3]):
            n, off, stored, size, flags = files[fi]
            fi += 1
            out.append(((dname + '/' if dname else '') + name(n), off, stored, size, flags))
    return f, out


def data(f, off, stored, size, flags):
    f.seek(off)
    if flags == 0:
        return f.read(size)
    buf, got = bytearray(), 0
    while got < size:
        cs, us = struct.unpack(f.endian + 'II', f.read(8))
        chunk = f.read(cs)
        f.read((-cs) & 3)
        buf += chunk if cs == us else zlib.decompress(chunk, -15 if f.endian == '>' else 15)
        got += us
    return bytes(buf)


def main():
    f, entries = read_archive(sys.argv[1])
    pat = re.compile(sys.argv[3], re.I) if len(sys.argv) > 3 else None
    for path, off, stored, size, flags in entries:
        if pat and not pat.search(path):
            continue
        if len(sys.argv) < 3:
            print(f'{size:12d} {flags:2d} {path}')
            continue
        dst = os.path.join(sys.argv[2], path)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(dst, 'wb') as o:
            o.write(data(f, off, stored, size, flags))


if __name__ == '__main__':
    main()
