"""Extended test sets: many more layouts per family, three new families, and a planned field-order by width design.

Nothing here touches the original generator or its frozen sets. Structures use the same field kinds and the same
invariants, so the original renderer, analysis and scorer apply unchanged.
"""

import itertools
import json
import re
import sys
import tempfile
from pathlib import Path
from random import Random

import coldread
from coldread.determinability import analyse
from coldread.generate import MAX_ATTEMPTS, generate_all, tree_hash, violation, write_format
from coldread.idioms import (IDIOMS, LETTERS, TEXT, FieldDef, Piece, Structure, _free_int, _random_bytes, design, fill)
from coldread.schema import normal_form

OLD, NEW = tuple(IDIOMS), ("grid", "sentinel", "directory")
WIDE_OLD, WIDE_NEW = 10, 6  # formats per family, every one a different layout

# The planned factorial. Orders are written with the constant marker as m, the reading as r, the status as s.
ORDERS = {"mrs": ("marker", "reading", "status"), "rms": ("reading", "marker", "status"),
          "srm": ("status", "reading", "marker"), "rsm": ("reading", "status", "marker")}
RESERVED = {("rsm", 4), ("srm", 2)}  # combinations no training arm ever shows
TEST_WIDTHS = (2, 4)
PER_CELL = 6


def cells(arm: str) -> list[tuple[str, int]]:
    """The (order, width) pairs an arm may train on. `base` is the original training design."""
    orders = tuple(ORDERS) if arm in ("order", "both") else ("mrs",)
    widths = (1, 2, 4) if arm in ("width", "both") else (1, 2)
    return [(o, w) for o in orders for w in widths if (o, w) not in RESERVED]


def group(order: str, width: int) -> str:
    """Which planned comparison a test cell belongs to."""
    if (order, width) in RESERVED:
        return "reserved combination"
    return ("trained layout" if width == 2 else "new width") if order == "mrs" else ("new order" if width == 2 else "new order and width")


# --- building blocks --------------------------------------------------------------------------

def _start(rng: Random, idiom: str, endian: str) -> Structure:
    return Structure(idiom=idiom, endian=endian, magic="".join(rng.choice(LETTERS) for _ in range(4)).encode(),
                     fields=[FieldDef("magic", "magic", "bytes", is_giveaway=True),
                             FieldDef("file_len", "file_len", "u2", anchored="file_size", is_giveaway=True)], seq="", varied=True)


def _blob(s: Structure) -> None:
    if s.has_blob:
        s.fields.append(FieldDef("blob", "blob", "bytes", is_giveaway=True))


def _semantic(rng: Random, name: str, width: int) -> list[int]:
    """Possible values: one for a constant, a few for an enum. Two-byte sets reach both bytes."""
    if name in ("version", "revision"):
        return [rng.randrange(1, 10) if width == 1 else rng.randrange(0x101, 0x900)]
    values = rng.sample(range(1, 9), rng.randrange(2, 5))
    return values if width == 1 else [v << 8 if i % 2 == 0 else v for i, v in enumerate(values)]


def _add(rng: Random, s: Structure, name: str, width: int, prefix: str = "") -> str:
    s.params.setdefault("values", {})[name] = (_semantic(rng, name, width), width)
    s.fields.append(FieldDef(name, prefix + name, f"u{width}"))
    return f"{{id: {name}, type: u{width}}}\n"


def _value(rng: Random, s: Structure, name: str) -> Piece:
    values, width = s.params["values"][name]
    return name, s.pack(rng.choice(values), width)


def _lead(rng: Random, s: Structure, most: int) -> list[str]:
    names = rng.sample(["version", "kind", "flags"], rng.randrange(0, most + 1))
    for name in names:
        s.seq += "  - " + _add(rng, s, name, rng.choice([1, 2]))
    return names


