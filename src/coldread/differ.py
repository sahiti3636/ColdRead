"""A structural guesser with no machine learning: it diffs the sample files and writes a grammar.

It is given the raw bytes of the samples and nothing else. The heuristics are listed in results/differ_rules.md.
"""

from dataclasses import dataclass, field

SMALL = 4  # at most this many distinct values: an enum or flags byte
MAX_STRIDE = 32
MAX_GAP = 4  # bytes allowed between a count or length and the thing it measures
HEAD = 64  # how far into a file a header field may sit
ORDERS = {1: ("little",), 2: ("little", "big"), 4: ("little", "big")}
ENDIAN = {"little": "le", "big": "be"}


@dataclass
class Tail:
    """The one variable or repeating region: where it starts, the header bytes that measure it, what comes after."""
    start: int
    measure: tuple[int, int, str] | None  # offset, width, byte order of its count or length field
    lines: list[str]  # Kaitai lines for the region, with {m} standing for the measuring field's id
    types: list[str] = field(default_factory=list)
    ends: list[int] | None = None  # where it stops in each sample


def number(data: bytes, offset: int, width: int, order: str) -> int:
    return int.from_bytes(data[offset:offset + width], order)


def kind(values: list[int]) -> str:
    """One byte position over many instances: constant, small (a few values) or free."""
    distinct = len(set(values))
    if distinct == 1:
        return "constant"
    return "small" if distinct <= SMALL or (distinct <= 16 and distinct * 8 <= len(values)) else "free"


def segment(rows: list[bytes]) -> list[int]:
    """Cut equally long rows into field widths. Boundaries fall where the kind of byte changes."""
    if not rows or not rows[0]:
        return []
    columns = list(zip(*rows))
    kinds, widths, i = [kind(list(c)) for c in columns], [], 0
    while i < len(columns):
        j = i + 1
        if kinds[i] == "small":
            # Two neighbouring few-valued bytes are one field if either decides the other, else two.
            if j < len(columns) and kinds[j] == "small" and (
                    len(set(zip(columns[i], columns[j]))) == max(len(set(columns[i])), len(set(columns[j])))):
                j += 1
        else:
            while j < len(columns) and kinds[j] == kinds[i]:
                j += 1
        widths.append(j - i)
        i = j
    return widths


def scalar(name: str, width: int) -> str:
    return f"{{id: {name}, type: u{width}}}" if width in (1, 2, 4) else f"{{id: {name}, size: {width}}}"


def record_type(name: str, widths: list[int]) -> list[str]:
    return [f"  {name}:", "    seq:"] + [f"      - {scalar(f'{name}_{i}', w)}" for i, w in enumerate(widths)]


def size_fields(files: list[bytes], head: int) -> list[tuple[int, int, str, int]]:
    """Fields equal to the file size less a fixed constant, as (offset, width, order, constant)."""
    if len({len(f) for f in files}) < 2:
        return []
    found, offset = [], 0
    while offset < head:
        for width, order in [(w, o) for w in (1, 2, 4) for o in ORDERS[w]]:
            if offset + width <= head:
                left = {len(f) - number(f, offset, width, order) for f in files}
                if len(left) == 1 and 0 <= min(left) <= head:
                    found.append((offset, width, order, left.pop()))
                    offset += width - 1
                    break
        offset += 1
    return found


def measures(files: list[bytes], head: int, taken: set[int]):
    """Header integers that change between files, so could be a count or a length. Narrowest first."""
    for width in (1, 2, 4):
        for offset in range(1, head - width + 1):
            if taken & set(range(offset, offset + width)):
                continue
            for order in ORDERS[width]:
                values = [number(f, offset, width, order) for f in files]
                if len(set(values)) >= 2 and max(values) <= max(map(len, files)):
                    yield offset, width, order, values


