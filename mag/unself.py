#!/usr/bin/env python3
"""Minimal PS3 SELF -> ELF decryptor: disc APP SELFs, and NPDRM SELFs with
a free licence (what a disc game's update package carries).

Keys: tries every (erk, riv) hex pair in a key-string file (one hex string
per line, as found in RPCS3's key_vault) and keeps the pair whose metadata
info decrypts with all-zero padding.

NPDRM (app type 8): the metadata info is first decrypted with the
klicensee (AES-CBC, zero IV), itself first decrypted with NP_KLIC_KEY
(AES-ECB), as RPCS3's SELFDecrypter does. For a free licence the
klicensee is NP_KLIC_FREE; a SELF the game launches itself may instead
need the title's own klicensee, which its launcher hands to
sceNpDrmIsAvailable (MAG 2.12's mage_g.self: a constant in EBOOT.elf; see
docs/RE-METHODS.md). Pass a second file with the klicensee then
NP_KLIC_KEY as hex, one per line (NP_KLIC_FREE and NP_KLIC_KEY are raw
16-byte arrays in RPCS3's binary, not hex strings).

  unself.py <in.self> <out.elf> <keystrings.txt> [klic.txt]
"""
import struct, sys, zlib
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes


def cbc_dec(key, iv, data):
    d = Cipher(algorithms.AES(key), modes.CBC(iv)).decryptor()
    return d.update(data) + d.finalize()


def ctr(key, iv, data):
    d = Cipher(algorithms.AES(key), modes.CTR(iv)).decryptor()
    return d.update(data) + d.finalize()


def ecb_dec(key, data):
    d = Cipher(algorithms.AES(key), modes.ECB()).decryptor()
    return d.update(data) + d.finalize()


def npdrm_licence(b, ctrl_off, ctrl_size):
    """The NPD control info's licence type (1 network, 2 local, 3 free), or None."""
    off = ctrl_off
    while off < ctrl_off + ctrl_size:
        typ, size, _next = struct.unpack('>IIQ', b[off:off + 0x10])
        if typ == 3 and b[off + 0x10:off + 0x14] == b'NPD\0':
            return struct.unpack('>I', b[off + 0x18:off + 0x1c])[0]
        if size == 0:
            break
        off += size
    return None


def find_keys(blob, header, keyfile):
    """The padding blocks only prove erk (in CBC a wrong IV spoils just the
    first block, the metadata key), so riv is checked by decrypting the
    metadata header and requiring sane section and key counts."""
    lines = [l.strip() for l in open(keyfile) if l.strip()]
    erks = [bytes.fromhex(l) for l in lines if len(l) == 64]
    rivs = [bytes.fromhex(l) for l in lines if len(l) == 32]
    for erk in erks:
        for riv in rivs:
            mi = cbc_dec(erk, riv, blob)
            if mi[16:32] != bytes(16) or mi[48:64] != bytes(16):
                continue
            mh = ctr(mi[0:16], mi[32:48], header[:0x20])
            sect_count, key_count = struct.unpack('>II', mh[12:20])
            if 0 < sect_count < 64 and 0 < key_count < 256:
                return mi
    raise SystemExit('no key pair decrypts the metadata')


def main(self_path, out_path, keyfile, klicfile=None):
    b = open(self_path, 'rb').read()
    magic, ver, key_rev, hdr_type, meta_off, hdr_len, data_len = struct.unpack('>4sIHHIQQ', b[:0x20])
    assert magic == b'SCE\0', magic
    (self_type, appinfo_off, elf_off, phdr_off, shdr_off, sect_info_off,
     scever_off, ctrl_off, ctrl_size) = struct.unpack('>9Q', b[0x20:0x68])
    mi_off = 0x20 + meta_off
    blob = b[mi_off:mi_off + 0x40]
    app_type = struct.unpack('>I', b[appinfo_off + 0xc:appinfo_off + 0x10])[0]
    if app_type == 8:
        licence = npdrm_licence(b, ctrl_off, ctrl_size)
        if licence != 3 or not klicfile:
            raise SystemExit(f'NPDRM SELF with licence {licence}: only free licences (3) with a klic file are supported')
        free, klic_key = [bytes.fromhex(l.strip()) for l in open(klicfile) if l.strip()][:2]
        blob = cbc_dec(ecb_dec(klic_key, free), bytes(16), blob)
    mi = find_keys(blob, b[mi_off + 0x40:hdr_len], keyfile)
    mkey, miv = mi[0:16], mi[32:48]
    mh = ctr(mkey, miv, b[mi_off + 0x40:hdr_len])
    sig_len, _, sect_count, key_count, opt_size, _, _ = struct.unpack('>QIIIIII', mh[:0x20])
    sects = [struct.unpack('>QQIIIIIIII', mh[0x20 + i * 0x30:0x50 + i * 0x30]) for i in range(sect_count)]
    kbase = 0x20 + sect_count * 0x30
    keys = [mh[kbase + i * 16:kbase + i * 16 + 16] for i in range(key_count)]
    ehdr = b[elf_off:elf_off + 0x40]
    e_phoff, e_shoff = struct.unpack('>QQ', ehdr[0x20:0x30])
    e_phentsize, e_phnum, e_shentsize, e_shnum = struct.unpack('>HHHH', ehdr[0x36:0x3E])
    phdrs = b[phdr_off:phdr_off + e_phnum * e_phentsize]
    out = bytearray(ehdr)

    def put(off, data):
        if len(out) < off + len(data):
            out.extend(b'\0' * (off + len(data) - len(out)))
        out[off:off + len(data)] = data

    put(e_phoff, phdrs)
    for (doff, dsize, typ, pidx, hashed, sha1_idx, enc, kidx, ividx, comp) in sects:
        if typ != 2:
            continue
        data = b[doff:doff + dsize]
        if enc == 3:
            data = ctr(keys[kidx], keys[ividx], data)
        if comp == 2:
            data = zlib.decompress(data)
        p_offset = struct.unpack('>Q', phdrs[pidx * e_phentsize + 8:pidx * e_phentsize + 16])[0]
        put(p_offset, data)
    if e_shoff and e_shnum and shdr_off:
        put(e_shoff, b[shdr_off:shdr_off + e_shnum * e_shentsize])
    open(out_path, 'wb').write(out)
    print(f'{self_path}: keyrev={key_rev} -> {out_path} ({len(out)} bytes)')


if __name__ == '__main__':
    main(*sys.argv[1:5])
