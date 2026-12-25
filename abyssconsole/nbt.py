"""Minecraft's NBT format, enough to edit a .dat file and write everything else back byte for byte.

A compound is {name: [type, value]}, a list is [type, [values]]. Floats and number arrays stay raw bytes.
"""
import gzip
import io
import struct

INTS = {1: ">b", 2: ">h", 3: ">i", 4: ">q"}
RAW = {5: 4, 6: 8}  # float, double
ARRAYS = {7: 1, 11: 4, 12: 8}
STRING, LIST, COMPOUND = 8, 9, 10


def _take(f, n):
    data = f.read(n)
    if n < 0 or len(data) != n:
        raise ValueError("The file is cut off or damaged.")
    return data


def _text(f):
    return _take(f, struct.unpack(">H", _take(f, 2))[0]).decode("utf-8", "surrogateescape")


def _payload(f, kind, depth=0):
    if depth > 200:
        raise ValueError("Nested too deeply.")
    if kind in INTS:
        return struct.unpack(INTS[kind], _take(f, struct.calcsize(INTS[kind])))[0]
    if kind in RAW:
        return _take(f, RAW[kind])
    if kind in ARRAYS:
        head = _take(f, 4)
        return head + _take(f, struct.unpack(">i", head)[0] * ARRAYS[kind])
    if kind == STRING:
        return _text(f)
    if kind == LIST:
        inner, count = _take(f, 1)[0], struct.unpack(">i", _take(f, 4))[0]
        return [inner, [_payload(f, inner, depth + 1) for _ in range(max(count, 0))]]
    if kind == COMPOUND:
        out = {}
        while (t := _take(f, 1)[0]):
            name = _text(f)
            out[name] = [t, _payload(f, t, depth + 1)]
        return out
    raise ValueError("Unknown tag in the file.")


def _write_text(out, text):
    raw = text.encode("utf-8", "surrogateescape")
    out.write(struct.pack(">H", len(raw)) + raw)


def _write(out, kind, value):
    if kind in INTS:
        out.write(struct.pack(INTS[kind], value))
    elif kind in RAW or kind in ARRAYS:
        out.write(value)
    elif kind == STRING:
        _write_text(out, value)
    elif kind == LIST:
        out.write(struct.pack(">bi", value[0], len(value[1])))
        for item in value[1]:
            _write(out, value[0], item)
    else:
        for name, (t, v) in value.items():
            out.write(bytes([t]))
            _write_text(out, name)
            _write(out, t, v)
        out.write(b"\0")


def loads(data):
    """The root compound of a gzipped .dat file."""
    f = io.BytesIO(gzip.decompress(data))
    if _take(f, 1)[0] != COMPOUND:
        raise ValueError("Not a Minecraft data file.")
    _text(f)
    return _payload(f, COMPOUND)


def dumps(root):
    out = io.BytesIO()
    out.write(b"\x0a\0\0")
    _write(out, COMPOUND, root)
    return gzip.compress(out.getvalue())
