"""Minimal Android binary XML (AXML) reader/writer.

Only what the patcher needs: locate the <application> element and append a
single <provider> child, growing the string pool and resource map in place.

The implementation is deliberately conservative: existing chunks are copied
byte-for-byte, and only the string pool, the resource map and the injected
elements are re-encoded.  This keeps the rest of a large vendor manifest
untouched.
"""

from __future__ import annotations

import struct

RES_STRING_POOL_TYPE = 0x0001
RES_XML_TYPE = 0x0003
RES_XML_RESOURCE_MAP_TYPE = 0x0180
RES_XML_START_NAMESPACE_TYPE = 0x0100
RES_XML_END_NAMESPACE_TYPE = 0x0101
RES_XML_START_ELEMENT_TYPE = 0x0102
RES_XML_END_ELEMENT_TYPE = 0x0103
RES_XML_CDATA_TYPE = 0x0104

UTF8_FLAG = 0x100
SORTED_FLAG = 0x1

# Data types used by Res_value.
TYPE_NULL = 0x00
TYPE_STRING = 0x03
TYPE_INT_DEC = 0x10
TYPE_INT_BOOLEAN = 0x12

ANDROID_NS_URI = "http://schemas.android.com/apk/res/android"
NO_ENTRY = 0xFFFFFFFF

# android.R.attr ids that are stable across every API level.
ATTR_IDS = {
    "label": 0x01010001,
    "name": 0x01010003,
    "enabled": 0x0101000E,
    "exported": 0x01010010,
    "authorities": 0x01010018,
    "initOrder": 0x0101001A,
    "grantUriPermissions": 0x0101001B,
    "launchMode": 0x0101001D,
}


class AxmlError(RuntimeError):
    pass


class Chunk:
    __slots__ = ("type", "header_size", "size", "offset", "raw")

    def __init__(self, type_, header_size, size, offset, raw):
        self.type = type_
        self.header_size = header_size
        self.size = size
        self.offset = offset
        self.raw = raw


class StringPool:
    def __init__(self, strings, raw_strings, styles, utf8, flags, style_count=0):
        self.strings = strings
        self.raw_strings = raw_strings  # complete encoded segment per string
        self.styles = styles  # raw style-offset + style data block, or b""
        self.utf8 = utf8
        self.flags = flags
        self._style_count = style_count

    @classmethod
    def parse(cls, chunk):
        header_size = struct.unpack_from("<H", chunk.raw, 2)[0]
        string_count, style_count, flags, strings_start, styles_start = struct.unpack_from(
            "<IIIII", chunk.raw, 8
        )
        if header_size < 28:
            raise AxmlError("unsupported string pool header size %d" % header_size)
        utf8 = bool(flags & UTF8_FLAG)
        offsets = list(struct.unpack_from("<%dI" % string_count, chunk.raw, header_size))
        strings = []
        raw_strings = []
        base = strings_start
        for off in offsets:
            p = base + off
            if utf8:
                p, u16len = _read_len8(chunk.raw, p)
                p, blen = _read_len8(chunk.raw, p)
                value = bytes(chunk.raw[p : p + blen]).decode("utf-8", "replace")
                p += blen + 1
            else:
                u16len = struct.unpack_from("<H", chunk.raw, p)[0]
                p += 2
                value = bytes(chunk.raw[p : p + u16len * 2]).decode("utf-16-le", "replace")
                p += u16len * 2 + 2
            strings.append(value)
            raw_strings.append(bytes(chunk.raw[base + off : p]))
        styles = b""
        if style_count:
            style_offsets_end = header_size + 4 * string_count + 4 * style_count
            style_offsets = bytes(chunk.raw[header_size + 4 * string_count : style_offsets_end])
            styles = style_offsets + bytes(chunk.raw[styles_start : chunk.size])
        return cls(strings, raw_strings, styles, utf8, flags, style_count)

    def index_of(self, value, start=0):
        try:
            return self.strings.index(value, start)
        except ValueError:
            return -1

    def add(self, value):
        idx = self.index_of(value)
        if idx >= 0:
            return idx
        self.strings.append(value)
        self.raw_strings.append(None)
        return len(self.strings) - 1

    def build(self):
        flags = self.flags & ~SORTED_FLAG
        if self.utf8:
            flags |= UTF8_FLAG
        else:
            flags &= ~UTF8_FLAG
        n = len(self.strings)
        style_count = self.styles_count()
        payload = bytearray()
        offsets = []
        for raw, value in zip(self.raw_strings, self.strings):
            offsets.append(len(payload))
            if raw is None:
                raw = _encode_utf8_string(value) if self.utf8 else _encode_utf16_string(value)
            payload += raw
        while len(payload) % 4:
            payload.append(0)
        header_size = 28
        strings_start = header_size + 4 * n + 4 * style_count
        styles_start = strings_start + len(payload) if style_count else 0
        chunk_size = styles_start + len(self.styles) if style_count else strings_start + len(payload)
        out = bytearray()
        out += struct.pack("<HHI", RES_STRING_POOL_TYPE, header_size, chunk_size)
        out += struct.pack("<IIIII", n, style_count, flags, strings_start, styles_start)
        for off in offsets:
            out += struct.pack("<I", off)
        out += payload
        if style_count:
            out += self.styles
        return bytes(out)

    def styles_count(self):
        if not self.styles:
            return 0
        return self._style_count

    def encode_index(self, value):
        """Return the string index, appending when needed."""
        return self.add(value)


