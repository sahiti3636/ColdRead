"""Explain the rerun's score. Diagnostics only: nothing here changes a gate result.

Usage: diagnose_rerun.py <pilot_runs.jsonl> <out.json>
"""

import json
import re
import sys
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from coldread.generate import generate_all, tree_hash
from coldread.pilot import extract_ksy
from coldread.prompts import COPY_MARKS
from coldread.score import score_grammar

runs = [json.loads(line) for line in Path(sys.argv[1]).read_text().splitlines()]
first = [r for r in runs if r["attempt"] == 1]
root = Path(tempfile.mkdtemp())
generate_all(root)
formats = {f.name: (json.loads((f / "manifest.json").read_text()),
                    {p.stem: p for p in (f / "samples").iterdir()}) for f in sorted(root.iterdir())}


def template(magic: bytes) -> str:
    """The model's commonest answer, written without looking past the first four bytes."""
    return (f"meta:\n  id: t\n  endian: le\nseq:\n  - id: magic\n    contents: {list(magic)}\n"
            "  - id: version\n    type: u1\n  - id: flags\n    type: u1\n  - id: data\n    size-eos: true\n")


def blind(name: str) -> dict:
    manifest, samples = formats[name]
    s = score_grammar(template(samples["sample_00"].read_bytes()[:4]), manifest, samples)
    return {"format": name, "idiom": manifest["idiom"], **{k: s["scores"][k]["f1"] for k in ("earned", "all")}}


def rescore(run: dict) -> dict:
    """Score a truncated answer as if hitting the token cap were not an automatic zero."""
    s = score_grammar(extract_ksy(run["text"]), *formats[run["format"]])
    return {"format": run["format"], "idiom": run["idiom"], "variant": run["variant"], "compiled": s["compiled"],
            "failure": s["failure"], "parsed_all": s["parsed_all"],
            "earned": s["scores"]["earned"]["f1"], "all": s["scores"]["all"]["f1"]}


with ThreadPoolExecutor(max_workers=3) as pool:
    blind_rows = list(pool.map(blind, formats))
    truncated = list(pool.map(rescore, [r for r in first if r["truncated"]]))

by_run = {}
for r in runs:
    by_run.setdefault((r["format"], r["variant"]), []).append(r["text"])
names = lambda r: tuple(re.findall(r"^  - id: (\w+)", extract_ksy(r["text"]), re.MULTILINE))
result = {
    "formats_sha256": tree_hash(root),
    "first_attempts_with_earned_credit": [
        {k: r[k] for k in ("format", "variant")} | {"earned": r["scores"]["earned"]["f1"]}
        for r in first if r["scores"]["earned"]["f1"] > 0],
    "blind_template": {"mean_earned_f1": sum(b["earned"] for b in blind_rows) / 20,
                       "mean_all_f1": sum(b["all"] for b in blind_rows) / 20, "per_format": blind_rows},
    "truncated_rescored": truncated,
    "endian_stated": {e: Counter((re.search(r"endian: *(\w+)", extract_ksy(r["text"])) or [0, "none"])[1]
                                 for r in first if r["endian"] == e) for e in ("le", "be")},
    "top_level_fields": [[list(k), n] for k, n in Counter(map(names, first)).most_common(6)],
    "answers_with_any_example_text": sum(any(m in r["text"] for m in COPY_MARKS["example"]) for r in runs),
    "type_bytes_error": {v: sum("find type 'bytes'" in r["compiler_stderr"] and not r["compiled"]
                                for r in first if r["variant"] == v) for v in ("xxd", "compact")},
    "runs_repaired_to_compiling": sum(r["attempt"] > 1 and r["compiled"] for r in runs),
    "runs_with_repairs": sum(len(t) > 1 for t in by_run.values()),
    "repairs_identical_to_previous": sum(a == b for t in by_run.values() for a, b in zip(t, t[1:])),
    "repair_answers": sum(len(t) - 1 for t in by_run.values()),
    "prompts_over_8000_tokens": [[r["format"], r["variant"], r["prompt_tokens"]] for r in first
                                 if r["prompt_tokens"] > 8000],
}
Path(sys.argv[2]).write_text(json.dumps(result, indent=1) + "\n")
print(json.dumps(result, indent=1))
