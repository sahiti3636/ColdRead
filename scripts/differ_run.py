"""Run the non-ML differ on the three scored sets and score it like any other answer.

The differ is handed the sample bytes only. Its grammar goes through score_grammar, unchanged.
Usage: differ_run.py <out.json>  (Linux only; refuses to overwrite, because it is run once)
"""

import json
import sys
import tempfile
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import coldread
from coldread.compile import ksc_version
from coldread.differ import infer
from coldread.generate import generate_all, tree_hash
from coldread.pilot import lists_bytes
from coldread.recombine import generate_set
from coldread.score import score_grammar


def mean(values) -> float:
    values = list(values)
    return sum(values) / len(values)


def answer(folder: Path) -> dict:
    paths = {p.stem: p for p in sorted((folder / "samples").iterdir())}
    started, error = time.perf_counter(), None
    try:
        ksy = infer([p.read_bytes() for p in paths.values()])
    except Exception:  # a crash is a zero for that format, not a reason to change the code
        ksy, error = "", traceback.format_exc()
    seconds = time.perf_counter() - started
    manifest = json.loads((folder / "manifest.json").read_text())  # read only now, for scoring
    result = score_grammar(ksy, manifest, paths)
    truth = score_grammar((folder / "spec.ksy").read_text(), manifest, paths)["scores"]["earned"]["f1"]
    listing = bool(ksy) and lists_bytes(ksy)
    return {"format": folder.name, "idiom": manifest["idiom"], "endian": manifest["endian"],
            "earned_f1": 0.0 if listing else result["scores"]["earned"]["f1"], "scores": result["scores"],
            "byte_listing": listing, "compiled": result["compiled"], "parsed_all": result["parsed_all"],
            "failure": "differ_crashed" if error else result["failure"], "error": error, "seconds": round(seconds, 3),
            "truth_f1": truth, "ksy": ksy}


def summary(rows: list[dict]) -> dict:
    def block(some):
        return {"formats": len(some), "earned_f1": mean(r["earned_f1"] for r in some),
                "raw_earned_f1": mean(r["scores"]["earned"]["f1"] for r in some),
                "precision": mean(r["scores"]["earned"]["precision"] for r in some),
                "recall": mean(r["scores"]["earned"]["recall"] for r in some),
                "perfect": sum(r["earned_f1"] > 1 - 1e-9 for r in some),
                "compiled": sum(r["compiled"] for r in some), "parsed_all": sum(r["parsed_all"] for r in some),
                "byte_listing": sum(r["byte_listing"] for r in some)}
    return {**block(rows), "by_idiom": {i: block([r for r in rows if r["idiom"] == i])
                                        for i in dict.fromkeys(r["idiom"] for r in rows)}}


def band(varied_f1: float) -> str:
    if varied_f1 >= 0.575:
        return "no measurable advantage for LoRA over a heuristic off-distribution: this is the headline"
    return "the off-distribution advantage is marginal" if varied_f1 >= 0.40 else "the task has a real floor"


def main() -> None:
    out = Path(sys.argv[1])
    if out.exists():
        sys.exit(f"{out} exists: the differ is run once")
    root = Path(tempfile.mkdtemp())
    generate_all(root / "frozen")
    generate_all(root / "varied", coldread.VARIED_SEED, 4, coldread.VARIED_PREFIX, True)
    generate_set(root / "part1", "part1", coldread.RECOMBINATION_SEEDS["part1"], coldread.RECOMBINATION_DRAWS)
    hashes = {name: tree_hash(root / name) for name in ("frozen", "varied", "part1")}
    assert hashes == {"frozen": coldread.FORMATS_SHA256, "varied": coldread.VARIED_FORMATS_SHA256,
                      "part1": coldread.RECOMBINATION_SHA256["part1"]}
    report = {"python": sys.version, "ksc": ksc_version(), "formats_sha256": hashes, "sets": {}}
    for name in hashes:
        with ThreadPoolExecutor(max_workers=4) as pool:
            rows = list(pool.map(answer, sorted(p for p in (root / name).iterdir() if p.is_dir())))
        assert all(r["truth_f1"] == 1.0 for r in rows), "the scorer no longer gives the true grammars 1.0"
        report["sets"][name] = {**summary(rows), "rows": rows}
    report["reading"] = band(report["sets"]["varied"]["earned_f1"])
    out.write_text(json.dumps(report, indent=1) + "\n")
    print(json.dumps({"reading": report["reading"], **{n: {k: v for k, v in s.items() if k != "rows"}
                                                      for n, s in report["sets"].items()}}, indent=1))


if __name__ == "__main__":
    main()