def _read_len8(data, p):
    v = data[p]
    p += 1
    if v & 0x80:
        v = ((v & 0x7F) << 8) | data[p]
        p += 1
    return p, v


def _encode_len8(n):
    if n > 0x7FFF:
        raise AxmlError("string too long")
    if n > 0x7F:
        return bytes([0x80 | (n >> 8), n & 0xFF])
    return bytes([n])


def _encode_utf8_string(value):
    raw = value.encode("utf-8")
    u16 = len(value.encode("utf-16-le")) // 2
    return _encode_len8(u16) + _encode_len8(len(raw)) + raw + b"\x00"


def _encode_utf16_string(value):
    raw = value.encode("utf-16-le")
    n = len(raw) // 2
    if n > 0x7FFF:
        raise AxmlError("string too long")
    if n > 0x7F:
        head = struct.pack("<H", 0x8000 | n)
    else:
        head = struct.pack("<H", n)
    return head + raw + b"\x00\x00"


class Element:
    __slots__ = ("ns", "name", "attrs", "line")

    def __init__(self, ns, name, attrs, line=0):
        self.ns = ns
        self.name = name
        self.attrs = attrs
        self.line = line


class Document:
    def __init__(self, data):
        if len(data) < 8:
            raise AxmlError("file too small")
        root_type, root_header, root_size = struct.unpack_from("<HHI", data, 0)
        if root_type != RES_XML_TYPE or root_header != 8:
            raise AxmlError("not a binary XML document")
        if root_size != len(data):
            raise AxmlError("declared size %d != file size %d" % (root_size, len(data)))
        self.data = data
        self.chunks = []
        pos = 8
        while pos < len(data):
            if pos + 8 > len(data):
                raise AxmlError("truncated chunk header at %d" % pos)
            ctype, hsize, csize = struct.unpack_from("<HHI", data, pos)
            if hsize < 8 or csize < hsize or pos + csize > len(data):
                raise AxmlError("bad chunk at %d" % pos)
            self.chunks.append(Chunk(ctype, hsize, csize, pos, data[pos : pos + csize]))
            pos += csize
        pool_chunks = [c for c in self.chunks if c.type == RES_STRING_POOL_TYPE]
        if not pool_chunks:
            raise AxmlError("missing string pool")
        self.pool = StringPool.parse(pool_chunks[0])
        self.pool_chunk = pool_chunks[0]
        self.resmap_chunk = next((c for c in self.chunks if c.type == RES_XML_RESOURCE_MAP_TYPE), None)
        self.resmap = []
        if self.resmap_chunk is not None:
            count = (self.resmap_chunk.size - self.resmap_chunk.header_size) // 4
            self.resmap = list(struct.unpack_from("<%dI" % count, self.resmap_chunk.raw, self.resmap_chunk.header_size))

    # -- element helpers -------------------------------------------------
    def element_name(self, chunk):
        if chunk.type != RES_XML_START_ELEMENT_TYPE:
            return None
        name_idx = struct.unpack_from("<I", chunk.raw, 20)[0]
        return self.pool.strings[name_idx]

    def find_application(self):
        depth = 0
        app_start = None
        for i, chunk in enumerate(self.chunks):
            if chunk.type == RES_XML_START_ELEMENT_TYPE:
                name = self.element_name(chunk)
                if name == "application":
                    app_start = i
                    depth = 1
                    break
        if app_start is None:
            raise AxmlError("<application> not found")
        end = None
        for j in range(app_start + 1, len(self.chunks)):
            c = self.chunks[j]
            if c.type == RES_XML_START_ELEMENT_TYPE:
                depth += 1
            elif c.type == RES_XML_END_ELEMENT_TYPE:
                depth -= 1
                if depth == 0:
                    end = j
                    break
        if end is None:
            raise AxmlError("unterminated <application>")
        return app_start, end

    def resource_id_for_name(self, name_index):
        if name_index < len(self.resmap):
            return self.resmap[name_index]
        return 0

    def attr_index(self, res_id, name):
        """Find the string index for an attribute, adding it if necessary."""
        for idx, rid in enumerate(self.resmap):
            if rid == res_id:
                return idx
        idx = self.pool.add(name)
        while len(self.resmap) < idx:
            self.resmap.append(0)
        if len(self.resmap) == idx:
            self.resmap.append(res_id)
        else:
            self.resmap[idx] = res_id
        return idx

    def ns_index(self, uri):
        idx = self.pool.index_of(uri)
        if idx < 0:
            raise AxmlError("namespace %r missing from string pool" % uri)
        return idx

    # -- serialisation ---------------------------------------------------
    def build_element(self, element, ns_index):
        name_idx = self.pool.add(element.name)
        attrs = []
        for attr in element.attrs:
            attrs.append(attr)
        size = 16 + 20 + 20 * len(attrs)
        out = bytearray()
        out += struct.pack("<HHIII", RES_XML_START_ELEMENT_TYPE, 16, size, element.line, NO_ENTRY)
        out += struct.pack("<IIHHHHHH", ns_index, name_idx, 20, 20, len(attrs), 0, 0, 0)
        for attr in attrs:
            out += attr.pack()
        return bytes(out)

    def build_end_element(self, element, ns_index):
        name_idx = self.pool.add(element.name)
        out = bytearray()
        out += struct.pack("<HHIII", RES_XML_END_ELEMENT_TYPE, 16, 24, element.line, NO_ENTRY)
        out += struct.pack("<II", ns_index, name_idx)
        return bytes(out)

    def build(self, extra_chunks_before_end=None, replace_start=None):
        """Serialise the document, optionally injecting chunks."""
        chunks = list(self.chunks)
        if extra_chunks_before_end is not None:
            if replace_start is None:
                raise AxmlError("replace_start required")
            chunks[replace_start:replace_start] = extra_chunks_before_end

        pool_bytes = self.pool.build()
        resmap_bytes = None
        if self.resmap_chunk is not None:
            body = b"".join(struct.pack("<I", v & 0xFFFFFFFF) for v in self.resmap)
            resmap_bytes = struct.pack("<HHI", RES_XML_RESOURCE_MAP_TYPE, 8, 8 + len(body)) + body

        out = bytearray()
        out += struct.pack("<HHI", RES_XML_TYPE, 8, 0)
        for chunk in chunks:
            if isinstance(chunk, (bytes, bytearray)):
                out += chunk
                continue
            if chunk.type == RES_STRING_POOL_TYPE:
                out += pool_bytes
            elif chunk.type == RES_XML_RESOURCE_MAP_TYPE and resmap_bytes is not None:
                out += resmap_bytes
            else:
                out += chunk.raw
        struct.pack_into("<I", out, 4, len(out))
        return bytes(out)

    def build_with_injection(self, chunks_to_insert, index):
        chunks = list(self.chunks)
        chunks[index:index] = chunks_to_insert
        self.chunks = chunks
        return self.build()


