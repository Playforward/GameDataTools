#!/usr/bin/env python3
"""Minimal Scaleform GFX / SWF ActionScript 2 disassembler.

    as2dis.py <file> <offset-hex> [filter-regex]

Reads the movie at offset (signature GFX/FWS), walks tags (DoAction,
DoInitAction, DefineSprite, PlaceObject2 clip actions) and prints the
action records with constant-pool strings resolved. Functions are printed
inline with their names; a filter limits output to functions whose name or
body matches.
"""
import re, struct, sys

NAMES = {
    0x04: 'NextFrame', 0x05: 'PrevFrame', 0x06: 'Play', 0x07: 'Stop', 0x0a: 'Add', 0x0b: 'Subtract',
    0x0c: 'Multiply', 0x0d: 'Divide', 0x0e: 'Equals', 0x0f: 'Less', 0x10: 'And', 0x11: 'Or', 0x12: 'Not',
    0x13: 'StringEquals', 0x14: 'StringLength', 0x17: 'Pop', 0x18: 'ToInteger', 0x1c: 'GetVariable',
    0x1d: 'SetVariable', 0x20: 'SetTarget2', 0x21: 'StringAdd', 0x22: 'GetProperty', 0x23: 'SetProperty',
    0x24: 'CloneSprite', 0x26: 'Trace', 0x3a: 'Delete', 0x3b: 'Delete2', 0x3c: 'DefineLocal',
    0x3d: 'CallFunction', 0x3e: 'Return', 0x3f: 'Modulo', 0x40: 'NewObject', 0x41: 'DefineLocal2',
    0x42: 'InitArray', 0x43: 'InitObject', 0x44: 'TypeOf', 0x45: 'TargetPath', 0x46: 'Enumerate',
    0x47: 'Add2', 0x48: 'Less2', 0x49: 'Equals2', 0x4a: 'ToNumber', 0x4b: 'ToString', 0x4c: 'PushDuplicate',
    0x4d: 'StackSwap', 0x4e: 'GetMember', 0x4f: 'SetMember', 0x50: 'Increment', 0x51: 'Decrement',
    0x52: 'CallMethod', 0x53: 'NewMethod', 0x54: 'InstanceOf', 0x55: 'Enumerate2', 0x60: 'BitAnd',
    0x61: 'BitOr', 0x62: 'BitXor', 0x63: 'BitLShift', 0x64: 'BitRShift', 0x65: 'BitURShift',
    0x66: 'StrictEquals', 0x67: 'Greater', 0x68: 'StringGreater', 0x69: 'Extends', 0x2b: 'CastOp',
    0x2c: 'ImplementsOp', 0x8f: 'Try', 0x2a: 'Throw',
    0x81: 'GotoFrame', 0x83: 'GetURL', 0x87: 'StoreRegister', 0x88: 'ConstantPool', 0x8a: 'WaitForFrame',
    0x8b: 'SetTarget', 0x8c: 'GoToLabel', 0x8d: 'WaitForFrame2', 0x8e: 'DefineFunction2', 0x94: 'With',
    0x96: 'Push', 0x99: 'Jump', 0x9a: 'GetURL2', 0x9b: 'DefineFunction', 0x9d: 'If', 0x9e: 'Call',
    0x9f: 'GotoFrame2',
}


def cstr(b, p):
    e = b.index(b'\0', p)
    return b[p:e].decode('latin1'), e + 1


