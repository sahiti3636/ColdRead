"""Phase 3 acceptance: score the ground truth and the baselines on all 20 formats."""

import json
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from coldread.baseline import BASELINES, expected_trivial_f1
from coldread.generate import generate_all, tree_hash
from coldread.idioms import IDIOMS
from coldread.score import score_grammar

# Each step is cheap, so the parser may exhaust memory before the clock runs out.
LIGHT_LOOP = """
meta: {id: loop}
seq:
  - {id: x, size: 0, repeat: until, repeat-until: 'false'}
"""
# Each step is slow, so the clock always runs out first.
HEAVY_LOOP = f"""
meta: {{id: loop}}
seq:
  - {{id: x, size: 0, repeat: until, repeat-until: '{" + ".join(["_index * _index"] * 60)} < 0'}}
"""


def score_format(folder: Path) -> dict:
    manifest = json.loads((folder / "manifest.json").read_text())
    samples = {p.stem: p for p in sorted((folder / "samples").iterdir())}
    grammars = {"ground_truth": (folder / "spec.ksy").read_text(), **BASELINES}
    results = {name: score_grammar(ksy, manifest, samples) for name, ksy in grammars.items()}
    canonical = manifest["canonical_spans"]
    formula_ok = all(
        abs(results["trivial"]["samples"][n]["scores"]["all"]["f1"] - expected_trivial_f1(canonical[n])) < 1e-12
        and results["trivial"]["samples"][n]["scores"]["earned"]["f1"] == 0 for n in samples)
    return {"format": folder.name, "idiom": manifest["idiom"], "trivial_matches_formula": formula_ok,
            "all_parsed": all(r["parsed_all"] for r in results.values()),
            **{name: r["scores"] for name, r in results.items()}}


def run() -> dict:
    root = Path(tempfile.mkdtemp())
    generate_all(root)
    folders = sorted(root.iterdir())
    with ThreadPoolExecutor(max_workers=2) as pool:
        rows = list(pool.map(score_format, folders))
        manifest = json.loads((folders[0] / "manifest.json").read_text())
        sample = {"sample_00": folders[0] / "samples/sample_00.bin"}
        light, heavy = pool.map(lambda k: score_grammar(k, manifest, sample), (LIGHT_LOOP, HEAVY_LOOP))

    def mean(name, kind, idiom=None):
        values = [r[name][kind]["f1"] for r in rows if idiom in (None, r["idiom"])]
        return sum(values) / len(values)

    names = ("ground_truth", *BASELINES)
    checks = {
        "everything_parsed": all(r["all_parsed"] for r in rows),
        "ground_truth_is_1": all(r["ground_truth"][k]["f1"] == 1.0 for r in rows for k in ("all", "earned")),
        "trivial_matches_formula_and_earns_0": all(r["trivial_matches_formula"] for r in rows),
        "byte_slicer_earns_0": all(r["byte_slicer"]["earned"]["f1"] == 0 for r in rows),
        "blind_template_earns_0": all(r["blind_template"]["earned"]["f1"] == 0 for r in rows),
        "heavy_loop_is_timeout": heavy["failure"] == "timeout",
        "light_loop_is_stopped": light["failure"] in ("timeout", "oom"),
    }
    return {"python": sys.version, "formats_sha256": tree_hash(root), "checks": checks,
            "passed": all(checks.values()), "light_loop": light["samples"], "heavy_loop": heavy["samples"],
            "mean_f1": {n: {k: mean(n, k) for k in ("all", "earned")} for n in names},
            "earned_f1_by_idiom": {i: {n: mean(n, "earned", i) for n in names} for i in IDIOMS},
            "formats": rows}


if __name__ == "__main__":
    report = run()
    Path(sys.argv[1]).write_text(json.dumps(report, indent=1) + "\n")
    print(json.dumps({k: v for k, v in report.items() if k != "formats"}, indent=1))
    for r in report["formats"]:
        print(r["format"], r["idiom"], {n: round(r[n]["earned"]["f1"], 3) for n in BASELINES})
    sys.exit(0 if report["passed"] else 1)