class Attribute:
    __slots__ = ("ns", "name", "raw", "type", "data")

    def __init__(self, ns, name, raw, type_, data):
        self.ns = ns
        self.name = name
        self.raw = raw
        self.type = type_
        self.data = data

    def pack(self):
        return struct.pack("<IIIHBBI", self.ns, self.name, self.raw, 8, 0, self.type, self.data & 0xFFFFFFFF)


def _string_attr(doc, ns, res_id, attr_name, value):
    name_idx = doc.attr_index(res_id, attr_name)
    value_idx = doc.pool.add(value)
    return Attribute(ns, name_idx, value_idx, TYPE_STRING, value_idx)


def _bool_attr(doc, ns, res_id, attr_name, value):
    name_idx = doc.attr_index(res_id, attr_name)
    return Attribute(ns, name_idx, NO_ENTRY, TYPE_INT_BOOLEAN, 1 if value else 0)


def _int_attr(doc, ns, res_id, attr_name, value):
    name_idx = doc.attr_index(res_id, attr_name)
    return Attribute(ns, name_idx, NO_ENTRY, TYPE_INT_DEC, value)


def _simple_element(doc, name, attrs, children):
    """Build start/end chunks for an element.

    children entries are (tag, attrs, grandchildren) triples; grandchildren
    may be None.  A leaf child is just (tag, attrs, None).
    """
    element = Element(NO_ENTRY, name, attrs, 0)
    chunks = [doc.build_element(element, NO_ENTRY)]
    for child_name, child_attrs, grandchildren in children or []:
        chunks += _simple_element(doc, child_name, child_attrs, grandchildren)
    chunks.append(doc.build_end_element(element, NO_ENTRY))
    return chunks

