#!/usr/bin/env python3
"""Finds a free-licence (NPD licence 3) title's klicensee inside its decrypted EBOOT.

    NP_OMAC_KEY_2=<hex> findklic.py <EBOOT.elf> <file.edat> [start end]

Licence-3 EDATs are keyed with the klicensee the game hands to sceNpDrmIsAvailable, which
lives somewhere in its own data. RPCS3's validate_dev_klic proves a candidate: the NPD
dev_hash (+0x60) is the AES-CMAC of the header's first 0x60 bytes under klic ^ NP_OMAC_KEY_2.
Every 4-byte-aligned 16-byte window of the ELF (or of [start, end) file offsets) is tried.
NP_OMAC_KEY_2 is RPCS3's (Crypto/key_vault.h); keys are never committed.
"""
import os, sys
from cryptography.hazmat.primitives.cmac import CMAC
from cryptography.hazmat.primitives.ciphers import algorithms

omac2 = bytes.fromhex(os.environ['NP_OMAC_KEY_2'])
elf = open(sys.argv[1], 'rb').read()
npd = open(sys.argv[2], 'rb').read(0x70)
dev, want = npd[:0x60], npd[0x60:0x70]
start, end = (int(sys.argv[3], 0), int(sys.argv[4], 0)) if len(sys.argv) > 4 else (0, len(elf))
seen = set()
for off in range(start, min(end, len(elf)) - 15, 4):
    cand = elf[off:off + 16]
    if cand in seen or cand.count(0) > 6:
        continue
    seen.add(cand)
    c = CMAC(algorithms.AES(bytes(a ^ b for a, b in zip(cand, omac2))))
    c.update(dev)
    if c.finalize() == want:
        print(f'klicensee at file offset {off:#x}')
        sys.exit(0)
sys.exit('not found')
