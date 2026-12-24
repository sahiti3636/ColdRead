"""The measures that memorised layouts cannot satisfy (results/lora_notes.md, rule 3), from saved first answers.

Usage: lora_metrics.py <runs.jsonl> <frozen|varied> <report.json>   (Linux only)
"""

import json
import re
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

import yaml

from coldread import FORMATS_SHA256, SEED, VARIED_FORMATS_SHA256, VARIED_PREFIX, VARIED_SEED
from coldread.generate import generate_all, tree_hash
from coldread.pilot import grammar_of

WIDTH = {f"{sign}{n}": n for sign in "us" for n in (1, 2, 4, 8)}
SIZING = ("size", "repeat-expr", "repeat-until")


def parse(ksy: str) -> dict | None:
    try:
        doc = yaml.safe_load(ksy)
    except yaml.YAMLError:
        return None
    return doc if isinstance(doc, dict) and isinstance(doc.get("seq"), list) else None


def items(seq) -> list[dict]:
    return [f for f in seq or [] if isinstance(f, dict)]


def type_seq(doc: dict, name) -> list[dict]:
    kinds = doc.get("types")
    body = kinds.get(name) if isinstance(kinds, dict) and isinstance(name, str) else None
    return items(body.get("seq")) if isinstance(body, dict) else []


def shape(doc: dict, seq=None, depth: int = 0) -> list:
    """Fields in order with everything except the magic's bytes; sub-types are expanded, so their names don't matter."""
    out = []
    for f in items(doc["seq"] if seq is None else seq):
        rest = {k: str(v) for k, v in f.items() if k not in ("type", "contents", "doc")}
        inner = type_seq(doc, f.get("type"))
        kind = shape(doc, inner, depth + 1) if inner and depth < 5 else str(f.get("type"))
        out.append([sorted(rest.items()), kind, "contents" in f])
    return out


def record(doc: dict) -> dict | None:
    """The first repeated sub-type: its field widths and its count."""
    for f in items(doc["seq"]):
        inner = type_seq(doc, f.get("type"))
        if "repeat" in f and inner:
            return {"widths": [WIDTH.get(str(x.get("type"))) for x in inner], "count": str(f.get("repeat-expr"))}
    return None


def header(doc: dict) -> list[tuple]:
    return [(f.get("id"), f.get("type")) for f in items(doc["seq"]) if f.get("id") not in ("magic", "file_len", "blob")]


def payload_offset(doc: dict) -> int | None:
    """Byte offset of a top-level two-byte `payload_size`, or None. -1 if named but its place cannot be computed."""
    offset = 0
    for f in items(doc["seq"]):
        if f.get("id") == "payload_size":
            return offset if WIDTH.get(str(f.get("type"))) == 2 else -1
        size = len(f["contents"]) if isinstance(f.get("contents"), (list, str)) else WIDTH.get(str(f.get("type")), f.get("size"))
        if type(size) is not int or "repeat" in f:
            return -1 if any(x.get("id") == "payload_size" for x in items(doc["seq"])) else None
        offset += size
    return None


def expressions(doc: dict, anchored: set[str]) -> dict[str, bool]:
    """Does an anchored field, by name, size the last raw region, or size or repeat anything else?"""
    kinds = doc.get("types") if isinstance(doc.get("types"), dict) else {}
    found = {"blob": False, "other": False}
    top = items(doc["seq"])
    for f in top + [x for name in kinds for x in type_seq(doc, name)]:
        used = {w for key in SIZING if key in f for w in re.findall(r"[a-z_]\w*", str(f[key]))}
        if used & {"payload_size", "file_len"} & anchored:
            found["blob"] = found["blob"] or f is top[-1]
        elif used & anchored:
            found["other"] = True
    return found


def measure(ksy: str, run: dict, truth: dict, manifest: dict) -> dict:
    """None means the measure does not apply to this format. An unreadable answer fails every one that does."""
    doc = parse(ksy) if run["compiled"] and not run["truncated"] else None
    idiom, has_payload = manifest["idiom"], any(f["id"] == "payload_size" for f in manifest["fields"])
    anchored = {f["id"] for f in manifest["fields"] if f["anchored"]}
    meta = re.search(r"\bendian:\s*(le|be)\b", ksy)  # readable even when the grammar does not compile
    got, want = (record(doc) if doc else None), record(truth)
    uses = expressions(doc, anchored) if doc else {"blob": False, "other": False}
    offset = payload_offset(doc) if doc else None
    records = idiom in ("count_array", "fixed_array")
    return {
        "exact_structure": bool(doc) and shape(doc) == shape(truth),
        "endian_correct": bool(meta) and meta.group(1) == manifest["endian"],
        "says_little_endian": bool(meta) and meta.group(1) == "le",
        "record_widths": (got or {}).get("widths") == want["widths"] if records else None,
        "record_count": (got or {}).get("count") == want["count"] if idiom == "fixed_array" else None,
        "header_layout": bool(doc) and header(doc) == header(truth) if idiom == "fixed_header" else None,
        "sizes_blob_from_length_and_parses": uses["blob"] and run["parsed_all"] if manifest["fields"][-1]["id"] == "blob" else None,
        "other_expression_and_parses": uses["other"] and run["parsed_all"]
        if idiom in ("lp_string", "count_array", "tlv_chunks") else None,
        "payload_size_placed": offset == payload_offset(truth) if has_payload else None,
        "payload_size_invented": "payload_size" in ksy if not has_payload else None,
    }


def main() -> None:
    runs_path, which, out = sys.argv[1:]
    varied = which == "varied"
    root = Path(tempfile.mkdtemp())
    generate_all(root, *((VARIED_SEED, 4, VARIED_PREFIX, True) if varied else (SEED,)))
    assert tree_hash(root) == (VARIED_FORMATS_SHA256 if varied else FORMATS_SHA256)
    runs = [r for r in map(json.loads, open(runs_path)) if r["attempt"] == 1 and r["variant"] == "xxd"]
    assert sorted(r["format"] for r in runs) == sorted(p.name for p in root.iterdir())
    rows = []
    for run in runs:
        manifest = json.loads((root / run["format"] / "manifest.json").read_text())
        truth = parse((root / run["format"] / "spec.ksy").read_text())
        ksy = grammar_of(run["text"], run["prompt"])
        rows.append({"format": run["format"], "idiom": run["idiom"], "endian": run["endian"],
                     "earned_f1": run["scores"]["earned"]["f1"], "byte_listing": run.get("enumerated"),
                     "answer_distinct_shape": json.dumps(shape(parse(ksy))) if parse(ksy) else None,
                     **measure(ksy, run, truth, manifest)})

    def table(chosen):
        keys = list(measure("", {"compiled": False, "truncated": False, "parsed_all": False},
                            parse((root / rows[0]["format"] / "spec.ksy").read_text()),
                            json.loads((root / rows[0]["format"] / "manifest.json").read_text())))
        counts = {}
        for key in keys:
            values = [r[key] for r in chosen if r[key] is not None]
            counts[key] = {"yes": sum(values), "of": len(values)}
        return counts

    groups = defaultdict(list)
    for r in rows:
        groups[r["idiom"]].append(r)
    report = {"set": which, "runs": runs_path, "overall": table(rows), "by_idiom": {k: table(v) for k, v in groups.items()},
              "distinct_answers": len({r["answer_distinct_shape"] for r in rows if r["answer_distinct_shape"]}), "rows": rows}
    Path(out).write_text(json.dumps(report, indent=1) + "\n")
    print(json.dumps(report["overall"], indent=1), "distinct answers:", report["distinct_answers"])


if __name__ == "__main__":
    main()