def has_components(data, provider_class=None, authority=None, activity_class=None, service_class=None):
    """Return True when any requested injected component is already present.

    Detection is deliberately conservative: it looks at element names and
    the string content of their ``name``/``authorities`` attributes.  This
    lets the patcher refuse a second pass instead of duplicating a
    provider, activity, or service in the final manifest.
    """
    wanted = {
        value for value in (provider_class, authority, activity_class, service_class)
        if value
    }
    if not wanted:
        return False
    doc = Document(data)
    app_start, app_end = doc.find_application()
    for chunk in doc.chunks[app_start + 1:app_end]:
        if chunk.type != RES_XML_START_ELEMENT_TYPE:
            continue
        values = _element_string_values(doc, chunk)
        if wanted.intersection(values):
            return True
    return False


def _element_string_values(doc, chunk):
    """Collect string values from an AXML start-element chunk."""
    if len(chunk.raw) < 36:
        return set()
    # ResXMLTree_attrExt begins at offset 16; attribute records follow its
    # 20-byte header.  Each record is ns/name/rawValue/typedValue (20 bytes).
    name_idx, attr_start, attr_size, attr_count = struct.unpack_from("<IHHH", chunk.raw, 20)
    values = set()
    base = 16 + attr_start
    for i in range(attr_count):
        off = base + i * attr_size
        if off + 20 > len(chunk.raw):
            break
        _ns, _name, raw_value, _vp_size, _res0, data_type, data = struct.unpack_from(
            "<IIIHBBI", chunk.raw, off)
        idx = data if data_type == TYPE_STRING else raw_value
        if idx != NO_ENTRY and idx < len(doc.pool.strings):
            values.add(doc.pool.strings[idx])
    return values

def inject_components(data, provider_class, authority, activity_class, label, service_class=None):
    """Append the bootstrap provider, the control activity and (optionally)
    the overlay service to <application> and return the new manifest bytes."""
    doc = Document(data)
    _app_start, app_end = doc.find_application()
    ns = doc.ns_index(ANDROID_NS_URI)

    def name_attr(value):
        return _string_attr(doc, ns, ATTR_IDS["name"], "name", value)

    provider_attrs = [
        name_attr(provider_class),
        _string_attr(doc, ns, ATTR_IDS["authorities"], "authorities", authority),
        _bool_attr(doc, ns, ATTR_IDS["exported"], "exported", False),
        _bool_attr(doc, ns, ATTR_IDS["enabled"], "enabled", True),
    ]
    activity_attrs = [
        name_attr(activity_class),
        _string_attr(doc, ns, ATTR_IDS["label"], "label", label),
        _bool_attr(doc, ns, ATTR_IDS["exported"], "exported", True),
        _int_attr(doc, ns, ATTR_IDS["launchMode"], "launchMode", 1),
    ]
    filter_children = [
        ("action", [_string_attr(doc, ns, ATTR_IDS["name"], "name", "android.intent.action.MAIN")], None),
        ("category", [_string_attr(doc, ns, ATTR_IDS["name"], "name", "android.intent.category.LAUNCHER")], None),
    ]
    chunks = []
    chunks += _simple_element(doc, "provider", provider_attrs, None)
    chunks += _simple_element(doc, "activity", activity_attrs, [
        ("intent-filter", [], filter_children),
    ])
    if service_class:
        service_attrs = [
            _string_attr(doc, ns, ATTR_IDS["name"], "name", service_class),
            _bool_attr(doc, ns, ATTR_IDS["exported"], "exported", False),
        ]
        chunks += _simple_element(doc, "service", service_attrs, None)
    return doc.build_with_injection(chunks, app_end)


def inject_provider(data, class_name, authority):
    """Append a single <provider> to <application>."""
    doc = Document(data)
    app_start, app_end = doc.find_application()
    ns = doc.ns_index(ANDROID_NS_URI)
    attrs = [
        _string_attr(doc, ns, ATTR_IDS["name"], "name", class_name),
        _string_attr(doc, ns, ATTR_IDS["authorities"], "authorities", authority),
        _bool_attr(doc, ns, ATTR_IDS["exported"], "exported", False),
        _bool_attr(doc, ns, ATTR_IDS["enabled"], "enabled", True),
    ]
    chunks = _simple_element(doc, "provider", attrs, None)
    return doc.build_with_injection(chunks, app_end)
