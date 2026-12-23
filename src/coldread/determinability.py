"""Work out what a specific set of samples determines (brief 4.6 and 4.7).

Checks run per field definition, over every instance of it in every sample.
"""

from coldread.idioms import FieldDef, Piece

SMALL_SET = 4


def _values(samples: list[list[Piece]]) -> dict[str, list[bytes]]:
    values: dict[str, list[bytes]] = {}
    for pieces in samples:
        for field_id, data in pieces:
            values.setdefault(field_id, []).append(data)
    return values


def boundary_reason(left: FieldDef, right: FieldDef, values: dict[str, list[bytes]]) -> str | None:
    """The first condition that makes the boundary between two fields determinable, if any."""
    if left.anchored or right.anchored:
        return "anchored"
    last = {v[-1] for v in values[left.id]}
    first = {v[0] for v in values[right.id]}
    if (len(last) == 1) != (len(first) == 1):
        return "constant_vs_varying"
    n_left, n_right = len(set(values[left.id])), len(set(values[right.id]))
    if min(n_left, n_right) <= SMALL_SET < max(n_left, n_right):
        return "small_set_vs_free"
    if left.end_is_derived:
        return "derived_from_length_or_count"
    return None


def analyse(fields: list[FieldDef], samples: list[list[Piece]], endian: str) -> dict:
    by_id = {f.id: f for f in fields}
    values = _values(samples)
    order = "little" if endian == "le" else "big"

    width_ok, top_byte_seen = {}, {}
    for f in fields:
        if f.int_width is None:
            continue
        largest = max(int.from_bytes(v, order) for v in values[f.id])
        width_ok[f.id] = top_byte_seen[f.id] = largest >= 256 ** (f.int_width - 1)

    pairs = sorted({(a[0], b[0]) for pieces in samples for a, b in zip(pieces, pieces[1:])})
    boundaries = {pair: boundary_reason(by_id[pair[0]], by_id[pair[1]], values) for pair in pairs}

    def ambiguous(members: list[str]) -> bool:
        if len(members) > 1:
            return True
        f = by_id[members[0]]
        return not width_ok.get(f.id, True) or (f.is_free and not f.anchored and f.int_width > 1)

    canonical = []
    for pieces in samples:
        spans: list[dict] = []
        offset, previous = 0, None
        for field_id, data in pieces:
            if previous is not None and boundaries[previous, field_id] is None:
                spans[-1]["length"] += len(data)
                spans[-1]["fields"].append(field_id)
            else:
                spans.append({"offset": offset, "length": len(data), "fields": [field_id]})
            offset += len(data)
            previous = field_id
        for span in spans:
            span["is_giveaway"] = all(by_id[m].is_giveaway for m in span["fields"])
            span["internally_ambiguous"] = ambiguous(span["fields"])
        canonical.append(spans)

    return {"boundaries": boundaries, "width_ok": width_ok, "top_byte_seen": top_byte_seen,
            "canonical": canonical}
