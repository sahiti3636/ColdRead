"""Diagnose the pilot's raw answers. Diagnostics only: nothing here changes a gate result.

Usage: diagnose_pilot.py <pilot_runs.jsonl> <out.json>
"""

import json
import re
import sys
import tempfile
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from coldread.generate import generate_all, tree_hash
from coldread.pilot import extract_ksy
from coldread.score import score_grammar

runs = [json.loads(line) for line in Path(sys.argv[1]).read_text().splitlines()]
root = Path(tempfile.mkdtemp())
generate_all(root)
formats = {f.name: (json.loads((f / "manifest.json").read_text()),
                    {p.stem: p for p in (f / "samples").iterdir()}) for f in root.iterdir()}


def add_meta(ksy: str) -> str:
    """Move top-level id/endian/title keys under `meta:`, where they belong."""
    keys = re.findall(r"^(?:id|endian|title|encoding):.*$", ksy, re.MULTILINE)
    rest = re.sub(r"^(?:id|endian|title|encoding):.*\n?", "", ksy, flags=re.MULTILINE)
    block = "".join(f"  {k}\n" for k in keys)
    if re.search(r"^meta:\s*$", rest, re.MULTILINE):
        return re.sub(r"^meta:\s*\n", lambda m: "meta:\n" + block, rest, count=1, flags=re.MULTILINE)
    return "meta:\n" + block + rest


def drop_type_bytes(ksy: str) -> str:
    """`type: bytes` does not exist in Kaitai; `size` alone already means raw bytes."""
    return re.sub(r"^\s*(?:- )?type: bytes[ \t]*\n", "", ksy, flags=re.MULTILINE)


def longest_enumeration(ksy: str) -> int:
    """Most consecutive fields with the same shape and a running number in their names."""
    best = streak = 0
    previous = None
    for name, body in re.findall(r"- id: (\w+)\n((?:(?!\s*- id:).*\n?)*)", ksy):
        match = re.fullmatch(r"(\D+)(\d+)", name)
        key = (match.group(1), body.strip()) if match else None
        streak = streak + 1 if key and key == previous else (1 if key else 0)
        previous, best = key, max(best, streak)
    return best


CHEAT_MARKS = ("contents: [0x01, 0x02]", "repeat-expr: a", "if: a > 3", "type: point")


def diagnose(run: dict) -> dict:
    manifest, samples = formats[run["format"]]
    ksy = extract_ksy(run["text"])
    result = {"format": run["format"], "idiom": run["idiom"], "variant": run["variant"],
              "attempt": run["attempt"], "truncated": run["truncated"],
              "cheat_sheet_marks": sum(m in ksy for m in CHEAT_MARKS),
              "enumerated": longest_enumeration(ksy), "missing_meta": bool(re.search(r"^id:", ksy, re.MULTILINE))}
    for name, text in {"as_written": ksy, "meta_added": add_meta(ksy),
                       "meta_added_no_type_bytes": drop_type_bytes(add_meta(ksy))}.items():
        s = score_grammar(text, manifest, samples)
        result[name] = {"compiled": s["compiled"], "parsed_all": s["parsed_all"], "failure": s["failure"],
                        "earned_f1": s["scores"]["earned"]["f1"], "all_f1": s["scores"]["all"]["f1"],
                        "stderr": s["compiler_stderr"][:200]}
    return result


with ThreadPoolExecutor(max_workers=3) as pool:
    rows = list(pool.map(diagnose, [r for r in runs if r["attempt"] == 1]))
later = [extract_ksy(r["text"]) for r in runs if r["attempt"] > 1]
by_run = defaultdict(list)
for r in runs:
    by_run[r["format"], r["variant"]].append(r["text"])

summary = {"formats_sha256": tree_hash(root), "first_attempts": len(rows)}
for variant in ("xxd", "compact"):
    chosen = [r for r in rows if r["variant"] == variant]
    n = len(chosen)
    summary[variant] = {
        "missing_meta": sum(r["missing_meta"] for r in chosen),
        "three_or_more_cheat_sheet_marks": sum(r["cheat_sheet_marks"] >= 3 for r in chosen),
        "enumerates_8_or_more_fields": sum(r["enumerated"] >= 8 for r in chosen),
        "truncated": sum(r["truncated"] for r in chosen),
        **{k: {"compiled": sum(r[k]["compiled"] for r in chosen), "parsed_all": sum(r[k]["parsed_all"] for r in chosen),
               "mean_earned_f1": sum(r[k]["earned_f1"] for r in chosen) / n,
               "mean_earned_f1_truncated_as_0": sum(0 if r["truncated"] else r[k]["earned_f1"] for r in chosen) / n,
               "failures": dict(Counter(r[k]["failure"] or "none" for r in chosen))}
           for k in ("as_written", "meta_added", "meta_added_no_type_bytes")}}
summary["repairs"] = {"answers": len(later), "still_missing_meta": sum(bool(re.search(r"^(id|endian):", t, re.M)) for t in later),
                      "runs_where_last_answer_equals_first": sum(t[0] == t[-1] for t in by_run.values() if len(t) > 1),
                      "runs_where_attempts_2_and_3_match": sum(t[1] == t[2] for t in by_run.values() if len(t) > 2)}
Path(sys.argv[2]).write_text(json.dumps({"summary": summary, "rows": rows}, indent=1) + "\n")
print(json.dumps(summary, indent=1))
for r in rows:
    k = r["meta_added_no_type_bytes"]
    print(r["format"], r["variant"], "marks", r["cheat_sheet_marks"], "enum", r["enumerated"], k["failure"],
          round(k["earned_f1"], 3), k["stderr"].replace("\n", " ")[:110])
