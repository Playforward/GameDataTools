#!/usr/bin/env python3
"""Finds the 1.05 copy of 1.02 functions by their instructions.

    r3port.py <1.02 EBOOT.elf> <1.05 EBOOT.elf> <1.02 addr>...    prints "<1.02> -> <1.05 candidates>"

Each function's first N instructions (default 24, $R3PORT_N) are compared with branch targets, lis/addi
immediates and load/store offsets masked, so moved code and data still match. Searches the whole 1.05 text.
"""
import os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from r3x import R3

N = int(os.environ.get('R3PORT_N', '24'))


def norm(T):
    T = T.astype(np.uint32).copy()
    op = T >> 26
    T[(op == 18) | (op == 16)] &= 0xfc000003
    lo = np.isin(op, [12, 13, 14, 15, 24, 32, 34, 36, 38, 40, 44, 58, 62])
    T[lo] &= 0xffff0000
    return T


a = R3(sys.argv[1])
b = R3(sys.argv[2])
A, B = norm(a.T), norm(b.T)
for arg in sys.argv[3:]:
    va = int(arg, 16)
    i = (va - a.tva) // 4
    pat = A[i:i + N]
    hits = np.ones(len(B) - N, dtype=bool)
    for k in range(N):
        hits &= B[k:len(B) - N + k] == pat[k]
    print(hex(va), '->', [hex(b.tva + 4 * int(j)) for j in np.nonzero(hits)[0][:5]])
