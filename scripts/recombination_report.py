"""Read the finished answers by the rules in results/recombination_rules.md.

Usage: recombination_report.py <folder with recombination_*_runs.jsonl> <recombination_formats.json> <out.json>  (Linux only)
"""

import json
import re
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import coldread
from coldread.generate import tree_hash
from coldread.pilot import grammar_of
from coldread.prompts import COPY_LIMIT
from coldread.recombine import SETS, generate_set, layout_f1
from coldread.score import score_grammar
from lora_metrics import WIDTH, items, parse, type_seq

MARGIN, MIN_F1, EPS = 0.10, 0.50, 1e-9
TRAINING_ORDER = ["marker", "reading", "status"]


def exceeds(f1: float, ceiling: float, byte_listing: bool) -> bool:
    return not byte_listing and f1 >= ceiling + MARGIN - EPS and f1 >= MIN_F1 - EPS


def band(hits: list[dict], swap_expected: float) -> str:
    """`hits` are the exceeding formats, each with its half, idiom and layout."""
    n, idioms, layouts = len(hits), len({h["idiom"] for h in hits}), len({h["layout"] for h in hits})
    if n >= 16 and idioms >= 3 and layouts >= 6 and n >= 2 * swap_expected:
        return ("recombination" if sum(h["half"] == "new" for h in hits) >= 8
                else "holds only for the combinations already noticed")
    return "suggestive, not sufficient" if n >= 12 and idioms >= 2 else "no evidence at this power"


def names_reading(counts: dict) -> str:
    n = sum(counts.values())
    if n < 8:
        return "fewer than 8: counts only"
    return ("boundaries read, meanings recited" if counts["recited"] >= 0.8 * n
            else "both read" if counts["follows the bytes"] >= 0.8 * n else "mixed")


def version_kind_reading(right: int, of: int) -> str:
    return "fewer than 16: counts only" if of < 16 else "read" if right >= 0.75 * of else "not shown"


def arms_reading(a: int, b: int) -> str:
    if b >= 15:
        return ("byte order is inferred from the file size: the result survives" if a >= 15
                else "contradiction: arm A is suspect, investigate before reporting either")
    if b <= 5:
        return "it was a cue: the claim is withdrawn"
    return "unresolved"


def record_names(answer: dict | None, truth: dict) -> str | None:
    """None unless the answer has a record with the right widths in the right order."""
    def record(doc):
        return next((type_seq(doc, f.get("type")) for f in items(doc["seq"]) if "repeat" in f and type_seq(doc, f.get("type"))), [])

    if answer is None:
        return None
    got, want = record(answer), record(truth)
    if not got or [WIDTH.get(str(f.get("type"))) for f in got] != [WIDTH[f["type"]] for f in want]:
        return None
    names, roles = [str(f.get("id")) for f in got], [f["id"] for f in want]
    if all(names[roles.index(r)] == r for r in ("marker", "status")):
        return "follows the bytes"
    return "recited" if names == TRAINING_ORDER else "other"


def front_names(answer: dict | None, truth: dict) -> bool | None:
    """Is the constant byte `version` and the varying one `kind` or `flags`? None unless bytes 6 and 7 are two u1."""
    if answer is None:
        return None
    fields, position = items(answer["seq"]), 0
    for i, f in enumerate(fields):
        if position == 6:
            pair = fields[i:i + 2]
            if len(pair) < 2 or any(str(p.get("type")) not in ("u1", "s1") or "repeat" in p for p in pair):
                return None
            names = dict(zip([f["id"] for f in items(truth["seq"])[2:4]], [str(p.get("id")) for p in pair]))
            return names["version"] == "version" and names["kind"] in ("kind", "flags")
        size = len(f["contents"]) if isinstance(f.get("contents"), (list, str)) else WIDTH.get(str(f.get("type")), f.get("size"))
        if type(size) is not int or "repeat" in f:
            return None
        position += size
    return None


