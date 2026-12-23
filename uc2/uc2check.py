#!/usr/bin/env python3
"""Opens a <object>.psarc.crypt the way Uncharted 2 does and dumps what the game would read: an
independent check of what Plugin.NaughtyDog serves (Python Blowfish/HMAC, ../mag/psarc.py, dc.py).

    uc2check.py <file.psarc.crypt> <blowfish key> <hmac key> [stride symbol:hex=bytes ...]

[C 1.09 0x44d9b0] u32 plain length, HMAC-SHA1(body as decrypted), body Blowfish-ECB (whole blocks);
[0x465a78] the plain bytes are a PSARC; [0x465fe8] its module is a DC00 file. Prints the net config
records and, for each `symbol=stride` given, the first records of that {count, pointer} list.
"""
import hashlib, hmac, os, struct, sys

from cryptography.hazmat.decrepit.ciphers.algorithms import Blowfish
from cryptography.hazmat.primitives.ciphers import Cipher, modes

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, '../mag')]    # ../mag has psarc.py
from dc import Dc
from psarc import Psarc

CONFIGS = {0x1d38f2f9: 'prod net config', 0x9bd038ac: 'dev net config'}


def main(path, bf_key, mac_key, *lists):
    f = open(path, 'rb').read()
    length = struct.unpack('>I', f[:4])[0]
    body = bytearray(f[24:])
    whole = len(body) & ~7
    body[:whole] = Cipher(Blowfish(bf_key.encode('latin1')), modes.ECB()).decryptor().update(bytes(body[:whole]))
    ok = hmac.compare_digest(hmac.new(mac_key.encode('latin1'), bytes(body), hashlib.sha1).digest(), f[4:24])
    print(f'{path}: plain {length} bytes, HMAC {"ok" if ok else "BAD"}')
    archive = Psarc(bytes(body[:length]))
    print('  psarc entries:', archive.names)
    module = archive.read(1)
    dc = Dc(module)
    print(f'  module {len(module)} bytes, type {dc.type_hash:#x}, {len(dc.syms)} symbols, {len(dc.relocs)} relocations')
    hashes = list(dc.syms)
    print(f'  symbol table in hash order: {hashes == sorted(hashes)}')
    for h, name in CONFIGS.items():
        p = dc.syms[h]
        print(f'  {name} {h:#x}:', ', '.join(f'+{k:#04x} {dc.word(p + k)}' for k in range(0, 0x30, 4)))
    for arg in lists:
        sym, stride = arg.split('=')
        p = dc.syms[int(sym, 16)]
        count, array = dc.u32(p), dc.u32(p + 4)
        print(f'  list {sym}: {count} records of {stride} bytes at {array:#x}')
        for i in range(min(3, count)):
            r = array + i * int(stride)
            print(f'    [{i}]', ' '.join(dc.word(r + k) for k in range(0, int(stride), 4)))


if __name__ == '__main__':
    main(*sys.argv[1:])
