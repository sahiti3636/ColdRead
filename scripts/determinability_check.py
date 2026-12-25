"""Compare what the differ recovered with what the manifests say can be recovered.

A leaf is one field definition. It is flagged if a boundary it touches is undeterminable, or it is internally ambiguous,
or its width is undeterminable. It is recovered if the differ's own spans, before any tiling collapse, contain every
instance of it in all 8 samples. Reads differ_results.json; changes no manifest and no score.
Usage: determinability_check.py <out.json>  (Linux only)
"""

import json
import sys
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import coldread
from coldread.compile import compile_ksy
from coldread.generate import generate_all, tree_hash
from coldread.recombine import generate_set
from coldread.score import leaf_spans

ROOT = Path(__file__).resolve().parent.parent


def predicted(ksy: str, samples: list[Path]) -> dict[str, set]:
    with tempfile.TemporaryDirectory() as tmp:
        compiled = compile_ksy(ksy, Path(tmp) / "parser")
        assert compiled.ok, compiled.stderr
        out = {}
        for path in samples:
            parsed = leaf_spans(compiled.module_path, path)
            assert parsed.status == "ok", parsed.detail
            out[path.stem] = {tuple(s) for s in parsed.value}
        return out


def check(job: tuple[Path, str]) -> dict:
    folder, ksy = job
    manifest = json.loads((folder / "manifest.json").read_text())
    spans = predicted(ksy, sorted((folder / "samples").iterdir()))
    edges = {name: {o for o, _ in found} | {o + n for o, n in found} for name, found in spans.items()}
    fields = {f["id"]: f for f in manifest["fields"]}
    leaves = []
    for f in manifest["fields"]:
        reasons = [name for name, on in (("undeterminable boundary", not f["determinable"]["boundary"]),
                                         ("internally ambiguous", f["internally_ambiguous"]),
                                         ("undeterminable width", not f["determinable"]["width"])) if on]
        got = [tuple(s) in spans[name] for name, all_spans in f["spans"].items() for s in all_spans]
        leaves.append({"leaf": f["id"], "type": f["type"], "giveaway": f["is_giveaway"], "flags": reasons,
                       "recovered": all(got), "instances_found": sum(got), "instances": len(got)})
    # The same question for each boundary the manifest calls undeterminable: did the differ draw a line exactly there?
    drawn = []
    for b in (b for b in manifest["boundaries"] if b["determined_by"] is None):
        left, right, hits = fields[b["left"]]["spans"], fields[b["right"]]["spans"], []
        for name in left:
            starts = {o for o, _ in map(tuple, right[name])}
            hits += [o + n in edges[name] for o, n in left[name] if o + n in starts]
        drawn.append({"left": b["left"], "right": b["right"], "places": len(hits), "drawn": sum(hits)})
    return {"format": folder.name, "idiom": manifest["idiom"], "leaves": leaves, "undeterminable_boundaries": drawn}


def main() -> None:
    root = Path(tempfile.mkdtemp())
    generate_all(root / "frozen")
    generate_all(root / "varied", coldread.VARIED_SEED, 4, coldread.VARIED_PREFIX, True)
    generate_set(root / "part1", "part1", coldread.RECOMBINATION_SEEDS["part1"], coldread.RECOMBINATION_DRAWS)
    assert [tree_hash(root / n) for n in ("frozen", "varied", "part1")] == [
        coldread.FORMATS_SHA256, coldread.VARIED_FORMATS_SHA256, coldread.RECOMBINATION_SHA256["part1"]]
    differ = json.loads((ROOT / "results" / "differ_results.json").read_text())["sets"]
    jobs = [(root / name / r["format"], r["ksy"]) for name in differ for r in differ[name]["rows"]]
    with ThreadPoolExecutor(max_workers=4) as pool:
        rows = list(pool.map(check, jobs))
    groups: dict[str, list] = {"A": [], "B": [], "C": []}
    agree = 0
    for r in rows:
        for leaf in r["leaves"]:
            group = ("C" if leaf["recovered"] else "A") if leaf["flags"] else (None if leaf["recovered"] else "B")
            if group:
                groups[group].append({"format": r["format"], "idiom": r["idiom"], **leaf})
            else:
                agree += 1
    out = {"python": sys.version, "leaves": sum(len(r["leaves"]) for r in rows), "recovered_and_determinable": agree,
           "counts": {k: len(v) for k, v in groups.items()}, **groups,
           "undeterminable_boundaries": [{"format": r["format"], "idiom": r["idiom"], **b}
                                         for r in rows for b in r["undeterminable_boundaries"]]}
    Path(sys.argv[1]).write_text(json.dumps(out, indent=1) + "\n")
    print(out["leaves"], agree, out["counts"])
    for k, v in groups.items():
        print(k, Counter((x["leaf"], x["type"], tuple(x["flags"])) for x in v))
    for k in "AB":
        for x in groups[k]:
            print(k, x)
    for x in groups["C"]:
        if "undeterminable boundary" in x["flags"]:
            print("C", x)
    for b in out["undeterminable_boundaries"]:
        print(b)


if __name__ == "__main__":
    main()
