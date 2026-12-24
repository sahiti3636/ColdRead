"""Formats for the recombination test and the byte-order probe (results/recombination_rules.md).

Part 1: `rep_*` repeats the kinds of layout in the first varied set; `new_*` puts two known fields in front of a
training body. Arms A and B: training-style layouts whose file sizes disable shortcuts for reading byte order.
"""

import json
import re
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from random import Random

import coldread
from coldread.determinability import analyse
from coldread.generate import MAX_ATTEMPTS, _sample_set, generate_all, tree_hash, violation, write_format
from coldread.idioms import IDIOMS, FieldDef, Piece, Structure, design, fill
from coldread.score import score_spans
from coldread.train_data import _fingerprint, folders, layout, sample_bytes

PART1_IDIOMS = ("lp_string", "count_array", "tlv_chunks", "fixed_array")
PER_IDIOM = 8  # in each half of Part 1
MAX_CEILING = 0.90
CONFLICT_SIZES = [256] * 5 + [257, 512, 513]  # the low byte is 0 or 1, the high byte 1 or 2
SETS = ("part1", "arm_a", "arm_b")


def _with_front(rng: Random, idiom: str, endian: str) -> Structure:
    s = design(rng, idiom, endian)
    if idiom == "fixed_array":  # with narrower readings a training layout nearly fits, which leaves no room to exceed
        s.params["width"] = 4
        next(f for f in s.fields if f.id == "reading").type = "u4"
        s.types = re.sub(r"reading, type: u\d", "reading, type: u4", s.types)
    front = rng.choice([("version", "kind"), ("kind", "version")])
    values = {"version": [rng.randrange(1, 10)], "kind": rng.sample(range(1, 9), rng.randrange(2, 5))}
    s.params["front"] = [(name, values[name]) for name in front]
    s.fields[2:2] = [FieldDef(name, name, "u1") for name in front]
    s.seq = "".join(f"  - {{id: {name}, type: u1}}\n" for name in front) + s.seq
    return s


def _fill(rng: Random, s: Structure, size: int) -> list[Piece]:
    front = s.params.get("front", [])
    pieces = fill(rng, s, size - len(front))
    pieces[2:2] = [(name, s.pack(rng.choice(values), 1)) for name, values in front]
    pieces[1] = ("file_len", s.pack(sum(len(d) for _, d in pieces), 2))
    return pieces


def _probe_design(rng: Random, idiom: str, endian: str, arm: str) -> Structure:
    while True:
        s = design(rng, idiom, endian)
        # Arm B needs exact file sizes, and no second length field that would still carry the old cue.
        exact = s.has_blob or idiom == "tlv_chunks"
        if arm == "arm_a" or (exact and "payload_size" not in s.params.get("order", [])):
            return s


def draw(rng: Random, kind: str, idiom: str, endian: str) -> tuple[Structure, list[list[Piece]], dict]:
    """One format of the given kind (`rep`, `new`, `arm_a` or `arm_b`) that meets every generator invariant."""
    while True:
        s = (design(rng, idiom, endian, True) if kind == "rep" else _with_front(rng, idiom, endian) if kind == "new"
             else _probe_design(rng, idiom, endian, kind))
        for _ in range(MAX_ATTEMPTS):
            if kind == "new":
                sizes = [sum(len(d) for _, d in p) + 2 for p in _sample_set(rng, s)]
            elif kind == "rep":
                sizes = None
            else:
                sizes = (CONFLICT_SIZES[:] if kind == "arm_b"
                         else [rng.randrange(68, 201) for _ in range(7)] + [rng.randrange(520, 601)])
                rng.shuffle(sizes)
            samples = _sample_set(rng, s) if sizes is None else [_fill(rng, s, z) for z in sizes]
            analysis = analyse(s.fields, samples, s.endian)
            if violation(s, samples, analysis, check_sizes=kind in ("rep", "new")) is None:
                return s, samples, analysis


def plan(name: str) -> list[tuple[str, str, str, str]]:
    """(format id, kind, idiom, byte order) for every format of one set, balanced by byte order."""
    if name == "part1":
        return [(f"{kind}_{8 * i + n + 1:04d}", kind, idiom, ("le", "be")[n % 2])
                for kind in ("rep", "new") for i, idiom in enumerate(PART1_IDIOMS) for n in range(PER_IDIOM)]
    return [(f"{name[-1]}_{4 * i + n + 1:04d}", name, idiom, ("le", "be")[n % 2])
            for i, idiom in enumerate(IDIOMS) for n in range(4)]


def make(seed: int, format_id: str, kind: str, idiom: str, endian: str, number: int = 0):
    return draw(Random(f"{seed}:{format_id}:{number}"), kind, idiom, endian)


def generate_set(out: Path, name: str, seed: int, draws: dict[str, int]) -> None:
    """`draws` says which redraw of each Part 1 format had a low enough ceiling."""
    for format_id, kind, idiom, endian in plan(name):
        write_format(out, format_id, *make(seed, format_id, kind, idiom, endian, draws.get(format_id, 0)))


# --- the ceiling, computed quickly ------------------------------------------------------------

def training_layouts(training: Path) -> list[str]:
    """Every distinct training grammar without its id, byte order and magic."""
    return sorted({layout(f) for f in folders(training)})


def _fields(text: str) -> list[dict]:
    return [dict(re.findall(r"([\w-]+): ([\w-]+)", line)) for line in re.findall(r"- \{(.*?)\}", text)]


