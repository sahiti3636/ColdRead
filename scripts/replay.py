"""Replay every saved answer and rebuild the comparison tables. No GPU, no model, no network.

Usage: replay.py [--only frozen,varied,...] [--out results/replay]   (Linux only; run it in the project's Docker image)

For each answer it measures, all from the saved text:
  original   earned boundary F1 on the eight files the prompt showed, original key (the published number)
  corrected  the same with the 7 known key errors fixed
  hidden     the same grammar on eight new files of the same format, never shown to anyone
  schema     is it the true grammar? Names and spelling are ignored, what lengths and counts refer to is not
  references, arrays, roles   scored separately, because boundary F1 cannot see them
"""

import argparse
import hashlib
import json
import os
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from random import Random

import coldread
from coldread.compile import ksc_version
from coldread.generate import generate_all, tree_hash
from coldread.hidden import canonical, correct_key, fresh_samples, originals
from coldread.pilot import grammar_of, lists_bytes
from coldread.prompts import PILOT_PROMPT
from coldread.recombine import layout_f1, training_layouts
from coldread.schema import structure_form
from coldread.score import score_spans
from coldread.structure import parse_files, score_file
from coldread.wide import fill_wide, layout_key, order_structures, structures

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
os.environ.setdefault("JAVA_OPTS", "-XX:TieredStopAtLevel=1 -XX:+UseSerialGC")  # the compiler's startup is most of the run time
BOOTSTRAP = 10_000
MEASURES = ("original", "corrected", "hidden", "schema", "references", "arrays")


# --- the formats, with fresh files -------------------------------------------------------------

def build(name: str) -> dict[str, dict]:
    if name == "real":
        key = json.loads((RESULTS / "real_reference.json").read_text())["formats"]
        return {f: {"set": name, "family": "real", "endian": None, "layout": f, "truth": None,
                    "shown": {p.stem: p.read_bytes() for p in sorted((ROOT / "benchmarks/real" / f / "samples").iterdir())},
                    "key": k["canonical_spans"]} for f, k in key.items()}
    from coldread.generate import _manifest
    from coldread.idioms import to_ksy

    made = (originals(name) if name in ("frozen", "varied", "part1") else order_structures() if name == "order" else structures(name))
    out = {}
    for f, (s, shown, analysis) in made.items():
        manifest = _manifest(f, s, shown, analysis)
        fixed, changed = correct_key(manifest)
        data = {f"sample_{i:02d}": b"".join(d for _, d in p) for i, p in enumerate(shown)}
        ksy = to_ksy(s, f)
        row = {"set": name, "family": s.idiom, "endian": s.endian, "layout": layout_key(ksy), "truth": ksy, "shown": data,
               "key": manifest["canonical_spans"], "corrected": fixed["canonical_spans"], "key_changes": changed,
               "names": {n: {tuple(x): d["id"] for d in manifest["fields"] for x in d["spans"][n]} for n in data}}
        if name != "order":  # its file sizes are the experiment, so new files would be another experiment
            fresh = fresh_samples(s, shown, f"hidden:{f}", (lambda rng, st: fill_wide(rng, st)) if name == "wide" else None)
            verdicts = {**analysis, "boundaries": {**analysis["boundaries"],
                                                   **{tuple(c): "later_repeats" for c in changed}}}
            row["hidden"] = {f"hidden_{i:02d}": b"".join(d for _, d in p) for i, p in enumerate(fresh)}
            row["hidden_key"] = dict(zip(row["hidden"], canonical(s, fresh, verdicts)))
        out[f] = row
    return out


