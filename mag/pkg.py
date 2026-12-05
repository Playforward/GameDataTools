#!/usr/bin/env python3
"""Lists or extracts a retail PS3 .pkg (PSN package: game updates, DLC).

  pkg.py <file.pkg>                      content id and files (size, name)
  pkg.py <file.pkg> <outdir> [regex]     extracts the files whose name matches

Retail packages (header revision 0x8000, type 1) encrypt the data area with
AES-128-CTR: the PS3 package key, the counter starting at the 16 bytes at
header +0x70 and advancing by one per 16-byte block from the start of the
data area. The data area starts with the file table: 32 bytes per file
(u32 name offset, u32 name size, u64 data offset, u64 data size, u32 flags,
u32 pad), offsets relative to the data area. Pass the key as the PKG_KEY
environment variable (hex), as with the other tools: keys aren't committed.
"""
import os, re, struct, sys
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes


class Pkg:
    def __init__(self, path, key):
        self.f = open(path, 'rb')
        h = self.f.read(0x80)
        assert h[:4] == b'\x7fPKG', 'not a pkg'
        self.rev, self.type = struct.unpack('>HH', h[4:8])
        self.count = struct.unpack('>I', h[0x14:0x18])[0]
        self.data_off, self.data_size = struct.unpack('>QQ', h[0x20:0x30])
        self.content_id = h[0x30:0x60].split(b'\0')[0].decode()
        self.iv = int.from_bytes(h[0x70:0x80], 'big')
        self.key = key

    def read(self, off, size):
        """Decrypted bytes of the data area at `off`."""
        start = off & ~15
        self.f.seek(self.data_off + start)
        raw = self.f.read((off - start) + size)
        ctr = ((self.iv + start // 16) % (1 << 128)).to_bytes(16, 'big')
        dec = Cipher(algorithms.AES(self.key), modes.CTR(ctr)).decryptor().update(raw)
        return dec[off - start:off - start + size]

    def files(self):
        table = self.read(0, 32 * self.count)
        for i in range(self.count):
            noff, nsize, doff, dsize, flags, _ = struct.unpack('>IIQQII', table[32 * i:32 * i + 32])
            yield self.read(noff, nsize).split(b'\0')[0].decode('latin1'), doff, dsize, flags


def main():
    key = bytes.fromhex(os.environ['PKG_KEY'])
    p = Pkg(sys.argv[1], key)
    print(p.content_id, f'{p.count} entries')
    pat = re.compile(sys.argv[3]) if len(sys.argv) > 3 else None
    for name, off, size, flags in p.files():
        if len(sys.argv) < 3:
            print(f'{size:12} {flags & 0xff:02x} {name}')
            continue
        if (flags & 0xff) == 4 or (pat and not pat.search(name)):   # 4 = directory
            continue
        path = os.path.join(sys.argv[2], name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'wb') as out:
            for o in range(0, size, 1 << 24):
                out.write(p.read(off + o, min(1 << 24, size - o)))
        print('extracted', name)


if __name__ == '__main__':
    main()
