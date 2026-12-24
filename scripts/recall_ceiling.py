"""For each varied format, the best any memorised training layout could earn, next to what the trained model earned.

Exploratory: written after the LoRA scores were seen. Usage: recall_ceiling.py <varied runs.jsonl> <out.json> (Linux only)
"""

import json
import re
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from coldread import (TRAIN_FORMATS_SHA256, TRAIN_PER_IDIOM, TRAIN_PREFIX, TRAIN_SEED, VARIED_FORMATS_SHA256,
                      VARIED_PREFIX, VARIED_SEED)
from coldread.generate import generate_all, tree_hash
from coldread.score import score_grammar


def main() -> None:
    root = Path(tempfile.mkdtemp())
    generate_all(root / "scored", VARIED_SEED, 4, VARIED_PREFIX, True)
    generate_all(root / "train", TRAIN_SEED, TRAIN_PER_IDIOM, TRAIN_PREFIX)
    assert tree_hash(root / "scored") == VARIED_FORMATS_SHA256 and tree_hash(root / "train") == TRAIN_FORMATS_SHA256
    layouts = set()
    for folder in (root / "train").iterdir():
        ksy = re.sub(r"id: train_\d+", "id: answer", (folder / "spec.ksy").read_text())
        layouts.add(re.sub(r"contents: \[.*?\]", "contents: MAGIC", ksy).replace("endian: be", "endian: le"))
    layouts = sorted(layouts)
    formats = []
    for folder in sorted((root / "scored").iterdir()):
        formats.append((json.loads((folder / "manifest.json").read_text()),
                        {p.stem: p for p in sorted((folder / "samples").iterdir())}))

    def score(job):
        ksy, (manifest, paths) = job
        magic = ", ".join(f"0x{b:02x}" for b in paths["sample_00"].read_bytes()[:4])
        ksy = ksy.replace("MAGIC", f"[{magic}]").replace("endian: le", f"endian: {manifest['endian']}")
        return score_grammar(ksy, manifest, paths)["scores"]["earned"]["f1"]

    with ThreadPoolExecutor(max_workers=8) as pool:
        flat = list(pool.map(score, [(k, f) for f in formats for k in layouts]))
    model = {r["format"]: r["scores"]["earned"]["f1"] for r in map(json.loads, open(sys.argv[1])) if r["attempt"] == 1}
    rows = []
    for i, (manifest, paths) in enumerate(formats):
        name = paths["sample_00"].parent.parent.name
        rows.append({"format": name, "idiom": manifest["idiom"], "model_f1": model[name],
                     "best_training_layout_f1": max(flat[i * len(layouts):(i + 1) * len(layouts)])})
    report = {"python": sys.version, "layouts": len(layouts), "rows": rows,
              "mean_model": sum(r["model_f1"] for r in rows) / len(rows),
              "mean_ceiling": sum(r["best_training_layout_f1"] for r in rows) / len(rows)}
    Path(sys.argv[2]).write_text(json.dumps(report, indent=1) + "\n")
    for r in rows:
        print(r["format"], r["idiom"], round(r["model_f1"], 3), round(r["best_training_layout_f1"], 3))
    print(report["layouts"], report["mean_model"], report["mean_ceiling"])


main()
