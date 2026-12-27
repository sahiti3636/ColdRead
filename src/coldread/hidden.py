"""Fresh files for a format that was already scored, and the corrected answer key. No frozen file is changed.

A grammar is written from eight files. Its hidden score is measured on eight others drawn from the same structure, judged
with the determinability verdicts of the eight that were shown.
"""

import copy
from random import Random

import coldread
from coldread.determinability import analyse
from coldread.generate import MAX_ATTEMPTS, _sample_set, generate_format, violation
from coldread.idioms import IDIOMS, Piece, Structure

N_HIDDEN = 8


def originals(name: str) -> dict[str, tuple[Structure, list[list[Piece]], dict]]:
    """Every format of a scored set, redrawn from its seed: structure, shown samples, analysis."""
    if name in ("frozen", "varied"):
        seed, prefix = ((coldread.SEED, "fmt") if name == "frozen" else (coldread.VARIED_SEED, coldread.VARIED_PREFIX))
        out, number = {}, 0
        for idiom in IDIOMS:
            for i in range(4):
                number += 1
                format_id = f"{prefix}_{number:04d}"
                log = {"attempts": 0, "discarded_formats": 0, "violations": {}}
                out[format_id] = generate_format(Random(f"{seed}:{format_id}"), idiom, ("le", "be")[i % 2], log, name == "varied")
        return out
    from coldread.recombine import make, plan

    return {f: make(coldread.RECOMBINATION_SEEDS[name], f, kind, idiom, endian, coldread.RECOMBINATION_DRAWS.get(f, 0))
            for f, kind, idiom, endian in plan(name)}


def fresh_samples(s: Structure, shown: list[list[Piece]], seed: str, fill=None) -> list[list[Piece]]:
    """Eight new files that meet the same invariants and repeat none of the shown ones."""
    from coldread.recombine import _fill

    fill, rng = fill or _fill, Random(seed)
    old = {b"".join(d for _, d in p) for p in shown}
    for _ in range(MAX_ATTEMPTS * 20):
        front = len(s.params.get("front", []))
        sizes = [sum(len(d) for _, d in p) + front for p in _sample_set(rng, s)] if fill is _fill else None
        samples = [_fill(rng, s, z) for z in sizes] if sizes else fill(rng, s)
        if (violation(s, samples, analyse(s.fields, samples, s.endian)) is None
                and not old & {b"".join(d for _, d in p) for p in samples}):
            return samples
    raise RuntimeError(f"no fresh samples for {seed}")


def canonical(s: Structure, samples: list[list[Piece]], shown: dict) -> list[list[dict]]:
    """The true spans of new files under the verdicts reached from the shown files."""
    by_id, out = {f.id: f for f in s.fields}, []
    for pieces in samples:
        spans, offset, previous = [], 0, None
        for field_id, data in pieces:
            if previous is not None and shown["boundaries"].get((previous, field_id), "unseen") is None:
                spans[-1]["length"] += len(data)
                spans[-1]["fields"].append(field_id)
            else:
                spans.append({"offset": offset, "length": len(data), "fields": [field_id]})
            offset, previous = offset + len(data), field_id
        for x in spans:
            f = by_id[x["fields"][0]]
            x["is_giveaway"] = all(by_id[m].is_giveaway for m in x["fields"])
            x["internally_ambiguous"] = (len(x["fields"]) > 1 or not shown["width_ok"].get(f.id, True)
                                         or bool(f.is_free and not f.anchored and f.int_width > 1))
        out.append(spans)
    return out


def correct_key(manifest: dict) -> tuple[dict, list[list[str]]]:
    """The manifest with one known error fixed, and the boundaries that changed.

    The error: the start of a repeating unit was called undeterminable from its neighbour's values alone, although the later
    repeats settle where the first one begins (results/determinability_check.md)."""
    unit = [f["id"] for f in manifest["fields"] if "/" in f["path"]]
    wrong = [(b["left"], b["right"]) for b in manifest["boundaries"]
             if b["determined_by"] is None and unit and b["right"] == unit[0] and b["left"] not in unit]
    fixed = copy.deepcopy(manifest)
    if not wrong:
        return fixed, []
    info = {f["id"]: f for f in manifest["fields"]}
    for b in fixed["boundaries"]:
        if (b["left"], b["right"]) in wrong:
            b["determined_by"] = "later_repeats"
    for sample, spans in fixed["canonical_spans"].items():
        out = []
        for x in spans:
            groups, offset = [[x["fields"][0]]], x["offset"]
            for left, right in zip(x["fields"], x["fields"][1:]):
                groups.append([right]) if (left, right) in wrong else groups[-1].append(right)
            for group in groups if len(groups) > 1 else []:
                start = offset
                for f in group:
                    offset += next(n for at, n in info[f]["spans"][sample] if at == offset)
                first = info[group[0]]
                out.append({"offset": start, "length": offset - start, "fields": group,
                            "is_giveaway": all(info[f]["is_giveaway"] for f in group),
                            "internally_ambiguous": len(group) > 1 or (first["is_free_integer"] and offset - start > 1)})
            if len(groups) == 1:
                out.append(x)
        fixed["canonical_spans"][sample] = out
    return fixed, [list(w) for w in wrong]