def layout_spans(text: str, data: bytes, endian: str) -> list[tuple[int, int]] | None:
    """The leaf spans a training layout gives, or None if it cannot parse the file. Only handles the
    generator's own grammars; scripts/recombination_build.py checks it against the real scorer."""
    top, _, inner = text.partition("types:")
    order, spans, position = {"le": "little", "be": "big"}[endian], [(0, 4)], 4

    def read(fields: list[dict]) -> None:
        nonlocal position
        for f in fields:
            if "repeat" in f:
                times = f.get("repeat-expr", "")
                left = int(times) if times.isdigit() else values.get(times)
                while (position < len(data)) if f["repeat"] == "eos" else left > 0:
                    read(_fields(inner))
                    left = left and left - 1
                continue
            size = (len(data) - position if "size-eos" in f else values[f["size"]] if "size" in f
                    else {"u1": 1, "u2": 2, "u4": 4}[f["type"]])
            chunk = data[position:position + size]
            if len(chunk) < size or (f.get("type") == "str" and not chunk.isascii()):
                raise EOFError
            values[f["id"]] = int.from_bytes(chunk, order)
            if size:
                spans.append((position, size))
            position += size

    values: dict[str, int] = {}
    try:
        read(_fields(top)[1:])  # the magic is already in `spans`
    except EOFError:
        return None
    return spans


def layout_f1(text: str, samples: list[bytes], endian: str, canonical: list[list[dict]]) -> float:
    total = 0.0
    for data, truth in zip(samples, canonical):
        spans = layout_spans(text, data, endian)
        if spans is None:
            return 0.0
        total += score_spans(truth, spans)["earned"]["f1"]
    return total / len(samples)


# --- checks, here and on Kaggle ---------------------------------------------------------------

def shortcuts(samples: list[bytes]) -> dict[str, str | None]:
    """What each simple rule says the byte order is, from bytes 4 and 5 alone. None: the rule cannot say."""
    first, second = [d[4] for d in samples], [d[5] for d in samples]

    def pick(big: bool, little: bool) -> str | None:
        return None if big == little else "be" if big else "le"

    zeros = first.count(0) - second.count(0)
    return {"only 0 or 1": pick(max(first) <= 1, max(second) <= 1), "more often 0": pick(zeros > 0, zeros < 0),
            "smaller on average": pick(sum(first) < sum(second), sum(first) > sum(second))}


def run() -> dict:
    """Rebuild all three sets, self-check every format, and prove nothing is shared with any other set."""
    from coldread.verify import check_format

    root = Path(tempfile.gettempdir()) / "recombination"
    for name in SETS:
        generate_set(root / name, name, coldread.RECOMBINATION_SEEDS[name], coldread.RECOMBINATION_DRAWS)
    old = Path(tempfile.mkdtemp())
    generate_all(old / "frozen")
    generate_all(old / "dev", coldread.DEV_SEED, 4, "dev")
    generate_all(old / "train", coldread.TRAIN_SEED, coldread.TRAIN_PER_IDIOM, coldread.TRAIN_PREFIX)
    generate_all(old / "varied", coldread.VARIED_SEED, 4, coldread.VARIED_PREFIX, True)
    prints = {p.name: _fingerprint(p) for p in [*(root / n for n in SETS), *sorted(old.iterdir())]}
    shared = {f"{a} and {b}": {k: len(prints[a][k] & prints[b][k]) for k in prints[a]}
              for i, a in enumerate(SETS) for b in list(prints)[i + 1:]}
    everything = [f for n in SETS for f in folders(root / n)]
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(check_format, everything))
    known = set(training_layouts(old / "train"))
    hashes = {n: tree_hash(root / n) for n in SETS}
    cues = {n: {rule: {"right": 0, "wrong": 0, "silent": 0} for rule in ("only 0 or 1", "more often 0", "smaller on average")}
            for n in ("arm_a", "arm_b")}
    for n in cues:
        for f in folders(root / n):
            endian = json.loads((f / "idioms.json").read_text())["endian"]
            for rule, says in shortcuts(sample_bytes(f)).items():
                cues[n][rule]["silent" if says is None else "right" if says == endian else "wrong"] += 1
    report = {
        "python": sys.version, "seeds": coldread.RECOMBINATION_SEEDS, "sha256": hashes,
        "hashes_match": hashes == coldread.RECOMBINATION_SHA256,
        "passed_formats": sum(not r["problems"] for r in results), "total_formats": len(results),
        "part1_layouts_seen_in_training": sum(layout(f) in known for f in folders(root / "part1")),
        "training_layouts": len(known), "shared": shared, "shortcuts": cues, "formats": results}
    report["passed"] = (report["hashes_match"] and report["passed_formats"] == len(results) == 104
                        and not report["part1_layouts_seen_in_training"]
                        and not any(v for s in shared.values() for v in s.values())
                        and all(c["right"] == c["silent"] == 0 for c in cues["arm_b"].values()))
    return report


if __name__ == "__main__":  # recombine <report.json>
    outcome = run()
    Path(sys.argv[1]).write_text(json.dumps(outcome, indent=1) + "\n")
    print(json.dumps({k: v for k, v in outcome.items() if k != "formats"}, indent=1))
    print([r for r in outcome["formats"] if r["problems"]])
    sys.exit(0 if outcome["passed"] else 1)
