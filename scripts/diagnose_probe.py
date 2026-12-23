"""Is structure hidden behind syntax errors? Diagnostics only: nothing here changes a decision.

Fixes the three known mistakes by script (keys outside `meta:`, `type: bytes`, dashes in names), then rescores.
Usage: diagnose_probe.py <seed> <out.json> <runs.jsonl>...
"""

import json
import re
import sys
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from coldread.generate import generate_all, tree_hash
from coldread.pilot import grammar_of
from coldread.score import score_grammar

root = Path(tempfile.mkdtemp())
generate_all(root, int(sys.argv[1]))
KEYS = r"^(?:id|endian|title|encoding|file-extension):.*\n?"


def fix(ksy: str) -> str:
    keys = "".join(f"  {k.strip()}\n" for k in re.findall(KEYS, ksy, re.MULTILINE))
    rest = re.sub(KEYS, "", ksy, flags=re.MULTILINE)
    if keys:
        rest, n = re.subn(r"^meta:\s*\n", lambda m: "meta:\n" + keys, rest, count=1, flags=re.MULTILINE)
        rest = rest if n else "meta:\n" + keys + rest
    rest = re.sub(r"^(\s*)- type: bytes[ \t]*\n\s*", r"\1- ", rest, flags=re.MULTILINE)
    return re.sub(r"^\s*type: bytes[ \t]*(?:#.*)?\n", "", rest, flags=re.MULTILINE)


def diagnose(run: dict) -> dict:
    folder = root / run["format"]
    ksy = grammar_of(run["text"], run["prompt"])
    s = score_grammar(fix(ksy), json.loads((folder / "manifest.json").read_text()),
                      {p.stem: p for p in (folder / "samples").iterdir()}) if ksy else None
    prose = re.split(r"```|~~~", run["text"])[0].lower()
    return {"prompt": run["prompt"], "format": run["format"], "idiom": run["idiom"], "variant": run["variant"],
            "endian": run["endian"], "as_written": run["failure"], "truncated": run["truncated"],
            "fixed": {"compiled": s["compiled"], "failure": s["failure"], "stderr": s["compiler_stderr"][:300],
                      "earned": s["scores"]["earned"]["f1"], "all": s["scores"]["all"]["f1"]} if s else None,
            "analysis_links_length_to_file_size": bool(re.search(
                r"(file size|size of the file|length of the file|file length|total (?:size|length))", prose)),
            "stated_endian": (re.search(r"endian: *(\w+)", ksy) or [0, None])[1]}


runs = [json.loads(line) for f in sys.argv[3:] for line in Path(f).read_text().splitlines()]
with ThreadPoolExecutor(max_workers=4) as pool:
    rows = list(pool.map(diagnose, [r for r in runs if r["attempt"] == 1]))
summary = {"formats_sha256": tree_hash(root)}
for prompt in dict.fromkeys(r["prompt"] for r in rows):
    chosen = [r for r in rows if r["prompt"] == prompt]
    fixed = [r["fixed"] or {"compiled": False, "failure": "no_grammar", "earned": 0, "all": 0} for r in chosen]
    summary[prompt] = {
        "answers": len(chosen), "compile_after_fix": sum(f["compiled"] for f in fixed),
        "parse_all_after_fix": sum(f["failure"] is None for f in fixed),
        "failures_after_fix": dict(Counter(f["failure"] or "none" for f in fixed)),
        "earned_f1_after_fix": sum(f["earned"] for f in fixed) / len(fixed),
        "all_f1_after_fix": sum(f["all"] for f in fixed) / len(fixed),
        "analysis_links_length_to_file_size": sum(r["analysis_links_length_to_file_size"] for r in chosen),
        "endian_right": sum(r["stated_endian"] == r["endian"] for r in chosen),
        "endian_stated": dict(Counter(str(r["stated_endian"]) for r in chosen))}
Path(sys.argv[2]).write_text(json.dumps({"summary": summary, "rows": rows}, indent=1) + "\n")
print(json.dumps(summary, indent=1))
