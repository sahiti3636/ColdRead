"""Prove each ground-truth grammar parses its own samples into the manifest's spans (brief 5)."""

import json
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from coldread import SEED
from coldread.compile import compile_ksy
from coldread.generate import FORMATS_PER_IDIOM, MIN_EARNED, generate_all, tree_hash
from coldread.idioms import IDIOMS
from coldread.score import collapse, leaves


def anchored_truth(anchor: str, sample: str, file_size: int, spans: dict, parsed: list) -> list[int]:
    """What each instance of an anchored field must hold, from observed structure, not the field itself."""
    if anchor == "file_size":
        return [file_size]
    if anchor == "blob_length":  # the blob is size-eos, so its parsed length ignores payload_size
        offset, length, _ = parsed[-1]
        assert offset + length == file_size
        return [length]
    if anchor == "string_length":
        return [length for _, length in spans["name"][sample]]
    if anchor == "record_count":
        return [len(spans["marker"][sample])]
    if anchor == "chunk_payload_length":
        return [length for _, length in spans["payload"][sample]]
    raise ValueError(f"no value check for anchor {anchor!r}")


def check_values(manifest: dict, sample: Path, parsed: list, tally: dict) -> list[str]:
    """Compare every anchored field with the structure it describes.

    Each value is read twice: by the compiled parser, using the .ksy's byte order, and from the raw
    bytes, using the manifest's. Spans alone cannot reveal a byte order that is wrong in both places.
    """
    data = sample.read_bytes()
    spans = {f["id"]: f["spans"] for f in manifest["fields"]}
    by_parser = {(offset, length): value for offset, length, value in parsed}
    right, wrong = ("little", "big") if manifest["endian"] == "le" else ("big", "little")
    problems = []
    for field in manifest["fields"]:
        if not field["anchored"]:
            continue
        expected = anchored_truth(field["anchored"], sample.stem, len(data), spans, parsed)
        where = spans[field["id"]][sample.stem]
        entry = tally.setdefault(field["id"], {"anchored": field["anchored"], "width": where[0][1],
                                               "checked": 0, "correct": 0, "wrong_order_would_fail": 0})
        if len(where) != len(expected):
            problems.append(f"{sample.stem}: {field['id']} has {len(where)} instances, not {len(expected)}")
        for (offset, length), truth in zip(where, expected):
            raw = data[offset:offset + length]
            values = (by_parser.get((offset, length)), int.from_bytes(raw, right))
            entry["checked"] += 1
            entry["wrong_order_would_fail"] += int.from_bytes(raw, wrong) != truth
            if values == (truth, truth):
                entry["correct"] += 1
            else:
                problems.append(f"{sample.stem}: {field['id']} parser={values[0]} raw={values[1]} actual={truth}")
    return problems


def check_format(folder: Path) -> dict:
    manifest = json.loads((folder / "manifest.json").read_text())
    result = {"format": folder.name, "idiom": manifest["idiom"], "endian": manifest["endian"], "problems": [],
              "anchored_values": {}}
    with tempfile.TemporaryDirectory() as tmp:
        compiled = compile_ksy((folder / "spec.ksy").read_text(), Path(tmp) / "parser")
        if not compiled.ok:
            result["problems"].append(f"compile: {compiled.stderr}")
            return result
        earned = []
        for sample in sorted((folder / "samples").glob("*.bin")):
            parsed = leaves(compiled.module_path, sample)
            if parsed.status != "ok":
                result["problems"].append(f"{sample.stem}: {parsed.status} {parsed.detail}")
                continue
            found = [tuple(s[:2]) for s in parsed.value]
            result["problems"] += check_values(manifest, sample, parsed.value, result["anchored_values"])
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


def run(formats_dir: Path, seed: int = SEED, per_idiom: int = FORMATS_PER_IDIOM, prefix: str = "fmt",
        varied: bool = False) -> dict:
    log = generate_all(formats_dir, seed, per_idiom, prefix, varied)
    folders = sorted(p for p in formats_dir.iterdir() if p.is_dir())
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(check_format, folders))
    passed = sum(not r["problems"] for r in results)
    return {"python": sys.version, "seed": seed, "tree_sha256": tree_hash(formats_dir), "passed_formats": passed,
            "total_formats": len(results), "passed": passed == len(results) == per_idiom * len(IDIOMS),
            "resampling": log, "formats": results}


if __name__ == "__main__":  # verify <formats dir> [seed [per idiom [id prefix [varied]]]] <report.json>
    report = run(Path(sys.argv[1]), *map(int, sys.argv[2:-1][:2]), *sys.argv[4:-1][:1], *map(bool, sys.argv[5:-1]))
    Path(sys.argv[-1]).write_text(json.dumps(report, indent=1) + "\n")
    print(json.dumps({k: v for k, v in report.items() if k != "formats"}, indent=1))
    for r in report["formats"]:
        print(r["format"], r["idiom"], r["endian"], r["problems"][:3] or "ok", " ".join(
            f"{k}({v['width']}B)={v['correct']}/{v['checked']}" for k, v in r["anchored_values"].items()))
    sys.exit(0 if report["passed"] else 1)
