#!/usr/bin/env python3
"""Decrypts a free-licence PS3 EDAT (NPD licence type 3), such as Gotham City Impostors' USRDIR/*.edat.

    edat.py <in.edat> <out> <klicensee-file> <edat-keyfile>

An EDAT differs from an SDAT only in the block-key seed: the key is the klicensee itself
rather than dev_hash ^ SDAT_KEY. This reuses MAG's sdat.py by handing it dev_hash ^ klic as
its "SDAT key". The klicensee file holds the NP free klicensee (findklic.py finds it); the
EDAT key file the EDAT_KEY_0/1 hex lines (see mag/docs/GAME-DATA.md). Keys are never committed.
"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '../mag'))
import sdat

src, dst, klicfile, keyfile = sys.argv[1:5]
klic = bytes.fromhex(open(klicfile).read().split()[0])
edat_keys = [bytes.fromhex(l.strip()) for l in open(keyfile) if len(l.strip()) == 32]
b = open(src, 'rb').read()
flags = int.from_bytes(b[0x80:0x84], 'big')
s = sdat.Sdat.__new__(sdat.Sdat)
s.b, s.version = b, int.from_bytes(b[4:8], 'big')
s.digest, s.dev_hash = b[0x40:0x50], b[0x60:0x70]
s.flags, s.block, s.size = flags, int.from_bytes(b[0x84:0x88], 'big'), int.from_bytes(b[0x88:0x90], 'big')
assert not flags & sdat.FLAG_COMPRESSED, f'unsupported flags {flags:#x}'
s.blocks = (s.size + s.block - 1) // s.block
if flags & sdat.FLAG_DATA_AFTER:
    # flag 0x20: each block is preceded by its own 0x20-byte metadata entry (RPCS3 unedat);
    # rebuild the layout sdat.py expects (all metadata, then the blocks).
    meta, data = b'', b''
    for i in range(s.blocks):
        off = 0x100 + i * (0x20 + s.block)
        n = s.block if i < s.blocks - 1 or s.size % s.block == 0 else s.size % s.block
        data += b[off + 0x20:off + 0x20 + ((n + 15) & ~15)].ljust(s.block if i < s.blocks - 1 else 0, b'\0')
    s.b = b[:0x100] + bytes(0x10 * s.blocks) + data
fake = bytes(x ^ y for x, y in zip(s.dev_hash, klic))
for ek in edat_keys + [bytes(16)]:
    out = s.decrypt(fake, ek)
    if sum(32 <= c < 127 or c in (9, 10, 13) for c in out) > 0.9 * max(1, len(out)) or not flags & sdat.FLAG_ENCRYPTED_KEY:
        break
open(dst, 'wb').write(out)
print(f'NPD v{s.version} flags {flags:#x}: {s.size} bytes -> {dst}')
