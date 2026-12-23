#!/usr/bin/env python3
"""Prints the MR cipher tables of a decrypted Resistance 3 EBOOT as InsomniacConfig.json "Keys" entries.

    r3keys.py <EBOOT.elf> [--keys-name r3-mr-keys] [--sbox-name r3-mr-sbox]

Addresses per build (BUILDS; R3 1.02 [C encrypt 0x472bd0, decrypt 0x472cc0]: pass count word 0xf4dd30, 8-byte key
slots at 0xf4dd38 (the low 32 bits are used), S-box 0xf4dd98, inverse S-box 0xf4de98; 1.05 has the same block at
+0x110). Each known build is tried until one passes the checks, or --passes/--slots/--sbox/--inverse give another.
The checks: the S-box must be a permutation and the inverse table its inverse, so a wrong address fails here
instead of on the wire.
Decrypt the EBOOT first: RPCS3's *Utilities > Decrypt PS3 Binaries* does it, and so does ../mag/unself.py.

The tables are game data: keep them in your server's config, never in a repository.
"""
import argparse
import json
import struct
import sys


def segments(elf):
    if elf[:4] != b'\x7fELF' or elf[4] != 2 or elf[5] != 2:
        sys.exit('not a 64-bit big-endian ELF (decrypt the EBOOT first)')
    phoff = struct.unpack_from('>Q', elf, 0x20)[0]
    count = struct.unpack_from('>H', elf, 0x38)[0]
    for i in range(count):
        kind, _, offset, vaddr, _, filesz, _, _ = struct.unpack_from('>IIQQQQQQ', elf, phoff + i * 56)
        if kind == 1:
            yield vaddr, offset, filesz


def read(elf, va, size):
    for vaddr, offset, filesz in segments(elf):
        if vaddr <= va and va + size <= vaddr + filesz:
            return elf[offset + va - vaddr:offset + va - vaddr + size]
    sys.exit(f'0x{va:x}+{size} is not in the file')


# Start of the passes/keys/S-box/inverse block per build; the fields keep their offsets within it.
BUILDS = {'1.02': 0xf4dd30, '1.05': 0xf4de40}


def tables(elf, passes_va, slots_va, slot_count, sbox_va, inverse_va):
    """The tables at these addresses, or a reason they are not the cipher's."""
    passes = struct.unpack('>I', read(elf, passes_va, 4))[0]
    keys = [struct.unpack_from('>Q', read(elf, slots_va, 8 * slot_count), 8 * i)[0] & 0xffffffff for i in range(slot_count)]
    sbox = read(elf, sbox_va, 256)
    inverse = read(elf, inverse_va, 256)
    if sorted(sbox) != list(range(256)):
        return 'the S-box is not a permutation'
    if any(inverse[sbox[i]] != i for i in range(256)):
        return 'the inverse table does not invert the S-box'
    if not 1 <= passes <= slot_count:
        return f'pass count {passes} is out of range'
    return passes, keys, sbox


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('elf')
    p.add_argument('--passes', type=lambda s: int(s, 0), help='pass count word (then --slots/--sbox/--inverse too)')
    p.add_argument('--slots', type=lambda s: int(s, 0))
    p.add_argument('--slot-count', type=int, default=12)
    p.add_argument('--sbox', type=lambda s: int(s, 0))
    p.add_argument('--inverse', type=lambda s: int(s, 0))
    p.add_argument('--keys-name', default='r3-mr-keys')
    p.add_argument('--sbox-name', default='r3-mr-sbox')
    a = p.parse_args()

    elf = open(a.elf, 'rb').read()
    if a.passes is not None:
        candidates = {'given': (a.passes, a.slots, a.sbox, a.inverse)}
    else:
        candidates = {build: (base, base + 8, base + 0x68, base + 0x168) for build, base in BUILDS.items()}
    reasons = []
    for build, (passes_va, slots_va, sbox_va, inverse_va) in candidates.items():
        found = tables(elf, passes_va, slots_va, a.slot_count, sbox_va, inverse_va)
        if isinstance(found, tuple):
            break
        reasons.append(f'{build}: {found}')
    else:
        sys.exit('no known build matches (' + '; '.join(reasons) + '): find the tables and pass their addresses')
    passes, keys, sbox = found

    print(json.dumps({
        'Keys': {a.keys_name: ''.join(f'{k:08x}' for k in keys), a.sbox_name: sbox.hex()},
        'Passes': passes,
    }, indent=2))
    print(f'tables at the {build} addresses; title.json Universe.Cipher.Passes should be {passes} (the game default)', file=sys.stderr)


if __name__ == '__main__':
    main()