def find_chunks(files: list[bytes], head: int) -> Tail | None:
    """Tag-length-value chunks: following the lengths lands exactly on the end of every file."""
    def walk(data: bytes, start: int, at: int, width: int, order: str, extra: int) -> list[tuple[int, int]] | None:
        chunks, position = [], start
        while position < len(data):
            if position + at + width > len(data):
                return None
            step = number(data, position + at, width, order) + extra
            if step < at + width:
                return None
            chunks.append((position, step))
            position += step
        return chunks if position == len(data) else None

    for width in (1, 2, 4):
        for order in ORDERS[width]:
            for start in range(1, head):
                for at in range(0, 5):
                    for extra in range(0, at + width + 5):
                        walks = []
                        for data in files:
                            chunks = walk(data, start, at, width, order, extra)
                            if chunks is None:
                                break
                            walks.append(chunks)
                        if len(walks) < len(files) or sum(map(len, walks)) < 2 * len(files):
                            continue
                        found = [(data, p, step) for data, chunks in zip(files, walks) for p, step in chunks]
                        before = [data[p:p + at] for data, p, _ in found]
                        # Fixed bytes beyond tag and length: few-valued ones at the front are header, others trail.
                        spare, lead, base = max(0, extra - at - width), 0, at + width
                        while lead < spare and kind([data[p + base + lead] for data, p, _ in found]) != "free":
                            lead += 1
                        lengths = ["{id: chunk_len, type: u%d%s}" % (width, ENDIAN[order] if width > 1 else "")]
                        seq = [scalar(f"chunk_tag{i}", w) for i, w in enumerate(segment(before))] + lengths
                        seq += [scalar(f"chunk_extra{i}", w) for i, w in
                                enumerate(segment([data[p + base:p + base + lead] for data, p, _ in found]))]
                        left = extra - base - (spare)  # below 0 when the length counts its own header
                        seq.append("{id: chunk_data, size: chunk_len%s}" % (f" - {-left}" if left < 0 else ""))
                        if spare > lead:
                            seq.append(scalar("chunk_end", spare - lead))
                        return Tail(start, None, ["{id: chunks, type: chunk, repeat: eos}"],
                                    ["  chunk:", "    seq:"] + [f"      - {s}" for s in seq], [len(f) for f in files])
    return None


def find_counted(files: list[bytes], head: int, taken: set[int], pattern: tuple[int, int, int] | None) -> Tail | None:
    """A count followed by that many equal records.

    Evidence is either that count * stride + constant is the file size everywhere, or that some byte of the record
    never changes for exactly as many records as the count says. A byte in the middle of an already running pattern is
    part of a record, not a count.
    """
    best, best_score = None, None
    for offset, width, order, counts in measures(files, head, taken):
        if sum(counts) < 8 or (pattern and pattern[0] < offset < pattern[0] + pattern[1] * pattern[2]):
            continue
        for stride in range(2, MAX_STRIDE + 1):
            left = {len(f) - stride * n for f, n in zip(files, counts)}
            exact = len(left) == 1 and min(left) >= offset + width
            for gap in range(MAX_GAP + 1):
                start = offset + width + gap
                ends = [start + stride * n for n in counts]
                if any(e > len(f) for e, f in zip(ends, files)):
                    continue
                rows = [f[p:p + stride] for f, n, in zip(files, counts) for p in range(start, start + stride * n, stride)]
                kinds = [kind(list(c)) for c in zip(*rows)]
                fixed = [i for i, k in enumerate(kinds) if k == "constant"]
                if len(fixed) == stride and not exact:
                    continue  # padding, not records
                stops = sum(not fixed or any(e + i >= len(f) or f[e + i] != rows[0][i] for i in fixed)
                            for e, f in zip(ends, files))
                if not exact and (not fixed or stops * 2 < len(files)):
                    continue
                score = (exact, stops, len(fixed), kinds.count("small"), -gap, -stride)
                if best is None or score > best_score:
                    best_score = score
                    best = Tail(start, (offset, width, order), ["{id: records, type: record, repeat: expr, repeat-expr: {m}}"],
                                record_type("record", segment(rows)), ends)
    return best


def find_string(files: list[bytes], head: int, taken: set[int]) -> Tail | None:
    """A length followed by that many printable characters, where the printable run really stops there."""
    best, best_score = None, None
    for offset, width, order, lengths in measures(files, head, taken):
        if min(lengths) < 1 or sum(lengths) < 16:
            continue
        for gap in range(MAX_GAP + 1):
            start = offset + width + gap
            if any(start + n > len(f) or not all(32 <= b < 127 for b in f[start:start + n])
                   for f, n in zip(files, lengths)):
                continue
            stops = sum(start + n == len(f) or not 32 <= f[start + n] < 127 for f, n in zip(files, lengths))
            if stops * 3 < len(files):
                continue
            score = (stops, -gap)
            if best is None or score > best_score:
                best_score = score
                best = Tail(start, (offset, width, order), ["{id: text, size: {m}}"], [],
                            [start + n for n in lengths])
    return best


def recurring(files: list[bytes], head: int, cursor: int) -> tuple[int, int, int] | None:
    """A constant byte that recurs at a constant distance, as (first position, distance, times)."""
    shortest = min(map(len, files))
    same = [files[0][i] if len({f[i] for f in files}) == 1 else None for i in range(shortest)]
    best, best_score = None, None
    for mark in range(cursor, min(head, shortest)):
        if same[mark] is None:
            continue
        for stride in range(2, MAX_STRIDE + 1):
            count = 1
            while mark + stride * count < shortest and same[mark + stride * count] == same[mark]:
                count += 1
            if count < 3 or all(s is not None for s in same[mark:mark + stride]):
                continue
            score = (stride * (count - 1), -stride, -mark)  # reach from the first to the last
            if best is None or score > best_score:
                best_score, best = score, (mark, stride, count)
    return best


