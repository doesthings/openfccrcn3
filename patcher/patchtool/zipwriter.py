"""Zip rewriting that copies compressed member streams verbatim.

Recompressing a 700 MB archive changes thousands of members for no reason
and wastes minutes, so the writer below copies each member's deflate stream
byte for byte and only encodes the members we actually change.

Only classic zip (no zip64) is supported, which is what APKs use.
"""
from __future__ import annotations

import struct
import zlib

LOCAL_SIG = b"PK\x03\x04"
CENTRAL_SIG = b"PK\x01\x02"
END_SIG = b"PK\x05\x06"


class ZipFormatError(RuntimeError):
    pass


class Member:
    __slots__ = (
        "name", "flags", "method", "mtime", "mdate", "crc", "csize", "usize",
        "internal_attr", "external_attr", "create_system", "extra", "comment",
        "local_offset", "data_offset",
    )


def _read_exact(handle, size):
    data = handle.read(size)
    if len(data) != size:
        raise ZipFormatError("unexpected end of archive")
    return data


def read_directory(handle):
    handle.seek(0, 2)
    size = handle.tell()
    tail = min(size, 65557)
    handle.seek(size - tail)
    block = handle.read(tail)
    pos = block.rfind(END_SIG)
    if pos < 0:
        raise ZipFormatError("end of central directory not found")
    (_, disk, cd_disk, entries_disk, entries, cd_size, cd_offset,
     comment_len) = struct.unpack_from("<4sHHHHIIH", block, pos)
    if disk or cd_disk or entries != entries_disk:
        raise ZipFormatError("multi-disk archives are not supported")
    comment = block[pos + 22: pos + 22 + comment_len]
    handle.seek(cd_offset)
    members = []
    for _ in range(entries):
        header = _read_exact(handle, 46)
        if header[:4] != CENTRAL_SIG:
            raise ZipFormatError("bad central directory entry: %r" % header[:4])
        (sig, made_by, _needed, flags, method, mtime, mdate, crc, csize, usize,
         name_len, extra_len, comment_len, _disk, internal_attr, external_attr,
         offset) = struct.unpack("<4sHHHHHHIIIHHHHHII", header)
        if sig != CENTRAL_SIG:
            raise ZipFormatError("bad central directory entry")
        position = handle.tell()
        name = _read_exact(handle, name_len)
        extra = _read_exact(handle, extra_len)
        comment = _read_exact(handle, comment_len)
        member = Member()
        member.name = name.decode("utf-8", "replace")
        member.flags = flags
        member.method = method
        member.mtime = mtime
        member.mdate = mdate
        member.crc = crc
        member.csize = csize
        member.usize = usize
        member.internal_attr = internal_attr
        member.external_attr = external_attr
        member.create_system = made_by >> 8
        member.extra = extra
        member.comment = comment
        member.local_offset = offset
        member.data_offset = 0
        members.append(member)
        handle.seek(position + name_len + extra_len + comment_len)

    for member in members:
        member.data_offset = _data_offset(handle, member.local_offset)
    return members, comment


def _data_offset(handle, local_offset):
    handle.seek(local_offset)
    header = _read_exact(handle, 30)
    fields = struct.unpack("<4sHHHHHIIIHH", header)
    sig, _, _, _, _, _, _, _, _, name_len, extra_len = fields
    if sig != LOCAL_SIG:
        raise ZipFormatError("bad local header at %d" % local_offset)
    return local_offset + 30 + name_len + extra_len


def _write_local(handle, member, crc, csize, usize, method, extra):
    name = member.name.encode("utf-8")
    flags = member.flags & ~0x0008  # sizes are always present in our output
    handle.write(struct.pack(
        "<4sHHHHHIIIHH", LOCAL_SIG, 20, flags, method, member.mtime, member.mdate,
        crc, csize, usize, len(name), len(extra)))
    handle.write(name)
    handle.write(extra)


def rewrite(source_path, output_path, replace=None, drop=None, add=None, comment=b""):
    """Rewrite source_path into output_path.

    replace: dict name -> (bytes, method) for members whose payload changes
    drop:    set of member names to omit
    add:     list of (name, bytes, method) appended at the end
    Unchanged members keep their exact compressed bytes.
    """
    replace = replace or {}
    drop = set(drop or ())
    add = add or []

    with open(source_path, "rb") as src:
        members, source_comment = read_directory(src)
        if comment == b"":
            comment = source_comment
        records = []
        with open(output_path, "wb") as out:
            for member in members:
                if member.name in drop:
                    continue
                offset = out.tell()
                if member.name in replace:
                    payload, method = replace[member.name]
                    crc = zlib.crc32(payload) & 0xFFFFFFFF
                    if method == zipfile_stored():
                        blob = payload
                    else:
                        compressor = zlib.compressobj(9, zlib.DEFLATED, -15)
                        blob = compressor.compress(payload) + compressor.flush()
                    extra = b""
                    _write_local(out, member, crc, len(blob), len(payload), method, extra)
                    out.write(blob)
                    records.append((member, crc, len(blob), len(payload), method, extra, offset))
                else:
                    src.seek(member.data_offset)
                    blob = _read_exact(src, member.csize)
                    extra = b""
                    _write_local(out, member, member.crc, member.csize, member.usize,
                                 member.method, extra)
                    out.write(blob)
                    records.append((member, member.crc, member.csize, member.usize,
                                    member.method, extra, offset))

            for name, payload, method in add:
                member = _new_member(name, method)
                offset = out.tell()
                crc = zlib.crc32(payload) & 0xFFFFFFFF
                if method == zipfile_stored():
                    blob = payload
                else:
                    compressor = zlib.compressobj(9, zlib.DEFLATED, -15)
                    blob = compressor.compress(payload) + compressor.flush()
                extra = b""
                _write_local(out, member, crc, len(blob), len(payload), method, extra)
                out.write(blob)
                records.append((member, crc, len(blob), len(payload), method, extra, offset))

            cd_offset = out.tell()
            for member, crc, csize, usize, method, extra, offset in records:
                name = member.name.encode("utf-8")
                out.write(struct.pack(
                    "<4sHHHHHHIIIHHHHHII", CENTRAL_SIG, (member.create_system << 8) | 20, 20,
                    member.flags & ~0x0008, method, member.mtime, member.mdate, crc, csize,
                    usize, len(name), len(extra), len(member.comment), 0,
                    member.internal_attr, member.external_attr, offset))
                out.write(name)
                out.write(extra)
                out.write(member.comment)
            cd_size = out.tell() - cd_offset
            out.write(struct.pack("<4sHHHHIIH", END_SIG, 0, 0, len(records), len(records),
                                  cd_size, cd_offset, len(comment)))
            out.write(comment)
    return output_path


def zipfile_stored():
    return 0


def _new_member(name, method):
    member = Member()
    member.name = name
    member.flags = 0
    member.method = method
    member.mtime = 0
    member.mdate = 0x21  # 1980-01-01
    member.crc = 0
    member.csize = 0
    member.usize = 0
    member.internal_attr = 0
    member.external_attr = 0o100644 << 16
    member.create_system = 3
    member.extra = b""
    member.comment = b""
    member.local_offset = 0
    member.data_offset = 0
    return member
