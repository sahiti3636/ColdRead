"""The five pilot idioms.

An idiom picks a structure once per format, then fills samples with values. Each sample is an
ordered list of (field id, bytes) that covers the whole file, so offsets are never hand-computed.
"""

from dataclasses import dataclass, field
from random import Random

LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
TEXT = LETTERS + LETTERS.lower() + "0123456789 _-."
MAGIC_LEN = 4
LENGTH_LEN = 2
PREAMBLE_LEN = MAGIC_LEN + LENGTH_LEN
MIN_BLOB = 16
MAX_FILE = 400

Piece = tuple[str, bytes]


@dataclass
class FieldDef:
    id: str
    path: str
    type: str  # u1 | u2 | u4 | str | bytes
    anchored: str | None = None  # the observable structure this value cross-checks against
    is_free: bool = False  # an integer whose value is unconstrained
    is_giveaway: bool = False
    end_is_derived: bool = False  # its end is fixed by an earlier length or count field

    @property
    def int_width(self) -> int | None:
        return {"u1": 1, "u2": 2, "u4": 4}.get(self.type)


@dataclass
class Structure:
    """One format's fixed design. `params` holds whatever its idiom's fill function needs."""

    idiom: str
    endian: str
    magic: bytes
    fields: list[FieldDef]
    seq: str  # the idiom's part of the .ksy `seq`
    types: str = ""
    has_blob: bool = True
    min_large: int = 260
    params: dict = field(default_factory=dict)
    varied: bool = False  # variation set only: layouts the training formats never use

    def pack(self, value: int, width: int) -> bytes:
        return value.to_bytes(width, "little" if self.endian == "le" else "big")


def _free_int(rng: Random, width: int) -> int:
    return rng.randrange(1, 256 ** width)


def _random_bytes(rng: Random, n: int) -> bytes:
    return bytes(rng.randrange(256) for _ in range(n))


# --- fixed_header -----------------------------------------------------------------------------

def design_fixed_header(rng: Random, s: Structure) -> None:
    chosen = rng.sample(["version", "flags", "kind", "payload_size", "free"],
                        rng.randrange(3, 6) if s.varied else rng.randrange(2, 5))
    if chosen[-1] == "free":  # a free integer next to the blob would merge into it
        swap = rng.randrange(len(chosen) - 1)
        chosen[-1], chosen[swap] = chosen[swap], chosen[-1]
    params: dict = {"order": chosen}
    for name in chosen:
        width = 1
        if name == "version":
            params["version"] = rng.randrange(1, 10)
        elif name == "kind":
            params["kinds"] = rng.sample(range(1, 9), rng.randrange(2, 5))
        elif name == "flags":
            width = rng.choice([1, 2])
            bits = rng.sample(range(8), rng.randrange(2, 5))
            values = [1 << b for b in bits]
            if width == 2:  # at least one value must reach the top byte
                values = [v << 8 if i % 2 == 0 else v for i, v in enumerate(values)]
            params["flags"] = values
        elif name == "payload_size":
            width = 2
        elif name == "free":
            width = rng.choice([1, 2, 4])
        params[f"{name}_width"] = width
        s.fields.append(FieldDef(
            name if name != "free" else "value", name if name != "free" else "value", f"u{width}",
            anchored="blob_length" if name == "payload_size" else None, is_free=name == "free"))
        s.seq += f"  - {{id: {name if name != 'free' else 'value'}, type: u{width}}}\n"
    s.params = params
    prefix = PREAMBLE_LEN + sum(params[f"{n}_width"] for n in chosen)
    if "payload_size" in chosen:
        s.min_large = max(s.min_large, 256 + prefix)


def fill_fixed_header(rng: Random, s: Structure, size: int) -> list[Piece]:
    p = s.params
    blob_len = size - PREAMBLE_LEN - sum(p[f"{n}_width"] for n in p["order"])
    pieces = []
    for name in p["order"]:
        width = p[f"{name}_width"]
        value = {
            "version": lambda: p["version"],
            "kind": lambda: rng.choice(p["kinds"]),
            "flags": lambda: rng.choice(p["flags"]),
            "payload_size": lambda: blob_len,
            "free": lambda: _free_int(rng, width),
        }[name]()
        pieces.append((name if name != "free" else "value", s.pack(value, width)))
    return pieces


