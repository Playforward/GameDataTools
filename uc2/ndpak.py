#!/usr/bin/env python3
"""Uncharted 2 (PS3) level/actor .pak reader: items, and the entity spawners of SPAWNER_GROUP items.

    ndpak.py items <file.pak>                      every item: page, offset, name, type
    ndpak.py spawners <file.pak> [EBOOT.elf] [sidbase.bin]   spawners with position, rotation, process type, art group,
                                                   properties (names from the files' strings and a sidbase.bin)

Format from icemesh/big2-ps3-pak-research (MIT, github.com/icemesh/big2-ps3-pak-research), checked against the disc's paks:
header (0x2c) u32 magic 0xa79, header size, login-table page, login-table offset, page count, page-entry table (0x2c),
fix-up page count (8), fix-up table offset, data size, vram table page, vram table offset. Page entries {u32 offset, size,
owning package}. A page starts {0, size, 0, entry count} then entries {u64 name offset, u32 item offset, pad}; an item
is {u64 name offset, u64 type offset (page-relative), ...} with its data at +0x20. Pointers are stored page-relative and
fixed up from 8 tables of {u16 page, u16 target page, u32 offset}: the word at page+offset becomes target page + word.
String ids are CRC-32 (MSB first, polynomial 0x04c11db7, start 0) of the name [verified: gompa-multi-pak = 0xc00d78ff].
"""
import re, struct, sys

_CRC = []
for _i in range(256):
    _c = _i << 24
    for _ in range(8):
        _c = ((_c << 1) ^ 0x04C11DB7) & 0xffffffff if _c & 0x80000000 else (_c << 1) & 0xffffffff
    _CRC.append(_c)


def sid(text):
    h = 0
    for ch in text.encode('latin1'):
        h = _CRC[((h >> 24) ^ ch) & 0xff] ^ ((h << 8) & 0xffffffff)
    return h


class Pak:
    MAGIC = 0xa79

    def __init__(self, data):
        self.d = data
        (magic, self.hdr_size, self.login_page, self.login_offset, self.page_count, table, self.fixup_pages,
         self.fixup_table, self.data_size, self.vram_page, self.vram_offset) = struct.unpack_from('>11I', data)
        assert magic == self.MAGIC, f'magic {magic:#x}'
        self.pages = [struct.unpack_from('>3I', data, table + 12 * i) for i in range(self.page_count)]
        self.ptr = {}       # absolute word offset -> absolute target
        total = sum(struct.unpack_from('>I', data, self.fixup_table + 12 * i + 8)[0] for i in range(self.fixup_pages))
        first = struct.unpack_from('>I', data, self.fixup_table + 4)[0]
        for k in range(total):
            p1, p2, off = struct.unpack_from('>HHI', data, first + 8 * k)
            at = self.pages[p1][0] + off
            self.ptr[at] = self.pages[p2][0] + self.u32(at)

    def u32(self, o):
        return struct.unpack_from('>I', self.d, o)[0]

    def f32(self, o):
        return struct.unpack_from('>f', self.d, o)[0]

    def cstr(self, o):
        return self.d[o:self.d.index(b'\0', o)].decode('latin1')

    def p(self, o):
        """The fixed-up target of the pointer word at o, or None."""
        return self.ptr.get(o)

    def items(self):
        for index, (page, size, owner) in enumerate(self.pages):
            count = self.u32(page + 0xc)
            for e in range(count):
                item = page + self.u32(page + 0x10 + 0x10 * e + 8)
                name_off, type_off = struct.unpack_from('>QQ', self.d, item)
                yield index, item, self.cstr(page + name_off), self.cstr(page + type_off)


def sidbase(blob):
    """String id -> name from a sidbase.bin (icemesh's sid1/sidbase.bin: u32 count, count x {u32 id, u32 string offset},
    then the strings); only entries whose name hashes to their id are kept."""
    count = struct.unpack_from('>I', blob)[0]
    strings = 4 + 8 * count
    table = {}
    for i in range(count):
        h, off = struct.unpack_from('>II', blob, 4 + 8 * i)
        at = strings + off
        name = blob[at:blob.index(b'\0', at)].decode('latin1')
        if sid(name) == h:
            table[h] = name
    return table