def find_repeats(files: list[bytes], cursor: int, pattern: tuple[int, int, int] | None) -> Tail | None:
    """A fixed number of equal records, built around a recurring byte."""
    if pattern is None:
        return None
    (mark, stride, count), shortest = pattern, min(map(len, files))

    def misfit(before: int) -> int:
        """How badly the records hang together if `before` of their bytes precede the recurring one."""
        start, bad = mark - before, 0
        if start < cursor or start + stride * count > shortest:
            return stride + 1
        for i in range(stride):
            inner = {f[start + i + stride * r] for f in files for r in range(1, count - 1)}
            outer = {f[start + i + stride * r] for f in files for r in (0, count - 1)}
            if len(inner) <= SMALL and not outer <= inner:
                bad += 1
        return bad

    shifts = [(misfit(b), mark - b != cursor, b) for b in range(stride)]
    bad, _, before = min(shifts)
    start = mark - before
    if bad > stride:  # even the last record does not fit: give up its tail
        start, count = mark, count - 1
    rows = [f[start + stride * r:start + stride * (r + 1)] for f in files for r in range(count)]
    return Tail(start, None, [f"{{id: records, type: record, repeat: expr, repeat-expr: {count}}}"],
                record_type("record", segment(rows)), [start + stride * count] * len(files))


def fixed_part(rows: list[bytes]) -> int:
    """How many leading bytes hold structure: up to the last position that is not free."""
    if not rows:
        return 0
    kinds = [kind(list(c)) for c in zip(*rows)][:HEAD]
    return max((i + 1 for i, k in enumerate(kinds) if k != "free"), default=0)


def header(files: list[bytes], end: int, known: dict[int, tuple[int, str, str]]) -> list[str]:
    """Fields for the first `end` bytes. `known` maps an offset to a (width, order, id) already identified."""
    lines, position = [], 0
    while position < end:
        if position in known:
            width, order, name = known[position]
            lines.append(f"{{id: {name}, type: u{width}{ENDIAN[order] if width > 1 else ''}}}")
            position += width
            continue
        stop = min([k for k in known if k > position] + [end])
        widths = segment([f[position:stop] for f in files])
        if position == 0:
            # A signature: the printable part of the leading constant bytes stands alone.
            text = 0
            while text < widths[0] and 32 <= files[0][text] < 127:
                text += 1
            if len({f[0] for f in files}) == 1 and 2 <= text < widths[0]:
                widths = [text, widths[0] - text] + widths[1:]
        for width in widths:
            lines.append(scalar(f"f{position}", width))
            position += width
    return lines


def infer(files: list[bytes]) -> str:
    """Eight files in, one Kaitai grammar out."""
    shortest = min(map(len, files))
    head = min(HEAD, shortest)
    sizes = size_fields(files, head)
    known = {offset: (width, order, f"size{offset}") for offset, width, order, _ in sizes}
    taken = {b for offset, width, _, _ in sizes for b in range(offset, offset + width)}
    totals = [offset + width for offset, width, _, left in sizes if left <= offset + width and offset < 16]
    leading = 0
    while leading < head and len({f[leading] for f in files}) == 1:
        leading += 1
    cursor = max(totals, default=leading)
    orders = [order for _, width, order, _ in sizes if width > 1]

    pattern = recurring(files, head, cursor)
    tail = (find_chunks(files, head) or find_counted(files, head, taken, pattern) or find_string(files, head, taken)
            or find_repeats(files, cursor, pattern))
    if tail:
        end, ends = tail.start, tail.ends
        known = {o: v for o, v in known.items() if o + v[0] <= end}
        if tail.measure:
            known[tail.measure[0]] = (tail.measure[1], tail.measure[2], "measure")
        body = [line.replace("{m}", "measure") for line in tail.lines]
    else:
        # A size field that stops short of the end says where the measured data begins.
        starts = [left for offset, width, _, left in sizes if left >= offset + width]
        end = min(starts) if starts else max(fixed_part([f[:shortest] for f in files]), max(taken, default=-1) + 1)
        ends, body = [end] * len(files), []
    lines = header(files, end, known) + body
    rests = [f[e:] for f, e in zip(files, ends)]
    more = fixed_part([r[:min(map(len, rests))] for r in rests])
    lines += [scalar(f"after{i}", w) for i, w in enumerate(segment([r[:more] for r in rests]))]
    if any(len(r) > more for r in rests):
        lines.append("{id: rest, size-eos: true}")
    text = ["meta:", "  id: differ", f"  endian: {ENDIAN[orders[0] if orders else 'little']}", "seq:"]
    text += [f"  - {line}" for line in lines]
    if tail and tail.types:
        text += ["types:"] + tail.types
    return "\n".join(text) + "\n"