# --- lp_string --------------------------------------------------------------------------------

def design_lp_string(rng: Random, s: Structure) -> None:
    order = ["name_len", "name"]
    if s.varied:  # a constant before the length, or a small enum between the length and the text
        extra = rng.choice(["version", "kind"])
        order.insert(0 if extra == "version" else 1, extra)
        s.params = {"version": [rng.randrange(1, 10)], "kind": rng.sample(range(1, 9), rng.randrange(2, 5))}
    s.params["order"] = order
    for name in order:
        s.fields.append({"name_len": FieldDef(name, name, "u1", anchored="string_length"),
                         "name": FieldDef(name, name, "str", end_is_derived=True)}.get(name, FieldDef(name, name, "u1")))
        s.seq += ("  - {id: name, type: str, size: name_len, encoding: ASCII}\n" if name == "name"
                  else f"  - {{id: {name}, type: u1}}\n")


def fill_lp_string(rng: Random, s: Structure, size: int) -> list[Piece]:
    order = s.params["order"]
    longest = min(255, size - PREAMBLE_LEN - (len(order) - 1) - MIN_BLOB)
    n = rng.randrange(6, longest + 1)
    text = "".join(rng.choice(TEXT) for _ in range(n)).encode()
    return [(f, text if f == "name" else s.pack(n if f == "name_len" else rng.choice(s.params[f]), 1)) for f in order]


# --- records, shared by count_array and fixed_array -------------------------------------------

RECORD = ("marker", "reading", "status")


def _design_records(rng: Random, s: Structure) -> None:
    width = rng.choice([1, 2, 4] if s.varied else [1, 2])
    s.params = {"marker": rng.randrange(1, 256), "width": width,
                "enums": rng.sample(range(1, 9), rng.randrange(2, 5))}
    order = RECORD
    if s.varied:  # `reading` never comes last, where it would run into the blob
        order = rng.choice([("reading", "marker", "status"), ("status", "reading", "marker"),
                            ("reading", "status", "marker")])
    s.params["record"] = order
    s.types = "types:\n  record:\n    seq:\n"
    for name in order:
        kind = f"u{width}" if name == "reading" else "u1"
        s.fields.append(FieldDef(name, f"records/{name}", kind, is_free=name == "reading"))
        s.types += f"      - {{id: {name}, type: {kind}}}\n"


def _fill_records(rng: Random, s: Structure, count: int) -> list[Piece]:
    p = s.params
    pieces = []
    for _ in range(count):
        values = {"marker": s.pack(p["marker"], 1), "reading": s.pack(_free_int(rng, p["width"]), p["width"]),
                  "status": s.pack(rng.choice(p["enums"]), 1)}
        pieces += [(name, values[name]) for name in p["record"]]
    return pieces


def design_count_array(rng: Random, s: Structure) -> None:
    s.has_blob = rng.choice([True, False])
    s.fields.append(FieldDef("num_records", "num_records", "u1", anchored="record_count"))
    _design_records(rng, s)
    s.fields[-1].end_is_derived = True
    s.seq = ("  - {id: num_records, type: u1}\n"
             "  - {id: records, type: record, repeat: expr, repeat-expr: num_records}\n")