def names_from(*blobs):
    """String id -> name for every printable string in the given files (EBOOT, paks); a sidbase.bin is read as one."""
    table = {}
    for blob in blobs:
        if len(blob) > 8 and 8 + 8 * struct.unpack_from('>I', blob)[0] < len(blob) and blob[:4] != b'\x7fELF' \
                and struct.unpack_from('>I', blob)[0] != Pak.MAGIC:
            table.update(sidbase(blob))
            continue
        for m in re.finditer(rb'[\x20-\x7e]{3,}', blob):
            s = m.group().decode('latin1')
            table.setdefault(sid(s), s)
    return table


def spawners(pak, names):
    out = []
    for page, item, name, kind in pak.items():
        if kind != 'SPAWNER_GROUP':
            continue
        data = item + 0x20
        array, count = pak.p(data + 4), pak.u32(data + 8)
        for i in range(count):
            s = pak.p(array + 4 * i)
            schema = pak.p(s + 0x44)
            props = {}
            if schema is not None:
                table, n = pak.p(schema), pak.u32(schema + 4)
                for k in range(n):
                    pid, val = pak.u32(table + 8 * k), pak.p(table + 8 * k + 4)
                    kind_id = struct.unpack_from('>H', pak.d, val)[0]
                    vp = pak.p(val + 4)
                    if vp is None:
                        v = None
                    elif kind_id == 1:
                        v = struct.unpack_from('>i', pak.d, vp)[0]
                    elif kind_id == 4:
                        v = round(pak.f32(vp), 4)
                    elif kind_id == 5:
                        v = pak.cstr(vp)
                    elif kind_id in (7, 8, 9):
                        v = tuple(round(pak.f32(vp + 4 * j), 3) for j in range(3))
                    elif kind_id == 13:
                        v = "'" + names.get(pak.u32(vp), f'{pak.u32(vp):#010x}')
                    else:
                        v = f'type {kind_id}'
                    props[names.get(pid, f'{pid:#010x}')] = v
            parent = pak.p(s + 0x40)
            out.append({
                'group': name, 'at': s,
                'name': pak.cstr(pak.p(s + 0x20)) if pak.p(s + 0x20) is not None else None,
                'pos': tuple(round(pak.f32(s + 4 * j), 3) for j in range(3)),
                'rot': tuple(round(pak.f32(s + 0x10 + 4 * j), 4) for j in range(4)),
                'type': names.get(pak.u32(s + 0x30), f'{pak.u32(s + 0x30):#010x}'),
                'art': pak.cstr(pak.p(s + 0x34)) if pak.p(s + 0x34) is not None else None,
                'flags': pak.u32(s + 0x38),
                'parent': pak.cstr(pak.p(parent + 0x20)) if parent is not None else None,
                'props': props,
            })
    return out


def cover_corners(pak):
    """Vertical cover corners of the FEATURE_DB_2 item: (bottom xyz, top xyz, normal a, normal b) [layout from the disc's
    paks: the item's data holds {edges ptr, count, corners ptr, count, ...}; a corner is 0x34 bytes: bottom, top, two face
    normals, u32 id]. The bottom sits on the floor next to the cover."""
    out = []
    for _, item, _, kind in pak.items():
        if kind != 'FEATURE_DB_2':
            continue
        data = item + 0x20
        array, count = pak.p(data + 8), pak.u32(data + 12)
        for i in range(count):
            v = struct.unpack_from('>12f', pak.d, array + 0x34 * i)
            out.append((v[0:3], v[3:6], v[6:9], v[9:12]))
    return out


def main():
    cmd, path = sys.argv[1], sys.argv[2]
    pak = Pak(open(path, 'rb').read())
    if cmd == 'items':
        for page, item, name, kind in pak.items():
            print(f'page {page:2} item {item:#08x} {kind:28} {name}')
    elif cmd == 'spawners':
        blobs = [pak.d] + [open(p, 'rb').read() for p in sys.argv[3:]]
        names = names_from(*blobs)
        for s in spawners(pak, names):
            print(f"{s['name']:40} {s['type']:24} pos {s['pos']} rot {s['rot']} art {s['art']} flags {s['flags']:#x}"
                  + (f" parent {s['parent']}" if s['parent'] else ''))
            for k, v in s['props'].items():
                print(f'    {k}: {v}')


if __name__ == '__main__':
    main()