def _records(rng: Random, s: Structure, order: tuple[str, ...], width: int) -> None:
    s.params.update(order=order, width=width, marker=rng.randrange(1, 256), enums=rng.sample(range(1, 9), rng.randrange(2, 5)))
    s.types = "types:\n  record:\n    seq:\n"
    for name in order:
        kind = f"u{width}" if name == "reading" else "u1"
        if name in ("level", "revision"):
            s.types += "      - " + _add(rng, s, name, 1, "records/")
            continue
        s.fields.append(FieldDef(name, f"records/{name}", kind, is_free=name == "reading"))
        s.types += f"      - {{id: {name}, type: {kind}}}\n"


def _record(rng: Random, s: Structure) -> list[Piece]:
    p, out = s.params, []
    for name in p["order"]:
        out.append((name, s.pack(p["marker"], 1)) if name == "marker"
                   else (name, s.pack(_free_int(rng, p["width"]), p["width"])) if name == "reading"
                   else (name, s.pack(rng.choice(p["enums"]), 1)) if name == "status" else _value(rng, s, name))
    return out


def _size(pieces: list[Piece]) -> int:
    return sum(len(d) for _, d in pieces)


# --- one draw per family ----------------------------------------------------------------------

def design_wide(rng: Random, family: str, endian: str) -> Structure:
    s = _start(rng, family, endian)
    s.params = {"values": {}}
    if family == "fixed_header":
        names = rng.sample(["version", "revision", "flags", "kind", "payload_size", "value"], rng.randrange(3, 7))
        if names[-1] == "value":
            names.insert(0, names.pop())
        for name in names:
            if name == "payload_size":
                s.fields.append(FieldDef(name, name, "u2", anchored="blob_length"))
                s.seq += "  - {id: payload_size, type: u2}\n"
            elif name == "value":
                s.params["value_width"] = width = rng.choice([1, 2, 4])
                s.fields.append(FieldDef(name, name, f"u{width}", is_free=True))
                s.seq += f"  - {{id: value, type: u{width}}}\n"
            else:
                s.seq += "  - " + _add(rng, s, name, 1 if name in ("version", "kind") else rng.choice([1, 2]))
        s.params["names"] = names
        s.min_large = 300
    elif family == "lp_string":
        s.params["lead"], width = _lead(rng, s, 2), rng.choice([1, 2])
        s.params["len_width"] = width
        s.fields.append(FieldDef("name_len", "name_len", f"u{width}", anchored="string_length"))
        s.seq += f"  - {{id: name_len, type: u{width}}}\n"
        s.params["between"] = [n for n in ("kind", "flags") if n not in s.params["lead"]][:rng.randrange(0, 2)]
        for name in s.params["between"]:
            s.seq += "  - " + _add(rng, s, name, rng.choice([1, 2]))
        s.fields.append(FieldDef("name", "name", "str", end_is_derived=True))
        s.seq += "  - {id: name, type: str, size: name_len, encoding: ASCII}\n"
        s.min_large = 320
    elif family in ("count_array", "fixed_array"):
        s.has_blob = family == "fixed_array" or rng.choice([True, False])
        s.params["lead"] = _lead(rng, s, 1)
        extra = rng.choice([(), ("level",), ("revision",)])
        while True:
            order = tuple(rng.sample(("marker", "reading", "status", *extra), 3 + len(extra)))
            if order[-1] != "reading":
                break
        if family == "count_array":
            s.fields.append(FieldDef("num_records", "num_records", "u1", anchored="record_count"))
            s.seq += "  - {id: num_records, type: u1}\n  - {id: records, type: record, repeat: expr, repeat-expr: num_records}\n"
        else:
            s.params["count"] = rng.randrange(3, 9)
            s.seq += f"  - {{id: records, type: record, repeat: expr, repeat-expr: {s.params['count']}}}\n"
            s.fields[-1].end_is_derived = True  # the repeats settle where the first record begins
        _records(rng, s, order, rng.choice([1, 2, 4]))
        s.fields[-1].end_is_derived = True
    elif family == "tlv_chunks":
        s.has_blob = False
        s.params["lead"] = _lead(rng, s, 1)
        s.fields[-1].end_is_derived = True
        names = ["tag", "len", *rng.sample(["version", "flags2"], rng.randrange(0, 3))]
        rng.shuffle(names)
        s.params.update(chunk=names, tags=rng.sample(range(1, 33), rng.randrange(2, 5)), len_width=rng.choice([1, 2]))
        s.types = "types:\n  chunk:\n    seq:\n"
        for name in names:
            if name == "len":
                s.fields.append(FieldDef("len", "chunks/len", f"u{s.params['len_width']}", anchored="chunk_payload_length"))
                s.types += f"      - {{id: len, type: u{s.params['len_width']}}}\n"
            elif name == "tag":
                s.fields.append(FieldDef("tag", "chunks/tag", "u1"))
                s.types += "      - {id: tag, type: u1}\n"
            else:
                s.types += "      - " + _add(rng, s, "revision" if name == "version" else "level", rng.choice([1, 2]), "chunks/")
        s.params["chunk"] = [{"version": "revision", "flags2": "level"}.get(n, n) for n in names]
        s.fields.append(FieldDef("payload", "chunks/payload", "bytes", end_is_derived=True))
        s.types += "      - {id: payload, size: len}\n"
        s.seq += "  - {id: chunks, type: chunk, repeat: eos}\n"
        s.min_large = 330
    elif family == "grid":  # two dimensions whose product sizes the data
        s.params["lead"] = _lead(rng, s, 2)
        s.params["cell"] = cell = rng.choice([1, 2, 3])
        s.fields += [FieldDef("rows", "rows", "u1", anchored="rows"), FieldDef("cols", "cols", "u1", anchored="cols")]
        s.seq += "  - {id: rows, type: u1}\n  - {id: cols, type: u1}\n"
        s.params["between"] = [n for n in ("kind", "flags") if n not in s.params["lead"]][:rng.randrange(0, 2)]
        for name in s.params["between"]:
            s.seq += "  - " + _add(rng, s, name, rng.choice([1, 2]))
        s.fields.append(FieldDef("cells", "cells", "bytes", end_is_derived=True))
        s.seq += f"  - {{id: cells, size: rows * cols{f' * {cell}' if cell > 1 else ''}}}\n"
    elif family == "sentinel":  # records until one whose first byte is 0
        s.params["lead"] = _lead(rng, s, 1)
        s.fields[-1].end_is_derived = True
        extra = rng.choice([(), ("level",), ("revision",)])
        rest = rng.sample(("reading", "marker", *extra), 2 + len(extra))
        if rest[-1] == "reading":
            rest.reverse()
        _records(rng, s, ("status", *rest), rng.choice([1, 2, 4]))
        s.fields[-1].end_is_derived = True
        s.seq += "  - {id: records, type: record, repeat: until, repeat-until: _.status == 0}\n"
    elif family == "directory":  # a counted table of offsets and sizes that describes the data after it
        s.has_blob = False
        s.params["lead"] = _lead(rng, s, 1)
        s.fields.append(FieldDef("num_entries", "num_entries", "u1", anchored="record_count"))
        names = ["start", "size", *rng.choice([(), ("level",), ("revision",)])]
        rng.shuffle(names)
        s.params["entry"] = names
        s.types = "types:\n  entry:\n    seq:\n"
        for name in names:
            if name in ("start", "size"):
                kind = "u2" if name == "start" else "u1"
                s.fields.append(FieldDef(name, f"entries/{name}", kind, anchored="data_" + name))
                s.types += f"      - {{id: {name}, type: {kind}}}\n"
            else:
                s.types += "      - " + _add(rng, s, name, rng.choice([1, 2]), "entries/")
        s.fields[-1].end_is_derived = True
        s.fields.append(FieldDef("data", "data", "bytes", is_giveaway=True))  # it runs to the end, like a blob
        s.seq += ("  - {id: num_entries, type: u1}\n  - {id: entries, type: entry, repeat: expr, repeat-expr: num_entries}\n"
                  "  - {id: data, size-eos: true}\n")
    _blob(s)
    return s