def check_hashes() -> None:
    """The formats rebuilt here must be the committed ones, byte for byte."""
    from coldread.recombine import generate_set
    from coldread.wide import write_set

    root = Path(tempfile.mkdtemp())
    generate_all(root / "frozen")
    generate_all(root / "varied", coldread.VARIED_SEED, 4, coldread.VARIED_PREFIX, True)
    generate_set(root / "part1", "part1", coldread.RECOMBINATION_SEEDS["part1"], coldread.RECOMBINATION_DRAWS)
    want = {"frozen": coldread.FORMATS_SHA256, "varied": coldread.VARIED_FORMATS_SHA256, "part1": coldread.RECOMBINATION_SHA256["part1"]}
    for name in ("wide", "factorial", "order"):
        write_set(root / name, name)
        want[name] = coldread.EXTENSION_SHA256[name]
    found = {n: tree_hash(root / n) for n in want}
    assert found == want, f"rebuilt formats differ: {found}"


# --- the answers -------------------------------------------------------------------------------

def saved_answers() -> list[dict]:
    """Every saved first answer as {arm, set, format, ksy, truncated, recorded}. Missing files are simply not there yet."""
    out = []

    def runs(path: str, arm: str, name: str, variant: str = "xxd") -> None:
        for r in map(json.loads, (RESULTS / path).open()):
            if r["attempt"] == 1 and r["variant"] == variant:
                out.append({"arm": arm, "set": name, "format": r["format"], "ksy": grammar_of(r["text"], r["prompt"]),
                            "truncated": r["truncated"], "recorded": r["scores"]["earned"]["f1"], "examples": []})

    runs("kaggle_v6/pilot_runs.jsonl", "prompt", "frozen")
    runs("kaggle_v10/lora_frozen_runs.jsonl", "lora", "frozen")
    runs("kaggle_v10/lora_varied_runs.jsonl", "lora", "varied")
    runs("kaggle_recombination_v1/recombination_part1_runs.jsonl", "lora", "part1")
    for path, arm in (("differ_results.json", "script"), ("differ_generic_results.json", "script_generic"),
                      ("extension_scripts.json", None)):
        if not (RESULTS / path).exists():
            continue
        for name, block in json.loads((RESULTS / path).read_text())["sets"].items():
            for r in block["rows"]:
                out.append({"arm": arm or r["arm"], "set": name, "format": r["format"], "ksy": r["ksy"], "truncated": False,
                            "recorded": r["earned_f1"] if arm else None, "examples": []})
    for path in sorted(RESULTS.glob("kaggle_arms*/arms_answers.jsonl")) + sorted(RESULTS.glob("kaggle_sweep*/sweep/sweep_answers.jsonl")):
        for r in map(json.loads, path.open()):
            out.append({"arm": r["arm"] if "arms" in path.name else "sweep:" + r["arm"], "set": r["set"], "format": r["format"],
                        "ksy": grammar_of(r["text"], PILOT_PROMPT), "truncated": r["truncated"], "recorded": None, "examples": r["examples"]})
    keys = [(a["arm"], a["set"], a["format"]) for a in out]
    assert len(keys) == len(set(keys)), "an answer was saved twice"
    return out




def parse_truth(spec: dict) -> dict | None:
    if spec["truth"] is None:
        return None
    with tempfile.TemporaryDirectory() as tmp:
        paths = {}
        for name, data in spec["shown"].items():
            paths[name] = Path(tmp) / f"{name}.bin"
            paths[name].write_bytes(data)
        return parse_files(spec["truth"], paths)[1]