def fill_count_array(rng: Random, s: Structure, size: int) -> list[Piece]:
    stride = s.params["width"] + 2
    room = size - PREAMBLE_LEN - 1
    count = rng.randrange(2, (room - MIN_BLOB) // stride + 1) if s.has_blob else room // stride
    return [("num_records", s.pack(count, 1))] + _fill_records(rng, s, count)


def design_fixed_array(rng: Random, s: Structure) -> None:
    _design_records(rng, s)
    s.params["count"] = rng.randrange(3, 9)
    s.seq = f"  - {{id: records, type: record, repeat: expr, repeat-expr: {s.params['count']}}}\n"


def fill_fixed_array(rng: Random, s: Structure, size: int) -> list[Piece]:
    return _fill_records(rng, s, s.params["count"])


# --- tlv_chunks -------------------------------------------------------------------------------

def design_tlv_chunks(rng: Random, s: Structure) -> None:
    s.has_blob = False  # with no count or terminator, a blob could not be told from more chunks
    s.params = {"tags": rng.sample(range(1, 33), rng.randrange(2, 5))}
    order = ("tag", "len")
    if s.varied:
        order = rng.choice([("len", "tag"), ("tag", "version", "len")])
        s.params["version"] = rng.randrange(1, 10)
    s.params["chunk"] = order
    s.types = "types:\n  chunk:\n    seq:\n"
    for name in order:
        s.fields.append(FieldDef(name, f"chunks/{name}", "u1",
                                 anchored="chunk_payload_length" if name == "len" else None))
        s.types += f"      - {{id: {name}, type: u1}}\n"
    s.fields.append(FieldDef("payload", "chunks/payload", "bytes", end_is_derived=True))
    s.types += "      - {id: payload, size: len}\n"
    s.seq = "  - {id: chunks, type: chunk, repeat: eos}\n"


def fill_tlv_chunks(rng: Random, s: Structure, size: int) -> list[Piece]:
    pieces, room = [], size - PREAMBLE_LEN
    order = s.params["chunk"]
    head = len(order)
    while room >= head + 4:  # the chunk's header and at least 4 payload bytes
        n = min(rng.randrange(4, 41), room - head)
        if room - head - n < head + 4:
            n = room - head  # absorb a remainder too small for another chunk
        values = {"tag": rng.choice(s.params["tags"]), "len": n, "version": s.params.get("version")}
        pieces += [(name, s.pack(values[name], 1)) for name in order] + [("payload", _random_bytes(rng, n))]
        room -= head + n
    return pieces


IDIOMS = {
    "fixed_header": (design_fixed_header, fill_fixed_header),
    "lp_string": (design_lp_string, fill_lp_string),
    "count_array": (design_count_array, fill_count_array),
    "tlv_chunks": (design_tlv_chunks, fill_tlv_chunks),
    "fixed_array": (design_fixed_array, fill_fixed_array),
}


def design(rng: Random, idiom: str, endian: str, varied: bool = False) -> Structure:
    s = Structure(
        idiom=idiom, endian=endian,
        magic="".join(rng.choice(LETTERS) for _ in range(MAGIC_LEN)).encode(),
        fields=[FieldDef("magic", "magic", "bytes", is_giveaway=True),
                FieldDef("file_len", "file_len", "u2", anchored="file_size", is_giveaway=True)],
        seq="", varied=varied)
    IDIOMS[idiom][0](rng, s)
    if s.has_blob:
        s.fields.append(FieldDef("blob", "blob", "bytes", is_giveaway=True))
    return s


def fill(rng: Random, s: Structure, size: int) -> list[Piece]:
    """One sample. The final size can fall slightly below `size` when records do not divide it."""
    body = IDIOMS[s.idiom][1](rng, s, size)
    if s.has_blob:
        body.append(("blob", _random_bytes(rng, size - PREAMBLE_LEN - sum(len(b) for _, b in body))))
    total = PREAMBLE_LEN + sum(len(b) for _, b in body)
    return [("magic", s.magic), ("file_len", s.pack(total, LENGTH_LEN))] + body


def to_ksy(s: Structure, format_id: str) -> str:
    blob = "  - {id: blob, size-eos: true}\n" if s.has_blob else ""
    magic = ", ".join(f"0x{b:02x}" for b in s.magic)
    return (f"meta:\n  id: {format_id}\n  endian: {s.endian}\nseq:\n"
            f"  - {{id: magic, contents: [{magic}]}}\n  - {{id: file_len, type: u2}}\n"
            f"{s.seq}{blob}{s.types}")
