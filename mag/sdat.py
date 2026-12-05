#!/usr/bin/env python3
"""Decrypts a PS3 SDAT (NPD) file, such as MAG's game.psarc.sdat.

    sdat.py <in.sdat> <out> <keyfile> [--magic PSAR]

SDATs are not tied to a console or licence: the data key of each block is
derived from the file's own header and two fixed 16-byte keys, SDAT_KEY
and EDAT_KEY_0 (EDAT_KEY_1 for version 4 files), which RPCS3 carries in
Crypto/unedat.h. They are not in this repo: put them, as 32-character hex
strings one per line, in a key file kept with your other extracted files
(e.g. next to keystrings.txt). The order doesn't matter: every pair of keys
in the file is tried, and the pair whose first block decrypts to the
expected magic (PSAR, the psarc inside game.psarc.sdat; '' to skip the
check) is used.

Format (NPD v2-v4, as MAG's file: uncompressed, metadata before data):
  0x00 'NPD\\0', u32 version, ...  0x40 digest (the data IV for v2+)
  0x60 dev hash                    0x80 u32 flags, u32 block size, u64 size
  0x100 one 0x10 metadata entry per block, then the blocks
  block key = AES-ECB(dev_hash ^ SDAT_KEY, dev_hash[0:12] || be32 block)
  (flag 0x08: then AES-CBC-decrypted with EDAT_KEY_0/1, zero IV)
  block     = AES-CBC(block key, digest) unless flag 0x02 (plain)
Compressed (flag 0x01) and metadata-after-data (0x20) files are refused.
"""
import itertools, struct, sys
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

FLAG_COMPRESSED, FLAG_PLAIN, FLAG_ENCRYPTED_KEY, FLAG_SDAT, FLAG_DATA_AFTER = 0x1, 0x2, 0x8, 0x01000000, 0x20


def ecb_enc(key, data):
    e = Cipher(algorithms.AES(key), modes.ECB()).encryptor()
    return e.update(data) + e.finalize()


def cbc_dec(key, iv, data):
    d = Cipher(algorithms.AES(key), modes.CBC(iv)).decryptor()
    return d.update(data) + d.finalize()


class Sdat:
    def __init__(self, b):
        assert b[:4] == b'NPD\0', 'not an NPD file'
        self.b = b
        self.version = struct.unpack('>I', b[4:8])[0]
        self.digest, self.dev_hash = b[0x40:0x50], b[0x60:0x70]
        self.flags, self.block, self.size = struct.unpack('>IIQ', b[0x80:0x90])
        assert self.flags & FLAG_SDAT, 'not an SDAT (needs a licence key)'
        assert not self.flags & (FLAG_COMPRESSED | FLAG_DATA_AFTER), f'unsupported flags {self.flags:#x}'
        self.blocks = (self.size + self.block - 1) // self.block

    def decrypt_block(self, i, sdat_key, edat_key):
        n = self.block if i < self.blocks - 1 or self.size % self.block == 0 else self.size % self.block
        off = 0x100 + self.blocks * 0x10 + i * self.block
        enc = self.b[off:off + ((n + 15) & ~15)]
        if self.flags & FLAG_PLAIN:
            return enc[:n]
        iv = self.digest if self.version > 1 else bytes(16)
        seed = (self.dev_hash[:12] if self.version > 1 else bytes(12)) + struct.pack('>I', i)
        key = ecb_enc(bytes(x ^ y for x, y in zip(self.dev_hash, sdat_key)), seed)
        if self.flags & FLAG_ENCRYPTED_KEY:
            key = cbc_dec(edat_key, bytes(16), key)
        return cbc_dec(key, iv, enc)[:n]

    def find_keys(self, keys, magic):
        for sdat_key, edat_key in itertools.permutations(keys, 2):
            if self.decrypt_block(0, sdat_key, edat_key).startswith(magic):
                return sdat_key, edat_key
        raise SystemExit(f'no key pair in the key file decrypts to {magic!r}')

    def decrypt(self, sdat_key, edat_key):
        return b''.join(self.decrypt_block(i, sdat_key, edat_key) for i in range(self.blocks))


def main():
    args = sys.argv[1:]
    magic = b'PSAR'
    if '--magic' in args:
        i = args.index('--magic')
        magic = args[i + 1].encode()
        del args[i:i + 2]
    src, dst, keyfile = args
    keys = [bytes.fromhex(l.strip()) for l in open(keyfile) if len(l.strip()) == 32]
    s = Sdat(open(src, 'rb').read())
    sdat_key, edat_key = s.find_keys(keys, magic)
    open(dst, 'wb').write(s.decrypt(sdat_key, edat_key))
    print(f'NPD v{s.version} flags {s.flags:#x}: {s.blocks} blocks, {s.size} bytes -> {dst}')


if __name__ == '__main__':
    main()
