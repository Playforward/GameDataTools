#!/usr/bin/env python3
"""Import stubs of a PS3 ELF: stub address -> library and function name (NID resolved).

    imports.py [lib-substring]   prints `stub_va lib name` (name = NID when unknown)

The .lib.stub section is a table of 0x2c-byte entries (lib name ptr, NID table, stub-address
table). $R3ELF is the ELF and $RPCS3_MODULES the folder rpcs3/Emu/Cell/Modules of an RPCS3 source
checkout. NIDs are matched against every REG_FUNC/REG_FNID name in RPCS3's module sources
(sha1(name + suffix)[:4], little-endian, as ppu_generate_id) plus BSD socket names.
"""
import glob, hashlib, os, re, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from r3x import ELF
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '../r2'))
from r2x import Elf

SUFFIX = bytes.fromhex('6759659904250490566427499489741A')
RPCS3 = os.environ.get('RPCS3_MODULES', 'rpcs3/rpcs3/Emu/Cell/Modules')
EXTRA = ('accept bind connect gethostbyaddr gethostbyname getpeername getsockname getsockopt inet_addr '
         'inet_aton inet_lnaof inet_makeaddr inet_netof inet_network inet_ntoa inet_ntop inet_pton listen '
         'recv recvfrom recvmsg send sendmsg sendto setsockopt shutdown socket socketclose socketpoll '
         'socketselect').split()


def nid(name):
    return struct.unpack('<I', hashlib.sha1(name.encode() + SUFFIX).digest()[:4])[0]


def names():
    out = {nid(n): n for n in EXTRA}
    for f in glob.glob(RPCS3 + '/*.cpp'):
        src = open(f, errors='replace').read()
        for n in re.findall(r'REG_FUNC\(\s*\w+\s*,\s*(\w+)\s*\)', src):
            out.setdefault(nid(n), n)
        for n in re.findall(r'REG_FNID\(\s*\w+\s*,\s*"([^"]+)"', src):
            out.setdefault(nid(n), n)
    return out


def stubs(e):
    b = e.b
    shoff = struct.unpack('>Q', b[0x28:0x30])[0]
    shentsize, shnum, shstrndx = struct.unpack('>HHH', b[0x3a:0x40])
    secs = [struct.unpack('>IIQQQQIIQQ', b[shoff + i * shentsize:shoff + (i + 1) * shentsize]) for i in range(shnum)]
    N = names()
    res = []
    for name, typ, fl, addr, off, size, *_ in secs:
        # sceStub table: entries start with 0x2c 0x00
        if size % 0x2c or size == 0 or not (b[off] == 0x2c and b[off + 1] == 0):
            continue
        for k in range(0, size, 0x2c):
            ent = b[off + k:off + k + 0x2c]
            nfunc = struct.unpack('>H', ent[6:8])[0]
            lib_p, nid_p, stub_p = struct.unpack('>III', ent[0x10:0x1c])
            lo = e.v2o(lib_p)
            lib = b[lo:b.find(b'\0', lo)].decode() if lo else '?'
            for j in range(nfunc):
                n = e.u32(nid_p + 4 * j)
                s = e.u32(stub_p + 4 * j)
                res.append((s, lib, N.get(n, f'nid_{n:08x}')))
    return res


if __name__ == '__main__':
    e = Elf(ELF)
    for s, lib, n in sorted(stubs(e)):
        if len(sys.argv) < 2 or sys.argv[1] in lib or sys.argv[1] in n:
            print(f'{s:#x} {lib} {n}')