def main() -> None:
    folder, design, out = Path(sys.argv[1]), json.loads(Path(sys.argv[2]).read_text()), Path(sys.argv[3])
    root = Path(tempfile.mkdtemp())
    info = {r["format"]: r for r in design["formats"]}
    answers = {}
    for name in SETS:
        generate_set(root / name, name, coldread.RECOMBINATION_SEEDS[name], coldread.RECOMBINATION_DRAWS)
        assert tree_hash(root / name) == coldread.RECOMBINATION_SHA256[name] == design["sha256"][name]
        runs = [json.loads(line) for line in (folder / f"recombination_{name}_runs.jsonl").open()]
        assert sorted(r["format"] for r in runs) == sorted(p.name for p in (root / name).iterdir())
        assert all(r["attempt"] == 1 and r["failure"] != "harness_error" for r in runs)
        answers[name] = runs

    report: dict = {"copied": {n: sum(r["copied"] for r in runs) / len(runs) for n, runs in answers.items()}}
    if any(rate > COPY_LIMIT for rate in report["copied"].values()):
        sys.exit(f"copying gate: no score is reported {report['copied']}")

    arms = {}
    for name in ("arm_a", "arm_b"):
        rows = []
        for r in answers[name]:
            said = re.search(r"\bendian:\s*(le|be)\b", grammar_of(r["text"], r["prompt"]))
            rows.append({"format": r["format"], "idiom": r["idiom"], "true": r["endian"], "said": said and said.group(1),
                         "prompt_tokens": r["prompt_tokens"], "earned_f1": r["scores"]["earned"]["f1"]})
        arms[name] = {"correct": sum(x["true"] == x["said"] for x in rows), "of": len(rows),
                      "said_little": sum(x["said"] == "le" for x in rows), "rows": rows}
    report["byte_order"] = {"reading": arms_reading(arms["arm_a"]["correct"], arms["arm_b"]["correct"]), **arms}

    grammars, rows = {}, []
    for r in answers["part1"]:
        spec, ksy = info[r["format"]], grammar_of(r["text"], r["prompt"])
        grammars[r["format"]] = (ksy, r["enumerated"], r["truncated"])
        truth = parse((root / "part1" / r["format"] / "spec.ksy").read_text())
        doc = parse(ksy) if r["compiled"] and not r["truncated"] else None
        f1 = r["scores"]["earned"]["f1"]
        rows.append({"format": r["format"], "half": spec["half"], "idiom": r["idiom"], "endian": r["endian"],
                     "layout": spec["layout"], "ceiling": spec["ceiling"], "earned_f1": f1, "byte_listing": r["enumerated"],
                     "compiled": r["compiled"], "parsed_all": r["parsed_all"],
                     "exceeds": exceeds(f1, spec["ceiling"], r["enumerated"]),
                     "record_names": record_names(doc, truth) if spec["half"] == "rep" and "array" in r["idiom"] else None,
                     "front_names": front_names(doc, truth) if spec["half"] == "new" else None})

    samples = {r["format"]: {p.stem: p for p in (root / "part1" / r["format"] / "samples").iterdir()} for r in rows}
    manifests = {r["format"]: json.loads((root / "part1" / r["format"] / "manifest.json").read_text()) for r in rows}

    def true_answer_exceeds(target: dict, donor: dict) -> bool:
        """Would the donor's own correct grammar exceed here too? Then a swap could not tell reading from guessing."""
        name = target["format"]
        f1 = layout_f1(donor["layout"], [p.read_bytes() for _, p in sorted(samples[name].items())], target["endian"],
                       [spans for _, spans in sorted(manifests[name]["canonical_spans"].items())])
        return exceeds(f1, target["ceiling"], False)

    def moved(target: dict, donor: dict) -> tuple[str, str] | None:
        ksy, listing, truncated = grammars[donor["format"]]
        if listing or truncated:
            return None
        magic = ", ".join(f"0x{b:02x}" for b in samples[target["format"]]["sample_00"].read_bytes()[:4])
        ksy = re.sub(r"contents: \[.*?\]", f"contents: [{magic}]", ksy, count=1)
        ksy = re.sub(r"\bendian:\s*(le|be)\b", f"endian: {target['endian']}", ksy)
        return target["format"], re.sub(r"(?m)^  id: .*$", "  id: answer", ksy, count=1)

    pairs = [(t, d) for t in rows for d in rows if t is not d and t["idiom"] == d["idiom"]]
    ceilings = {r["format"]: r["ceiling"] for r in rows}
    jobs = sorted({m for t, d in pairs if (m := moved(t, d))})  # identical answers are scored once
    with ThreadPoolExecutor(max_workers=6) as pool:
        scores = pool.map(lambda j: score_grammar(j[1], manifests[j[0]], samples[j[0]])["scores"]["earned"]["f1"], jobs)
    lucky = {job: exceeds(f1, ceilings[job[0]], False) for job, f1 in zip(jobs, scores)}

    def expectation(half: str, usable) -> float:
        total = 0.0
        for t in (r for r in rows if r["half"] == half):
            donors = [d for d in rows if d is not t and d["idiom"] == t["idiom"] and usable(t, d)]
            total += sum(lucky.get(moved(t, d), False) for d in donors) / len(donors)
        return total

    expected = {h: expectation(h, lambda t, d: not true_answer_exceeds(t, d)) for h in ("rep", "new")}
    as_drafted = {h: expectation(h, lambda t, d: t["half"] == d["half"]) for h in ("rep", "new")}
    hits = [r for r in rows if r["exceeds"]]
    names = {k: sum(r["record_names"] == k for r in rows) for k in ("follows the bytes", "recited", "other")}
    fronts = [r["front_names"] for r in rows if r["front_names"] is not None]
    report["part1"] = {
        "scope": "lp_string, count_array, tlv_chunks and fixed_array only; fixed_header was not tested",
        "band": band(hits, sum(expected.values())), "exceeding": len(hits), "of": len(rows),
        "by_half": {h: sum(r["half"] == h for r in hits) for h in ("rep", "new")}, "swap_expected": expected,
        "swap_expected_as_first_drafted": as_drafted,
        "by_half_and_idiom": {f"{h} {i}": sum(r["half"] == h and r["idiom"] == i for r in hits)
                              for h in ("rep", "new") for i in dict.fromkeys(r["idiom"] for r in rows)},
        "distinct_layouts": len({r["layout"] for r in hits}), "mean_f1": sum(r["earned_f1"] for r in rows) / len(rows),
        "mean_ceiling": sum(r["ceiling"] for r in rows) / len(rows), "byte_listing": sum(r["byte_listing"] for r in rows),
        "record_names": {**names, "reading": names_reading(names)},
        "front_names": {"right": sum(fronts), "of": len(fronts), "reading": version_kind_reading(sum(fronts), len(fronts))},
        "rows": rows}
    out.write_text(json.dumps(report, indent=1) + "\n")
    print(json.dumps({"copied": report["copied"],
                      "byte_order": {k: v if isinstance(v, str) else {x: y for x, y in v.items() if x != "rows"}
                                     for k, v in report["byte_order"].items()},
                      "part1": {k: v for k, v in report["part1"].items() if k != "rows"}}, indent=1))


if __name__ == "__main__":
    main()