class Dis:
    def __init__(self, out):
        self.pool = []
        self.out = out

    def actions(self, b, start, end, depth=0):
        p = start
        ind = '  ' * depth
        while p < end:
            at = p
            code = b[p]; p += 1
            if code == 0:
                self.out.append(f'{ind}{at:06x} End')
                if depth == 0:
                    return p
                continue
            ln = 0
            if code >= 0x80:
                ln = struct.unpack('<H', b[p:p + 2])[0]; p += 2
            data = b[p:p + ln]; p += ln
            name = NAMES.get(code, f'op{code:02x}')
            arg = ''
            if code == 0x88:
                n = struct.unpack('<H', data[:2])[0]; q = 2; self.pool = []
                for _ in range(n):
                    s, q = cstr(data, q); self.pool.append(s)
                arg = f'[{n} strings]'
            elif code == 0x96:
                vals = []; q = 0
                while q < len(data):
                    t = data[q]; q += 1
                    if t == 0: s, q = cstr(data, q); vals.append(repr(s))
                    elif t == 1: vals.append(str(struct.unpack('<f', data[q:q + 4])[0])); q += 4
                    elif t == 2: vals.append('null')
                    elif t == 3: vals.append('undefined')
                    elif t == 4: vals.append(f'r{data[q]}'); q += 1
                    elif t == 5: vals.append('true' if data[q] else 'false'); q += 1
                    elif t == 6:
                        d = data[q:q + 8]; vals.append(str(struct.unpack('<d', d[4:] + d[:4])[0])); q += 8
                    elif t == 7: vals.append(str(struct.unpack('<i', data[q:q + 4])[0])); q += 4
                    elif t == 8: i = data[q]; q += 1; vals.append(repr(self.pool[i]) if i < len(self.pool) else f'c{i}')
                    elif t == 9: i = struct.unpack('<H', data[q:q + 2])[0]; q += 2; vals.append(repr(self.pool[i]) if i < len(self.pool) else f'c{i}')
                    else: vals.append(f'?{t}'); break
                arg = ', '.join(vals)
            elif code in (0x99, 0x9d):
                off = struct.unpack('<h', data[:2])[0]; arg = f'-> {p + off:06x}'
            elif code == 0x87:
                arg = f'r{data[0]}'
            elif code == 0x8c:
                arg = cstr(data, 0)[0]
            elif code == 0x81:
                arg = str(struct.unpack('<H', data[:2])[0])
            elif code == 0x9b:
                fname, q = cstr(data, 0); n = struct.unpack('<H', data[q:q + 2])[0]; q += 2
                params = []
                for _ in range(n):
                    s, q = cstr(data, q); params.append(s)
                size = struct.unpack('<H', data[q:q + 2])[0]
                self.out.append(f'{ind}{at:06x} function {fname or "<anon>"}({", ".join(params)}) {{')
                self.actions(b, p, p + size, depth + 1)
                self.out.append(f'{ind}}}')
                p += size
                continue
            elif code == 0x8e:
                fname, q = cstr(data, 0)
                n, regs, flags = struct.unpack('<HBH', data[q:q + 5]); q += 5
                params = []
                for _ in range(n):
                    r = data[q]; q += 1; s, q = cstr(data, q); params.append(f'{s}=r{r}' if r else s)
                size = struct.unpack('<H', data[q:q + 2])[0]
                self.out.append(f'{ind}{at:06x} function2 {fname or "<anon>"}({", ".join(params)}) flags={flags:#x} regs={regs} {{')
                self.actions(b, p, p + size, depth + 1)
                self.out.append(f'{ind}}}')
                p += size
                continue
            self.out.append(f'{ind}{at:06x} {name} {arg}'.rstrip())
        return p


def tags(b, p, end, dis, label=''):
    while p < end:
        h = struct.unpack('<H', b[p:p + 2])[0]; p += 2
        code, ln = h >> 6, h & 0x3f
        if ln == 0x3f:
            ln = struct.unpack('<I', b[p:p + 4])[0]; p += 4
        body = p; p += ln
        if code == 0:
            break
        if code == 12:
            dis.out.append(f'== DoAction {label} @{body:x}')
            dis.actions(b, body, body + ln)
        elif code == 59:
            sid = struct.unpack('<H', b[body:body + 2])[0]
            dis.out.append(f'== DoInitAction sprite {sid} @{body:x}')
            dis.actions(b, body + 2, body + ln)
        elif code == 39:
            sid = struct.unpack('<H', b[body:body + 2])[0]
            tags(b, body + 4, body + ln, dis, f'sprite {sid}')
        elif code == 56:
            pass


def main():
    b = open(sys.argv[1], 'rb').read()
    o = int(sys.argv[2], 16)
    sig = b[o:o + 3]
    assert sig in (b'GFX', b'FWS'), sig
    length = struct.unpack('<I', b[o + 4:o + 8])[0]
    m = b[o:o + length]
    nbits = m[8] >> 3
    rect_bytes = (5 + 4 * nbits + 7) // 8
    p = 8 + rect_bytes + 4
    dis = Dis([])
    tags(m, p, len(m), dis)
    text = '\n'.join(dis.out)
    if len(sys.argv) > 3:
        pat = re.compile(sys.argv[3])
        # print top-level functions whose text matches
        blocks, cur = [], []
        for line in dis.out:
            if re.match(r'^[0-9a-f]{6} function', line) or line.startswith('=='):
                if cur: blocks.append(cur)
                cur = [line]
            else:
                cur.append(line)
        if cur: blocks.append(cur)
        for bl in blocks:
            t = '\n'.join(bl)
            if pat.search(t):
                print(t); print()
    else:
        print(text)


if __name__ == '__main__':
    main()
