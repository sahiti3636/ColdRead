"""What one memorised generator grammar earns when given as the answer to every scored format.

Only the magic is read from the samples. Usage: fixed_answer_floor.py <report.json> [varied]   (Linux only)
"""

import json
import re
import sys
import tempfile
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from coldread import (FORMATS_SHA256, SEED, TRAIN_PER_IDIOM, TRAIN_PREFIX, TRAIN_SEED, VARIED_FORMATS_SHA256,
                      VARIED_PREFIX, VARIED_SEED)
from coldread.generate import generate_all, tree_hash
from coldread.score import score_grammar

HEADERS = 6  # fixed_header has many layouts; the most common few are enough for a floor


def main() -> None:
    root = Path(tempfile.mkdtemp())
    varied = "varied" in sys.argv[2:]
    expected = VARIED_FORMATS_SHA256 if varied else FORMATS_SHA256
    generate_all(root / "scored", *((VARIED_SEED, 4, VARIED_PREFIX, True) if varied else (SEED,)))
    assert tree_hash(root / "scored") == expected
    generate_all(root / "train", TRAIN_SEED, TRAIN_PER_IDIOM, TRAIN_PREFIX)
    layouts = defaultdict(Counter)
    for folder in sorted((root / "train").iterdir()):
        ksy = re.sub(r"id: train_\d+", "id: answer", (folder / "spec.ksy").read_text())
        ksy = re.sub(r"contents: \[.*?\]", "contents: MAGIC", ksy).replace("endian: be", "endian: le")
        layouts[json.loads((folder / "idioms.json").read_text())["idioms"][0]][ksy] += 1
    chosen = [(idiom, ksy, n) for idiom, c in layouts.items()
              for ksy, n in c.most_common(HEADERS if idiom == "fixed_header" else None)]

    formats = []
    for folder in sorted((root / "scored").iterdir()):
        manifest = json.loads((folder / "manifest.json").read_text())
        formats.append((manifest, {p.stem: p for p in sorted((folder / "samples").iterdir())}))

    def score(job):
        (_, ksy, _), (manifest, paths) = job
        magic = ", ".join(f"0x{b:02x}" for b in paths["sample_00"].read_bytes()[:4])
        return score_grammar(ksy.replace("MAGIC", f"[{magic}]"), manifest, paths)["scores"]["earned"]["f1"]

    with ThreadPoolExecutor(max_workers=6) as pool:
        flat = list(pool.map(score, [(c, f) for c in chosen for f in formats]))
    rows = []
    for i, (idiom, ksy, n) in enumerate(chosen):
        f1 = flat[i * len(formats):(i + 1) * len(formats)]
        by = defaultdict(list)
        for (manifest, _), x in zip(formats, f1):
            by[manifest["idiom"]].append(x)
        rows.append({"layout_from": idiom, "seen_in_training": n, "earned_f1": sum(f1) / len(f1),
                     "by_idiom": {k: sum(v) / len(v) for k, v in by.items()}, "ksy": ksy})
    rows.sort(key=lambda r: -r["earned_f1"])
    Path(sys.argv[1]).write_text(json.dumps({"python": sys.version, "formats_sha256": expected,
                                             "distinct_layouts": {k: len(v) for k, v in layouts.items()},
                                             "answers": rows}, indent=1) + "\n")
    for r in rows:
        print(f"{r['earned_f1']:.3f}", r["layout_from"], {k: round(v, 2) for k, v in r["by_idiom"].items()})


main()
