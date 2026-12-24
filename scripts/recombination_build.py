"""Choose the formats for the recombination test, before any answer exists: seeds, redraws, hashes, ceilings, lengths.

Usage: recombination_build.py <tokenizer.json> <out.json>   (Linux only). Prints the constants for coldread/__init__.py.
"""

import hashlib
import json
import re
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from random import Random

import tokenizers

import coldread
from coldread.generate import generate_all, tree_hash
from coldread.prompts import PILOT_PROMPT, PROMPTS
from coldread.recombine import (CONFLICT_SIZES, MAX_CEILING, SETS, generate_set, layout_f1, make, plan, shortcuts,
                                training_layouts)
from coldread.render import build_messages
from coldread.score import score_grammar
from coldread.train_data import _fingerprint, folders, layout, sample_bytes
from measure_prompts import chatml

FIRST_SEEDS = {"part1": 900001, "arm_a": 910001, "arm_b": 920001}
MAX_REDRAWS = 200


def scored(layouts, samples, endian, canonical):
    return [layout_f1(text, samples, endian, canonical) for text in layouts]


def main() -> None:
    tokenizer_path = Path(sys.argv[1])
    assert hashlib.sha256(tokenizer_path.read_bytes()).hexdigest() == coldread.TOKENIZER_SHA256
    tokenizer = tokenizers.Tokenizer.from_file(str(tokenizer_path))
    root = Path(tempfile.mkdtemp())
    generate_all(root / "train", coldread.TRAIN_SEED, coldread.TRAIN_PER_IDIOM, coldread.TRAIN_PREFIX)
    generate_all(root / "frozen")
    generate_all(root / "dev", coldread.DEV_SEED, 4, "dev")
    generate_all(root / "varied", coldread.VARIED_SEED, 4, coldread.VARIED_PREFIX, True)
    layouts = training_layouts(root / "train")
    taken = [_fingerprint(root / n) for n in ("train", "frozen", "dev", "varied")]

    seeds, draws, hashes = {}, {}, {}
    for name in SETS:
        seed = FIRST_SEEDS[name]
        while True:
            redraws = {}
            for format_id, kind, idiom, endian in plan(name) if name == "part1" else []:
                for number in range(MAX_REDRAWS):
                    _, samples, analysis = make(seed, format_id, kind, idiom, endian, number)
                    data = [b"".join(d for _, d in pieces) for pieces in samples]
                    if max(scored(layouts, data, endian, analysis["canonical"])) <= MAX_CEILING:
                        break
                else:
                    sys.exit(f"{format_id}: no format with a low enough ceiling in {MAX_REDRAWS} draws")
                if number:
                    redraws[format_id] = number
            target = root / f"{name}_{seed}"
            generate_set(target, name, seed, redraws)
            mine = _fingerprint(target)
            if len(mine["magic bytes"]) == len(plan(name)) and not any(mine[k] & other[k] for other in taken for k in mine):
                break
            seed += 1
        seeds[name], hashes[name] = seed, tree_hash(target)
        draws.update(redraws)
        taken.append(mine)
        root.joinpath(name).symlink_to(target)

    rows, checks = [], []
    rng = Random(coldread.SEED)
    for name in SETS:
        for (format_id, kind, idiom, endian), folder in zip(sorted(plan(name)), folders(root / name)):
            assert folder.name == format_id
            manifest = json.loads((folder / "manifest.json").read_text())
            data = sample_bytes(folder)
            messages = build_messages(data, "xxd", PROMPTS[PILOT_PROMPT])
            row = {"format": format_id, "set": name, "half": kind if name == "part1" else None, "idiom": idiom,
                   "endian": endian, "sizes": [len(d) for d in data],
                   "prompt_tokens": len(tokenizer.encode(chatml(messages), add_special_tokens=False).ids),
                   "shortcuts": shortcuts(data)}
            if name == "part1":
                f1 = scored(layouts, data, endian, [c for _, c in sorted(manifest["canonical_spans"].items())])
                order = sorted(range(len(layouts)), key=lambda i: -f1[i])
                row.update(ceiling=f1[order[0]], ceiling_layout=layouts[order[0]], layout=layout(folder))
                checks += [(folder, manifest, i, f1[i]) for i in order[:2] + rng.sample(order[2:], 3)]
            rows.append(row)

    def real(check):
        folder, manifest, i, _ = check
        magic = ", ".join(f"0x{b:02x}" for b in manifest_magic(folder))
        ksy = (layouts[i].replace("meta:\n", f"meta:\n  id: answer\n  endian: {manifest['endian']}\n", 1)
               .replace("{id: magic, }", f"{{id: magic, contents: [{magic}]}}"))
        assert f"[{magic}]" in ksy and "endian:" in ksy
        paths = {p.stem: p for p in (folder / "samples").iterdir()}
        return score_grammar(ksy, manifest, paths)["scores"]["earned"]["f1"]

    with ThreadPoolExecutor(max_workers=6) as pool:
        actual = list(pool.map(real, checks))
    wrong = sum(abs(a - c[3]) > 1e-12 for a, c in zip(actual, checks))
    if wrong:
        sys.exit(f"the fast scorer disagrees with the real one on {wrong} of {len(checks)}")
    Path(sys.argv[2]).write_text(json.dumps({
        "python": sys.version, "seeds": seeds, "draws": draws, "sha256": hashes, "training_layouts": len(layouts),
        "conflict_sizes": CONFLICT_SIZES, "checked_against_real_scorer": len(checks), "formats": rows}, indent=1) + "\n")
    print("SEEDS", seeds, "\nDRAWS", draws, "\nSHA", hashes, "\nreal-scorer checks", len(checks), "all equal,",
          sum(a > 0 for a in actual), "nonzero")
    for name in SETS:
        tokens = [r["prompt_tokens"] for r in rows if r["set"] == name]
        print(name, "tokens mean", round(sum(tokens) / len(tokens)), "max", max(tokens), "over 8000:", sum(t > 8000 for t in tokens))
    part1 = [r for r in rows if r["set"] == "part1"]
    for half in ("rep", "new"):
        print(half, "distinct layouts", len({r["layout"] for r in part1 if r["half"] == half}),
              "ceilings", round(min(r["ceiling"] for r in part1 if r["half"] == half), 3), max(r["ceiling"] for r in part1 if r["half"] == half))


def manifest_magic(folder: Path) -> bytes:
    return sample_bytes(folder)[0][:4]


main()