def _body(rng: Random, s: Structure, size: int) -> list[Piece]:
    p, room, large = s.params, size - 6, size >= 250
    out = [_value(rng, s, n) for n in p.get("lead", [])]
    if s.idiom == "fixed_header":
        widths = {f.id: f.int_width for f in s.fields}
        rest = room - sum(widths[n] for n in p["names"])
        return [(n, s.pack(rest, 2)) if n == "payload_size" else (n, s.pack(_free_int(rng, p["value_width"]), p["value_width"]))
                if n == "value" else _value(rng, s, n) for n in p["names"]]
    if s.idiom == "lp_string":
        between = [_value(rng, s, n) for n in p["between"]]
        longest = room - _size(out + between) - p["len_width"] - 16
        n = rng.randrange(256, longest + 1) if large and p["len_width"] == 2 else rng.randrange(6, min(255, longest) + 1)
        return out + [("name_len", s.pack(n, p["len_width"])), *between, ("name", "".join(rng.choice(TEXT) for _ in range(n)).encode())]
    if s.idiom in ("count_array", "fixed_array"):
        if s.idiom == "fixed_array":
            return out + [x for _ in range(p["count"]) for x in _record(rng, s)]
        fits = (room - _size(out) - 1) // _size(_record(rng, s))
        n = min(255, rng.randrange(2, max(3, fits - 4)) if s.has_blob else fits)
        return out + [("num_records", s.pack(n, 1))] + [x for _ in range(n) for x in _record(rng, s)]
    if s.idiom == "tlv_chunks":
        widths = {f.id: f.int_width for f in s.fields}
        head, room = sum(widths[n] for n in p["chunk"]), room - _size(out)
        while room >= head + 4:
            most = room - head
            n = min(rng.randrange(256, 290) if large and p["len_width"] == 2 and room > 256 + head else rng.randrange(4, 41), most)
            if most - n < head + 4:
                n = most
            if p["len_width"] == 1:
                n = min(n, 255)
            out += [(k, s.pack(n, p["len_width"])) if k == "len" else (k, s.pack(rng.choice(p["tags"]), 1)) if k == "tag"
                    else _value(rng, s, k) for k in p["chunk"]] + [("payload", _random_bytes(rng, n))]
            room -= head + n
        return out
    if s.idiom == "grid":
        between = [_value(rng, s, n) for n in p["between"]]
        most = (room - _size(out + between) - 2 - 16) // p["cell"]
        rows = rng.randrange(2, 12)
        cols = rng.randrange(2, max(3, min(24, most // rows) + 1))
        return out + [("rows", s.pack(rows, 1)), ("cols", s.pack(cols, 1)), *between,
                      ("cells", _random_bytes(rng, rows * cols * p["cell"]))]
    if s.idiom == "sentinel":
        n = rng.randrange(3, max(4, (room - _size(out) - 16) // _size(_record(rng, s))))
        rows = [_record(rng, s) for _ in range(n)]
        return out + [x for r in rows[:-1] for x in r] + [(k, s.pack(0, 1) if k == "status" else d) for k, d in rows[-1]]
    n = rng.randrange(2, 7)  # directory
    table = [_value(rng, s, k) if k not in ("start", "size") else (k, b"") for _ in range(n) for k in p["entry"]]
    widths = {f.id: f.int_width for f in s.fields}
    at = 6 + _size(out) + 1 + n * sum(widths[k] for k in p["entry"])
    cuts = sorted(rng.sample(range(1, size - at), n - 1))
    parts = [b - a for a, b in zip([0, *cuts], [*cuts, size - at])]
    if max(parts) > 255:
        parts = [(size - at) // n + (i < (size - at) % n) for i in range(n)]
    starts = [at + sum(parts[:i]) for i in range(n)]
    filled, seen = [], {"start": 0, "size": 0}
    for k, d in table:
        if k in seen:
            d, seen[k] = s.pack({"start": starts, "size": parts}[k][seen[k]], widths[k]), seen[k] + 1
        filled.append((k, d))
    return out + [("num_entries", s.pack(n, 1)), *filled, ("data", _random_bytes(rng, size - at))]


def fill_wide(rng: Random, s: Structure) -> list[list[Piece]]:
    sizes = [rng.randrange(80, 201) for _ in range(6)] + [rng.randrange(min(390, s.min_large + 20), 401) for _ in range(2)]
    rng.shuffle(sizes)
    samples = []
    for size in sizes:
        body = _body(rng, s, size)
        if s.has_blob:
            body.append(("blob", _random_bytes(rng, size - 6 - _size(body))))
        samples.append([("magic", s.magic), ("file_len", s.pack(6 + _size(body), 2)), *body])
    return samples


def _problem(s: Structure, samples: list, analysis: dict) -> str | None:
    if any(not d for p in samples for _, d in p):
        return "empty_field"
    known = violation(s, samples, analysis, check_sizes=False)
    if known:
        return known
    sizes = [_size(p) for p in samples]
    if min(sizes) < 40 or max(sizes) > 420:
        return "file_size"
    must = {"grid": ("rows", "cols"), "directory": ("num_entries",)}.get(s.idiom, ())
    return "constant_dimension" if any(len({d for p in samples for k, d in p if k == m}) < 2 for m in must) else None


def _ksy(s: Structure) -> str:
    from coldread.idioms import to_ksy

    return to_ksy(s, "x")


def draw_wide(rng: Random, family: str, endian: str, taken: set) -> tuple:
    """One format whose layout, ignoring names, is not in `taken`."""
    while True:
        s = design_wide(rng, family, endian)
        form = normal_form(_ksy(s))
        # Record counts are not a difference in layout worth counting, so they are ignored here.
        key = re.sub(r"'repeat-expr', '\d+'", "'repeat-expr', 'N'", repr(form))
        if key in taken:
            continue
        for _ in range(MAX_ATTEMPTS):
            samples = fill_wide(rng, s)
            analysis = analyse(s.fields, samples, s.endian)
            if _problem(s, samples, analysis) is None:
                taken.add(key)
                return s, samples, analysis


def layout_key(ksy: str) -> str:
    return re.sub(r"'repeat-expr', '\d+'", "'repeat-expr', 'N'", repr(normal_form(ksy)))


def make_factorial(rng: Random, idiom: str, endian: str, order: str, width: int) -> tuple:
    """A training-style array with the given field order and reading width."""
    from coldread.generate import _sample_set

    while True:
        s = design(rng, idiom, endian)
        set_record(s, order, width)
        for _ in range(MAX_ATTEMPTS):
            samples = _sample_set(rng, s)
            analysis = analyse(s.fields, samples, s.endian)
            if violation(s, samples, analysis) is None:
                return s, samples, analysis


def set_record(s: Structure, order: str, width: int) -> None:
    names = ORDERS[order]
    first = next(i for i, f in enumerate(s.fields) if f.path.startswith("records/"))
    s.params.update(record=names, width=width)
    s.fields[first:first + 3] = [FieldDef(n, f"records/{n}", f"u{width}" if n == "reading" else "u1", is_free=n == "reading")
                                 for n in names]
    s.fields[first + 2].end_is_derived = s.idiom == "count_array"
    if s.idiom == "count_array":
        s.fields[first - 1].end_is_derived = True
    s.types = "types:\n  record:\n    seq:\n" + "".join(
        f"      - {{id: {n}, type: {f'u{width}' if n == 'reading' else 'u1'}}}\n" for n in names)


# --- the sets ---------------------------------------------------------------------------------

def training_keys() -> set[str]:
    root = Path(tempfile.mkdtemp())
    generate_all(root, coldread.TRAIN_SEED, coldread.TRAIN_PER_IDIOM, coldread.TRAIN_PREFIX)
    return {layout_key((f / "spec.ksy").read_text()) for f in root.iterdir()}


def structures(name: str) -> dict[str, tuple]:
    out: dict = {}
    if name == "wide":
        taken, number = training_keys(), 0
        for family in (*OLD, *NEW):
            for i in range(WIDE_OLD if family in OLD else WIDE_NEW):
                number += 1
                f = f"wide_{number:04d}"
                out[f] = draw_wide(Random(f"{coldread.WIDE_SEED}:{f}"), family, ("le", "be")[i % 2], taken)
    elif name == "factorial":
        for number, (order, width, i) in enumerate(itertools.product(ORDERS, TEST_WIDTHS, range(PER_CELL)), 1):
            f = f"cell_{order}_{width}_{i + 1}"
            idiom = ("count_array", "fixed_array")[i % 2]
            out[f] = make_factorial(Random(f"{coldread.FACTORIAL_SEED}:{f}"), idiom, ("le", "be")[i // 2 % 2 ^ i % 2], order, width)
    else:
        raise ValueError(name)
    return out


# Byte order. Each layout is written in both orders with identical values and file sizes. In `cue` files the high byte of the
# length is 1 or 2 and the low byte is spread out; in `nocue` files both bytes are always 1 or 2, so only matching the value to
# the file's size can tell. The two size lists have nearly the same mean, unlike the first probe's arms.
NOCUE_SIZES = (257, 258, 258, 258, 513, 513, 513, 514)
ORDER_LAYOUTS = 20


def cue_sizes(rng: Random) -> list[int]:
    return [rng.randrange(259, 275) for _ in range(4)] + [rng.randrange(515, 531) for _ in range(4)]


def order_structures() -> dict[str, tuple]:
    from coldread.recombine import _fill, _probe_design

    out = {}
    for n in range(ORDER_LAYOUTS):
        for arm in ("cue", "nocue"):
            attempt = 0
            while True:
                pair = {}
                for endian in ("le", "be"):
                    rng = Random(f"{coldread.ORDER_SEED}:{n}:{attempt}")
                    s = _probe_design(rng, tuple(IDIOMS)[n % 5], endian, "arm_b")
                    sizes = cue_sizes(rng) if arm == "cue" else list(NOCUE_SIZES)
                    rng.shuffle(sizes)
                    samples = [_fill(rng, s, z) for z in sizes]
                    analysis = analyse(s.fields, samples, endian)
                    if violation(s, samples, analysis, check_sizes=False) is None and [_size(p) for p in samples] == sizes:
                        pair[endian] = (s, samples, analysis)
                if len(pair) == 2:
                    break
                attempt += 1
            for endian, made in pair.items():
                out[f"{arm}_{n + 1:02d}_{endian}"] = made
    return out


def write_set(out: Path, name: str) -> dict[str, tuple]:
    made = order_structures() if name == "order" else structures(name)
    for format_id, parts in made.items():
        write_format(out, format_id, *parts)
    return made


SETS = ("wide", "factorial", "order")


def write_training(out: Path, arm: str, per_idiom: int = coldread.TRAIN_PER_IDIOM) -> None:
    """The original 600 training formats with only the arrays' order and width changed, balanced over the arm's cells.

    `base` is the original set itself, byte for byte. `payload` keeps its files and sizes the last region from the length."""
    if arm in ("base", "payload"):
        generate_all(out, coldread.TRAIN_SEED, per_idiom, coldread.TRAIN_PREFIX)
        for folder in out.iterdir() if arm == "payload" else ():
            path = folder / "spec.ksy"
            text = path.read_text()
            if "{id: payload_size," in text:
                path.write_text(text.replace("{id: blob, size-eos: true}", "{id: blob, size: payload_size}"))
        return
    from coldread.generate import generate_format

    choices, number = cells(arm), 0
    for idiom in IDIOMS:
        for i in range(per_idiom):
            number += 1
            f, endian = f"{coldread.TRAIN_PREFIX}_{number:04d}", ("le", "be")[i % 2]
            rng = Random(f"{coldread.TRAIN_SEED}:{f}")
            if idiom in ("count_array", "fixed_array"):
                parts = make_factorial(rng, idiom, endian, *choices[(i // 2) % len(choices)])
            else:
                parts = generate_format(rng, idiom, endian, {"attempts": 0, "discarded_formats": 0, "violations": {}})
            write_format(out, f, *parts)


if __name__ == "__main__":  # wide <out folder>: writes every set and prints its hash
    root = Path(sys.argv[1])
    for set_name in SETS:
        write_set(root / set_name, set_name)
    print(json.dumps({n: tree_hash(root / n) for n in SETS}, indent=1))