def measure(job: tuple[dict, dict, dict | None]) -> dict:
    answer, spec, truth = job
    ksy = answer["ksy"]
    listing = bool(ksy) and lists_bytes(ksy)
    row = {"arm": answer["arm"], "set": answer["set"], "format": answer["format"], "family": spec["family"], "layout": spec["layout"],
           "endian_right": None, "byte_listing": listing, "truncated": answer["truncated"], "compiled": False,
           "parsed_all": False, "original": 0.0, "corrected": 0.0, "hidden": 0.0 if "hidden" in spec else None, "schema": 0.0,
           "references": 0.0, "arrays": 0.0, "roles_right": 0, "roles_of": 0, "recorded": answer["recorded"]}
    if spec["endian"]:
        import re

        said = re.search(r"\bendian:\s*(le|be)\b", ksy)
        row["endian_right"] = bool(said) and said.group(1) == spec["endian"]
    if spec["truth"] is None:
        for k in ("schema", "references", "arrays"):
            row[k] = None
    with tempfile.TemporaryDirectory() as tmp:
        files = {**spec["shown"], **spec.get("hidden", {})}
        paths = {}
        for name, data in files.items():
            paths[name] = Path(tmp) / f"{name}.bin"
            paths[name].write_bytes(data)
        if spec["truth"] is not None:
            row["has_references"], row["has_arrays"] = (score_file(spec["truth"], spec["truth"], truth["sample_00"], truth["sample_00"],
                                                                   spec["key"]["sample_00"], {})[k] is not None for k in ("references", "arrays"))
            row["references"] = 0.0 if row["has_references"] else None
            row["arrays"] = 0.0 if row["has_arrays"] else None
        if not ksy.strip() or answer["truncated"]:
            return row
        row["compiled"], parsed = parse_files(ksy, paths)
    mean = lambda values: sum(values) / len(values)
    if row["compiled"] and all(parsed[n] is not None for n in spec["shown"]):
        row["parsed_all"] = True
        f1 = lambda key, name: score_spans(key[name], [tuple(x) for x in parsed[name]["leaves"]])["earned"]["f1"]
        raw = mean([f1(spec["key"], n) for n in spec["shown"]])
        row["raw"] = raw
        if not listing:  # a byte listing earns nothing on any measure
            row["original"] = raw
            row["corrected"] = mean([f1(spec.get("corrected", spec["key"]), n) for n in spec["shown"]])
            if "hidden" in spec and all(parsed[n] is not None for n in spec["hidden"]):
                row["hidden"] = mean([f1(spec["hidden_key"], n) for n in spec["hidden"]])
            if spec["truth"] is not None:
                row["schema"] = float(structure_form(ksy) == structure_form(spec["truth"]))
                parts = [score_file(ksy, spec["truth"], parsed[n], truth[n], spec["key"][n], spec["names"][n]) for n in spec["shown"]]
                for k in ("references", "arrays"):
                    if row[k] is not None:
                        row[k] = mean([p[k] or 0.0 for p in parts])
                row["roles_right"], row["roles_of"] = (sum(p[k] for p in parts) for k in ("roles_right", "roles_of"))
    return row


# --- what a memoriser could earn, under both selection rules -------------------------------------

def _best(job: tuple[list[str], list[bytes], str, list]) -> list[float]:
    layouts, samples, endian, key = job
    return [layout_f1(text, samples, endian, key) for text in layouts]


def ceilings(formats: dict[str, dict], pool) -> dict[str, dict]:
    root = Path(tempfile.mkdtemp())
    generate_all(root, coldread.TRAIN_SEED, coldread.TRAIN_PER_IDIOM, coldread.TRAIN_PREFIX)
    layouts, out = training_layouts(root), {}
    for name in dict.fromkeys(f["set"] for f in formats.values()):
        mine = {f: s for f, s in formats.items() if s["set"] == name and s["truth"]}
        if not mine or name == "order":
            continue
        for which in ("key", "corrected"):
            if which == "corrected" and not any(s["key_changes"] for s in mine.values()):
                out[name]["corrected key"] = out[name]["original key"]
                continue
            jobs = [(layouts, list(s["shown"].values()), s["endian"], list(s[which].values())) for s in mine.values()]
            table = dict(zip(mine, pool.map(_best, jobs)))
            families: dict = {}
            for f, s in mine.items():
                families.setdefault(s["family"], []).append(f)
            per_family = sum(max(sum(table[f][i] for f in group) for i in range(len(layouts))) for group in families.values()) / len(mine)
            out.setdefault(name, {})["original key" if which == "key" else "corrected key"] = {
                "one_layout_per_family": per_family, "best_layout_per_format": sum(map(max, table.values())) / len(mine)}
    return out


