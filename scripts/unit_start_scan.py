"""List every place where a repeating unit begins, and how the manifest rates the boundary in front of it.

Works from each format's true structure and sample bytes. It never reads the differ's output, so it can find cases that
the differ missed as well. Usage: unit_start_scan.py <out.json>  (Linux only)
"""

import json
import sys
import tempfile
from collections import Counter
from pathlib import Path

import coldread
from coldread.generate import generate_all, tree_hash
from coldread.recombine import generate_set


def scan(folder: Path) -> dict:
    manifest = json.loads((folder / "manifest.json").read_text())
    data = {p.stem: p.read_bytes() for p in (folder / "samples").iterdir()}
    reasons = {(b["left"], b["right"]): b["determined_by"] for b in manifest["boundaries"]}
    leaves = {name: sorted((tuple(s), f["id"]) for f in manifest["fields"] for s in f["spans"][name]) for name in data}
    unit = [f["id"] for f in manifest["fields"] if "/" in f["path"]]  # records/... or chunks/...
    row = {"format": folder.name, "idiom": manifest["idiom"], "unit": unit, "unit_start": None,
           "other_undeterminable": [list(p) for p, r in reasons.items() if r is None]}
    if not unit:
        return row
    before, repeats, evidence = set(), [], True
    for name, spans in leaves.items():
        ids = [i for _, i in spans]
        first = next(k for k, i in enumerate(ids) if i in unit)
        before.add((ids[first - 1], ids[first]))
        starts = [s for s, i in spans if i == ids[first]]
        repeats.append(len(starts))
        # The unit has the same shape every time, so later units settle where the first one begins.
        shape = [ids[first + k * len(unit):first + (k + 1) * len(unit)] == unit for k in range(len(starts))]
        evidence &= len(starts) >= 2 and all(shape)
    pair, = before
    row["unit_start"] = {"left": pair[0], "right": pair[1], "manifest": reasons[pair], "fewest_repeats": min(repeats),
                         "settled_by_later_units": evidence}
    if reasons[pair] is None:
        row["other_undeterminable"].remove(list(pair))
    return row


def main() -> None:
    root, sets = Path(tempfile.mkdtemp()), {}
    generate_all(root / "frozen")
    generate_all(root / "varied", coldread.VARIED_SEED, 4, coldread.VARIED_PREFIX, True)
    for name, seed in coldread.RECOMBINATION_SEEDS.items():
        generate_set(root / name, name, seed, coldread.RECOMBINATION_DRAWS)
    generate_all(root / "train", coldread.TRAIN_SEED, coldread.TRAIN_PER_IDIOM, coldread.TRAIN_PREFIX)
    assert {n: tree_hash(root / n) for n in ("frozen", "varied", "part1", "arm_a", "arm_b", "train")} == {
        "frozen": coldread.FORMATS_SHA256, "varied": coldread.VARIED_FORMATS_SHA256, **coldread.RECOMBINATION_SHA256,
        "train": coldread.TRAIN_FORMATS_SHA256}
    for folder in sorted(root.iterdir()):
        sets[folder.name] = [scan(p) for p in sorted(folder.iterdir())]
    Path(sys.argv[1]).write_text(json.dumps(sets, indent=1) + "\n")
    for name, rows in sets.items():
        units = [r for r in rows if r["unit_start"]]
        print(name, "formats", len(rows), "with units", len(units), "settled by later units",
              sum(r["unit_start"]["settled_by_later_units"] for r in units))
        print("   manifest:", Counter((r["unit_start"]["left"], r["unit_start"]["right"], r["unit_start"]["manifest"]) for r in units))
        print("   called undeterminable:", [r["format"] for r in units if r["unit_start"]["manifest"] is None][:20])
        print("   other undeterminable:", Counter(tuple(p) for r in rows for p in r["other_undeterminable"]))


main()
