"""Reader for MAG's compiled level files (<level>.clv, in levels/<level>.psarc).

    from clv import Level
    lv = Level(open(path, 'rb').read())
    for obj in lv.objects():          # level objects in file order
        obj.index, obj.id, obj.name, obj.position, obj.rotation, obj.cls, obj.props

A .clv is a stream of zreflect-serialised property objects (big-endian):

  object   := DEADBEEF 00000003 <str class> props
  props    := { 01 <str name> <str type> <u32 size> <value: size-4 bytes> } 00
  str      := <u32 length incl. NUL> chars NUL

Value encodings, by type name:
  bool 1 byte; int32 / uint32 / float 4 bytes; util::Token and
  util::LocalizedString a u32 hash (0 = none); enum = DEADBEEF 00000001 00
  <s32 value>; SMath::Vec3 = 4 floats (x, y, z, pad); ztl::string = str;
  ztl::vector = 00000001 <u32 count> then count elements (inline objects, or
  u32 tokens); object = 01 DEADBEEF 00000002 <u32 size> object (00 = null).

Each top-level object sits in a chunk:

  class props  00000007 <crc32 class> <u32 end offset> <u32 object id> object
  instance     00000005 <u32 object id> 00000007 <crc32 "instanceproperties">
               <u32 end> 00000000 object(InstanceProperties) <world matrix...>

An instance (every placed thing: Name, Mesh, Translate/Rotate/Scale) points
at its class-specific property object (SpawnPointProperties,
Objective*Properties, ...) by object id; id 0 means it has none. Class
hashes are crc32 of the lowercased class name.

Tokens are crc32 of the lowercased string with '\\' read as '/' (the client's
hash, mage_g 0x23c46c). Level object names were stripped from the shipped
files, so links between objects (squad spawn lists, ForwardSpawnPoint,
script parameters) stay hashes; names of things defined elsewhere (vehicle
types, localisation tags, scripts) resolve through a Tokens dictionary.
"""
import re, struct, zlib

BEEF = b'\xde\xad\xbe\xef'
CLASS = BEEF + b'\x00\x00\x00\x03'
INSTANCE = 'InstanceProperties'


def token(s):
    """The client's string hash (0x23c46c): crc32 of the lowercased string, '\\' as '/'."""
    return zlib.crc32(s.replace('\\', '/').lower().encode('latin1')) if s else 0


class Tokens:
    """Reverse lookup for token hashes, from strings known to be hashed."""

    def __init__(self, strings=()):
        self.names = {}
        self.add(strings)

    def add(self, strings):
        for s in strings:
            if s:
                self.names.setdefault(token(s), s)

    def name(self, h):
        return self.names.get(h)


class Tok(int):
    """A util::Token or util::LocalizedString hash (an int that remembers it is a hash)."""
    localized = False


class LocTok(Tok):
    localized = True


class Obj:
    def __init__(self, index, oid, inst, cls, props):
        self.index, self.id, self.cls, self.props = index, oid, cls, props
        self.inst = inst
        self.name = inst.get('Name', Tok(0))
        self.position = [inst.get('TranslateX', 0.0), inst.get('TranslateY', 0.0), inst.get('TranslateZ', 0.0)]
        self.rotation = [inst.get('RotateX', 0.0), inst.get('RotateY', 0.0), inst.get('RotateZ', 0.0)]


def u32(d, p):
    return struct.unpack_from('>I', d, p)[0]


def cstr(d, p):
    n = u32(d, p)
    return d[p + 4:p + 3 + n].decode('latin1'), p + 4 + n


class Level:
    def __init__(self, data):
        self.d = data

    # values
    def value(self, typ, p, n):
        d = self.d
        if typ == 'bool':
            return d[p] != 0
        if typ == 'float':
            return round(struct.unpack_from('>f', d, p)[0], 4)
        if typ == 'int32':
            return struct.unpack_from('>i', d, p)[0]
        if typ == 'uint32':
            return u32(d, p)
        if typ == 'util::Token':
            return Tok(u32(d, p))
        if typ == 'util::LocalizedString':
            return LocTok(u32(d, p))
        if typ == 'enum':
            assert d[p:p + 8] == BEEF + b'\x00\x00\x00\x01', hex(p)
            return struct.unpack_from('>i', d, p + 9)[0]
        if typ == 'SMath::Vec3':
            return [round(v, 4) for v in struct.unpack_from('>3f', d, p)]
        if typ == 'ztl::string':
            return cstr(d, p)[0]
        if typ == 'ztl::vector':
            count, q, out = u32(d, p + 4), p + 8, []
            for _ in range(count):
                if d[q:q + 8] == CLASS:
                    (cls, props), q = self.object(q)
                    out.append(props)
                else:
                    out.append(Tok(u32(d, q)))   # vectors of names (squad spawn lists, links)
                    q += 4
            return out
        if typ == 'object':
            if n == 0 or d[p] == 0:
                return None
            q = p + 1
            if d[q:q + 8] == BEEF + b'\x00\x00\x00\x02':
                q += 12
            return self.object(q)[0][1]
        return d[p:p + n].hex()

    def object(self, p):
        """(class, {name: value}), end of an object at p."""
        d = self.d
        assert d[p:p + 8] == CLASS, hex(p)
        cls, p = cstr(d, p + 8)
        props = {}
        while d[p] == 1:
            name, p = cstr(d, p + 1)
            typ, p = cstr(d, p)
            n = u32(d, p)
            props[name] = self.value(typ, p + 4, n - 4)
            p += n
        assert d[p] == 0, hex(p)
        return (cls, props), p + 1

    # chunks
    def chunks(self):
        """(kind, object id, class, props) per top-level object, in file order."""
        d = self.d
        for m in re.finditer(re.escape(CLASS) + b'(....)', d, re.S):
            s = m.start()
            n = u32(d, s + 8)
            if not 2 <= n < 96 or s < 24:
                continue
            cls = d[s + 12:s + 11 + n]
            if not re.fullmatch(rb'[A-Za-z_][A-Za-z0-9_:]*', cls):
                continue
            cls = cls.decode()
            crc = zlib.crc32(cls.lower().encode())
            if cls == INSTANCE and u32(d, s - 24) == 5 and u32(d, s - 16) == 7 and u32(d, s - 12) == crc:
                yield 'instance', u32(d, s - 20), cls, self.object(s)[0][1]
            elif u32(d, s - 16) == 7 and u32(d, s - 12) == crc:
                yield 'props', u32(d, s - 4), cls, self.object(s)[0][1]

    def objects(self):
        """Every instance in file order, joined with its class properties (cls None if it has none)."""
        props, insts = {}, []
        for kind, oid, cls, p in self.chunks():
            if kind == 'props':
                props[oid] = (cls, p)
            else:
                insts.append((oid, p))
        out = []
        for i, (oid, inst) in enumerate(insts):
            cls, p = props.get(oid, (None, {})) if oid else (None, {})
            out.append(Obj(i, oid, inst, cls, p))
        return out