# --- paired differences ------------------------------------------------------------------------

def paired(rows: list[dict], a: str, b: str, name: str, measure_name: str = "corrected") -> dict | None:
    """Mean of (a minus b) with a 95% interval from resampling whole layouts, so repeats of one layout count once."""
    pick = lambda arm: {r["format"]: r for r in rows if r["arm"] == arm and r["set"] == name}
    left, right = pick(a), pick(b)
    if not left or left.keys() != right.keys():
        return None
    layouts: dict = {}
    for f in sorted(left):
        layouts.setdefault(left[f]["layout"], []).append(left[f][measure_name] - right[f][measure_name])
    groups, rng = list(layouts.values()), Random(coldread.SEED)
    means = []
    for _ in range(BOOTSTRAP):
        drawn = rng.choices(groups, k=len(groups))
        means.append(sum(map(sum, drawn)) / sum(map(len, drawn)))
    means.sort()
    flat = [x for g in groups for x in g]
    return {"a": a, "b": b, "set": name, "measure": measure_name, "difference": sum(flat) / len(flat), "low": means[int(0.025 * BOOTSTRAP)],
            "high": means[int(0.975 * BOOTSTRAP) - 1], "formats": len(flat), "layouts": len(groups)}


def average(rows: list[dict], key: str) -> float | None:
    values = [r[key] for r in rows if r.get(key) is not None]
    return sum(values) / len(values) if values else None


def table(rows: list[dict]) -> list[dict]:
    out = []
    for name in dict.fromkeys(r["set"] for r in rows):
        for arm in dict.fromkeys(r["arm"] for r in rows if r["set"] == name):
            mine = [r for r in rows if r["set"] == name and r["arm"] == arm]
            named = sum(r["roles_of"] for r in mine)
            out.append({"set": name, "arm": arm, "formats": len(mine), "layouts": len({r["layout"] for r in mine}),
                        **{m: average(mine, m) for m in MEASURES}, "roles": sum(r["roles_right"] for r in mine) / named if named else None,
                        "compiled": sum(r["compiled"] for r in mine), "parsed_all": sum(r["parsed_all"] for r in mine),
                        "byte_listing": sum(r["byte_listing"] for r in mine), "truncated": sum(r["truncated"] for r in mine),
                        "endian_right": sum(bool(r["endian_right"]) for r in mine) if mine[0]["endian_right"] is not None else None,
                        "by_family": {f: average([r for r in mine if r["family"] == f], "corrected") for f in dict.fromkeys(r["family"] for r in mine)}})
    return out


def cell(value) -> str:
    return "–" if value is None else f"{value:.3f}" if isinstance(value, float) else str(value)


def markdown(report: dict) -> str:
    lines = ["# Replay of every saved answer", "", "Generated by `scripts/replay.py`. Do not edit.", "",
             "Mean per format, byte listings set to 0. *Original* is the published key, *corrected* fixes its 7 known errors, *hidden* is eight files nobody was shown.", ""]
    for name in dict.fromkeys(t["set"] for t in report["table"]):
        lines += [f"## {name}", "", "| Arm | Formats / layouts | Original | Corrected | Hidden files | Exact schema | References | Arrays | Names |",
                  "|---|---|---|---|---|---|---|---|---|"]
        for t in (t for t in report["table"] if t["set"] == name):
            names = t["roles"] if not t["arm"].startswith("script") else None  # the scripts invent their own names
            lines.append(f"| {t['arm']} | {t['formats']} / {t['layouts']} | " + " | ".join(cell(t[m]) for m in MEASURES) + f" | {cell(names)} |")
        for key, both in report["ceilings"].get(name, {}).items():
            lines += ["", f"Memorization ceiling, {key}: {both['one_layout_per_family']:.3f} reciting one layout per family, "
                      f"{both['best_layout_per_format']:.3f} picking the best layout for each format."]
        lines.append("")
    lines += ["## Paired differences", "", "95% intervals from resampling distinct layouts. Corrected key.", "",
              "| Set | Comparison | Difference | 95% interval | Layouts |", "|---|---|---|---|---|"]
    lines += [f"| {p['set']} | {p['a']} − {p['b']} | {p['difference']:+.3f} | {p['low']:+.3f} to {p['high']:+.3f} | {p['layouts']} |"
              for p in report["paired"]]
    return "\n".join(lines) + "\n"


