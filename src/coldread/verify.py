"""Prove each ground-truth grammar parses its own samples into the manifest's spans (brief 5)."""

import json
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from coldread.compile import compile_ksy
from coldread.generate import MIN_EARNED, generate_all, tree_hash
from coldread.score import collapse, leaf_spans


def check_format(folder: Path) -> dict:
    manifest = json.loads((folder / "manifest.json").read_text())
    result = {"format": folder.name, "idiom": manifest["idiom"], "endian": manifest["endian"], "problems": []}
    with tempfile.TemporaryDirectory() as tmp:
        compiled = compile_ksy((folder / "spec.ksy").read_text(), Path(tmp) / "parser")
        if not compiled.ok:
            result["problems"].append(f"compile: {compiled.stderr}")
            return result
        earned = []
        for sample in sorted((folder / "samples").glob("*.bin")):
            parsed = leaf_spans(compiled.module_path, sample)
            if parsed.status != "ok":
                result["problems"].append(f"{sample.stem}: {parsed.status} {parsed.detail}")
                continue
            found = [tuple(s) for s in parsed.value]
            raw = sorted(tuple(s) for f in manifest["fields"] for s in f["spans"][sample.stem])
            truth = manifest["canonical_spans"][sample.stem]
            canonical = [(t["offset"], t["length"]) for t in truth]
            unclear = [(t["offset"], t["length"]) for t in truth if t["internally_ambiguous"]]
            if found != raw:
                result["problems"].append(f"{sample.stem}: raw spans differ")
            if collapse(found, unclear) != canonical:
                result["problems"].append(f"{sample.stem}: canonical spans differ")
            if sum(length for _, length in canonical) != sample.stat().st_size:
                result["problems"].append(f"{sample.stem}: spans do not cover the file")
            earned.append(sum(not t["is_giveaway"] for t in truth))
        result["earned_leaves_per_sample"] = earned
        if len(earned) != 8 or min(earned) < MIN_EARNED:
            result["problems"].append(f"earned leaves: {earned}")
    return result


def run(formats_dir: Path) -> dict:
    log = generate_all(formats_dir)
    folders = sorted(p for p in formats_dir.iterdir() if p.is_dir())
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(check_format, folders))
    passed = sum(not r["problems"] for r in results)
    return {"python": sys.version, "tree_sha256": tree_hash(formats_dir), "passed_formats": passed,
            "total_formats": len(results), "passed": passed == len(results) == 20,
            "resampling": log, "formats": results}


if __name__ == "__main__":
    report = run(Path(sys.argv[1]))
    Path(sys.argv[2]).write_text(json.dumps(report, indent=1) + "\n")
    print(json.dumps({k: v for k, v in report.items() if k != "formats"}, indent=1))
    for r in report["formats"]:
        print(r["format"], r["idiom"], r["endian"], r.get("earned_leaves_per_sample"), r["problems"][:3])
    sys.exit(0 if report["passed"] else 1)
