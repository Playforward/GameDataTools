#!/usr/bin/env python3
"""R3's UDP packet cipher (EBOOT 1.02: encrypt 0x472bd0, decrypt 0x472cc0, setter 0x472bc4).

    mrcrypt.py dec <hex>   /   mrcrypt.py enc <hex>      ($R3ELF: the decrypted 1.02 EBOOT, which holds the tables)

A 4-byte window slides over the whole packet one byte at a time (positions 0..len-4 on encrypt,
len-4..0 on decrypt). Per position the window is read little-endian and, for each of `passes`
rounds: rotate right 6, XOR the round key, then substitute each byte through SBOX. Keys are the
low 32 bits of 8-byte slots at 0xf4dd38; passes = word at 0xf4dd30 (11 on 1.02, set by 0x472bc4).
"""
import os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

PASSES = 11
KEYS = None
SBOX = INV = None


def load(elf=None):
    global KEYS, SBOX, INV, PASSES
    from r3x import R3
    e = R3(elf) if elf else R3()
    rd = lambda va, n: e.b[e.v2o(va):e.v2o(va) + n]
    PASSES = struct.unpack('>I', rd(0xf4dd30, 4))[0]
    KEYS = [struct.unpack('>Q', rd(0xf4dd38 + 8 * i, 8))[0] & 0xffffffff for i in range(12)]
    SBOX, INV = rd(0xf4dd98, 256), rd(0xf4de98, 256)


def _sub(w, box):
    return box[w & 0xff] | box[(w >> 8) & 0xff] << 8 | box[(w >> 16) & 0xff] << 16 | box[w >> 24] << 24


def encrypt(data, passes=None):
    passes = PASSES if passes is None else passes
    b = bytearray(data)
    for p in range(len(b) - 3):
        w = struct.unpack_from('<I', b, p)[0]
        for i in range(passes):
            w = (((w >> 6) | (w << 26)) & 0xffffffff) ^ KEYS[i]
            w = _sub(w, SBOX)
        struct.pack_into('<I', b, p, w)
    return bytes(b)


def decrypt(data, passes=None):
    passes = PASSES if passes is None else passes
    b = bytearray(data)
    for p in range(len(b) - 4, -1, -1):
        w = struct.unpack_from('<I', b, p)[0]
        for i in range(passes - 1, -1, -1):
            w = _sub(w, INV) ^ KEYS[i]
            w = ((w << 6) | (w >> 26)) & 0xffffffff
        struct.pack_into('<I', b, p, w)
    return bytes(b)


load()

if __name__ == '__main__':
    f = encrypt if sys.argv[1] == 'enc' else decrypt
    print(f(bytes.fromhex(sys.argv[2])).hex())
