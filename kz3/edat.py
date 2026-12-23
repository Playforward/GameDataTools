#!/usr/bin/env python3
"""Decrypts a free-licence EDAT (NPD v2-v4, flag 0x20 interleaved metadata, uncompressed), e.g. KZ3's
added_data_ps3.psarc.edat:  edat.py <in.edat> <out> <klic-free.txt> <sdatkeys.txt>
RPCS3's *Utilities > Decrypt PS3 Binaries* does the same without key files.
klic-free.txt: line 1 NP_KLIC_FREE. sdatkeys.txt: EDAT_KEY_0/1 among its hex keys (each tried).
Block key = AES-ECB(klic, dev_hash[0:12] || be32 i), CBC-decrypted with EDAT_KEY if flag 0x08; data AES-CBC(key, digest)."""
import struct, sys
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
def ecb(k, d): e = Cipher(algorithms.AES(k), modes.ECB()).encryptor(); return e.update(d) + e.finalize()
def cbc(k, iv, d): x = Cipher(algorithms.AES(k), modes.CBC(iv)).decryptor(); return x.update(d) + x.finalize()
src, dst, klicf, keyf = sys.argv[1:5]
b = open(src, 'rb').read()
klic = bytes.fromhex(open(klicf).readline().strip())
keys = [bytes.fromhex(l.strip()) for l in open(keyf) if len(l.strip()) == 32]
ver = struct.unpack('>I', b[4:8])[0]
digest, dev = b[0x40:0x50], b[0x60:0x70]
flags, bs, size = struct.unpack('>IIQ', b[0x80:0x90])
assert not flags & 1, 'compressed not supported'
n = (size + bs - 1) // bs
meta = 0x20 if flags & 0x20 else 0x10
def block(i, ek):
    ln = bs if i < n - 1 or size % bs == 0 else size % bs
    off = 0x100 + i * (bs + meta) + meta if flags & 0x20 else 0x100 + n * meta + i * bs
    enc = b[off:off + ((ln + 15) & ~15)]
    if flags & 2: return enc[:ln]
    k = ecb(klic, (dev[:12] if ver > 1 else bytes(12)) + struct.pack('>I', i))
    if flags & 8: k = cbc(ek, bytes(16), k)
    return cbc(k, digest if ver > 1 else bytes(16), enc)[:ln]
ek = next((k for k in keys if block(0, k)[:4] == b'PSAR'), None)
assert ek is not None or not flags & 8, 'no EDAT key gives PSAR'
open(dst, 'wb').write(b''.join(block(i, ek) for i in range(n)))
print(f'NPD v{ver} flags {flags:#x} {n} blocks {size} bytes -> {dst}')