PAIRS = (("lora", "prompt"), ("lora", "script"), ("lora", "script_generic"), ("prompt_random", "prompt"), ("prompt_retrieved", "prompt"),
         ("prompt_retrieved", "prompt_random"), ("lora_retrieved", "lora"), ("lora", "prompt_retrieved"), ("prompt_retrieved", "script_generic"))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--only")
    parser.add_argument("--out", default=str(RESULTS / "replay"))
    parser.add_argument("--jobs", type=int, default=8)
    options = parser.parse_args()
    check_hashes()
    answers = saved_answers()
    names = options.only.split(",") if options.only else list(dict.fromkeys(a["set"] for a in answers))
    answers = [a for a in answers if a["set"] in names]
    formats = {f: s for name in names for f, s in build(name).items()}
    truth = [{"arm": "truth", "set": s["set"], "format": f, "ksy": s["truth"], "truncated": False, "recorded": 1.0, "examples": []}
             for f, s in formats.items() if s["truth"]]
    with ProcessPoolExecutor(max_workers=options.jobs) as pool:
        parsed = dict(zip(formats, pool.map(parse_truth, formats.values(), chunksize=4)))
        # Identical answers to the same format are measured once; many trained models repeat each other.
        same = lambda a: (a["format"], a["ksy"], a["truncated"])
        unique = {same(a): a for a in truth + answers}
        measured = dict(zip(unique, pool.map(measure, [(a, formats[a["format"]], parsed[a["format"]]) for a in unique.values()], chunksize=4)))
        rows = [{**measured[same(a)], "arm": a["arm"], "recorded": a["recorded"]} for a in truth + answers]
        limits = ceilings(formats, pool)
    checks, rows = rows[:len(truth)], rows[len(truth):]
    for r in checks:  # the true grammar must be perfect on every measure, on shown and hidden files alike
        bad = [m for m in MEASURES if r[m] is not None and abs(r[m] - 1) > 1e-9]
        assert not bad and r["roles_right"] == r["roles_of"], (r["format"], bad)
    for r, a in zip(rows, answers):
        if a["recorded"] is not None:
            assert abs(r["original"] - (0.0 if r["byte_listing"] else a["recorded"])) < 1e-9, f"{a['arm']} {a['format']}: {r['original']} was {a['recorded']}"
        r["examples"] = a["examples"]
    report = {"python": sys.version, "ksc": ksc_version(), "answers": len(rows), "recorded_scores_reproduced": sum(a["recorded"] is not None for a in answers),
              "answers_sha256": hashlib.sha256(json.dumps([a["ksy"] for a in answers]).encode()).hexdigest(),
              "table": table(rows), "ceilings": limits,
              "paired": [p for name in names for a, b in PAIRS if (p := paired(rows, a, b, name))],
              "key_changes": {f: s["key_changes"] for f, s in formats.items() if s.get("key_changes")}, "rows": rows}
    out = Path(options.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "replay.json").write_text(json.dumps(report, indent=1) + "\n")
    (out / "tables.md").write_text(markdown(report))
    print(markdown(report))
    print(f"{len(rows)} answers replayed; {report['recorded_scores_reproduced']} recorded scores reproduced exactly")


if __name__ == "__main__":
    main()
