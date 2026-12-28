"""Read the extension's answers by the rules in results/extension_rules.md.

Usage: extension_report.py [replay folder]   (Linux only, after scripts/replay.py). Writes extension.json there."""

import json
import re
import statistics
import sys
import tempfile
from pathlib import Path
from random import Random

sys.path.insert(0, str(Path(__file__).resolve().parent))
import coldread
from coldread.extension import RUNS
from coldread.schema import structure_form
from coldread.wide import group, structures, write_training
from replay import BOOTSTRAP, RESULTS, paired

GROUPS = ("trained layout", "new width", "new order", "new order and width", "reserved combination")
M = "corrected"
EPS = 1e-9


def mean(values) -> float | None:
    values = list(values)
    return sum(values) / len(values) if values else None


def cell_group(format_id: str) -> str:
    _, order, width, _ = format_id.split("_")
    return group(order, int(width))


def difference(left: list[dict], right: list[dict]) -> dict:
    """Unpaired difference in means, resampling layouts within each side."""
    rng, sides = Random(coldread.SEED), []
    for rows in (left, right):
        by: dict = {}
        for r in rows:
            by.setdefault(r["layout"], []).append(r[M])
        sides.append(list(by.values()))
    draw = lambda groups: (lambda d: sum(map(sum, d)) / sum(map(len, d)))(rng.choices(groups, k=len(groups)))
    means = sorted(draw(sides[0]) - draw(sides[1]) for _ in range(BOOTSTRAP))
    return {"difference": mean(r[M] for r in left) - mean(r[M] for r in right), "low": means[int(0.025 * BOOTSTRAP)],
            "high": means[int(0.975 * BOOTSTRAP) - 1], "layouts": [len(s) for s in sides]}


def order_width_reading(width: float, order: float, low: float) -> str:
    return "confirmed" if width >= 0.80 - EPS and order <= 0.60 + EPS and low > 0 else "not confirmed"


def byte_order_reading(cue: int, nocue: dict[str, int]) -> str:
    if sum(nocue.values()) >= 27 and min(nocue.values()) >= 12:
        return "read from the file size"
    return "a cue" if sum(nocue.values()) < 27 and cue >= 36 else "unresolved"


def helps(differences: list[float]) -> str:
    if len(differences) < 3:
        return "not readable: fewer than 3 seeds"
    return "helps" if mean(differences) >= 0.20 - EPS and min(differences) > 0 else "not shown to help"


def by_cell(rows: list[dict]) -> dict:
    """Exploratory, added after the 7B answers were seen. `srm` cuts the bytes exactly where the trained order `mrs` does, so
    reciting the trained order scores 1.0 on it. Half of "new order and width" and of "reserved combination" is `srm`."""
    cells: dict = {}
    for r in rows:
        _, order, width, _ = r["format"].split("_")
        cells.setdefault(f"{order} width {width}", []).append(r[M])
    return {c: mean(v) for c, v in sorted(cells.items())}


def recited(answers: dict) -> dict:
    """Exploratory: array answers whose record fields are named in the trained order, whatever the bytes say."""
    out: dict = {}
    for (arm, name, _), a in answers.items():
        if name == "factorial" and not arm.startswith("script"):
            c = out.setdefault(arm, {"trained_order": 0, "of": 0})
            c["of"] += 1
            fields = re.findall(r"id:\s*(\w+)", a["ksy"].split("types:")[-1])
            c["trained_order"] += fields[:3] == ["marker", "reading", "status"]
    return out


def part_a(rows: list[dict], answers: dict) -> dict:
    root = Path(tempfile.mkdtemp())
    write_training(root / "t", "base")
    shown = {f.name: structure_form((f / "spec.ksy").read_text()) for f in (root / "t").iterdir()}
    copies = {}
    for (arm, name, _), a in answers.items():
        if a["examples"]:
            c = copies.setdefault(f"{name} {arm}", {"copied": 0, "of": 0})
            c["of"] += 1
            right = next(r["schema"] for r in rows if (r["arm"], r["set"], r["format"]) == (arm, name, a["format"]))
            c["copied"] += not right and structure_form(a["ksy"]) in [shown[e] for e in a["examples"]]
    pairs = (("lora", "prompt"), ("prompt_random", "prompt"), ("prompt_retrieved", "prompt"), ("prompt_retrieved", "prompt_random"),
             ("lora_retrieved", "lora"), ("lora", "prompt_retrieved"), ("lora", "script"), ("lora", "script_generic"))
    found = [p for n in ("varied", "wide", "real") for a, b in pairs if (p := paired(rows, a, b, n))]
    for p in found:
        p["reading"] = "higher" if p["low"] > 0 else "lower" if p["high"] < 0 else "no difference shown"
    return {"pairs": found, "copying": copies}


def part_b(rows: list[dict]) -> dict:
    out = {}
    for arm in ("lora", "script", "script_generic"):
        mine = [r for r in rows if r["set"] == "factorial" and r["arm"] == arm]
        if mine:
            out[arm] = {g: mean(r[M] for r in mine if cell_group(r["format"]) == g) for g in GROUPS}
            out.setdefault("by_cell", {})[arm] = by_cell(mine)
    if "lora" in out:
        mine = [r for r in rows if r["set"] == "factorial" and r["arm"] == "lora"]
        gap = difference(*([r for r in mine if cell_group(r["format"]) == g] for g in ("new width", "new order")))
        out["width_minus_order"] = gap
        out["reading"] = order_width_reading(out["lora"]["new width"], out["lora"]["new order"], gap["low"])
    return out


def part_c(rows: list[dict]) -> dict:
    runs = {}
    for name, model, arm, seed, changes in RUNS:
        mine = [r for r in rows if r["arm"] == f"sweep:{name}"]
        if not mine:
            continue
        cells = [r for r in mine if r["set"] == "factorial"]
        runs[name] = {"model": model, "training": arm, "seed": seed, "changes": changes,
                      "sets": {s: {k: mean(r[k] for r in mine if r["set"] == s and r[k] is not None) for k in ("original", M, "hidden", "schema")}
                               for s in dict.fromkeys(r["set"] for r in mine)},
                      "groups": {g: mean(r[M] for r in cells if cell_group(r["format"]) == g) for g in GROUPS} if cells else None,
                      "by_cell": by_cell(cells) if cells else None,
                      "names": {g: (lambda x: sum(r["roles_right"] for r in x) / max(1, sum(r["roles_of"] for r in x)))(
                          [r for r in cells if cell_group(r["format"]) == g]) for g in GROUPS} if cells else None}
    seeds = {}
    for arm in ("base", "order", "width", "both"):
        mine = [runs[f"{arm}_s{s}"] for s in (1, 2, 3) if f"{arm}_s{s}" in runs]
        if mine:
            stats = lambda values: {"mean": mean(values), "sd": statistics.stdev(values) if len(values) > 1 else None, "min": min(values), "max": max(values)}
            seeds[arm] = {"seeds": len(mine), "sets": {s: stats([m["sets"][s][M] for m in mine]) for s in mine[0]["sets"]},
                          "groups": {g: stats([m["groups"][g] for m in mine]) for g in GROUPS}}
    gaps = lambda arm, g: [runs[f"{arm}_s{s}"]["groups"][g] - runs[f"base_s{s}"]["groups"][g] for s in (1, 2, 3)
                           if f"{arm}_s{s}" in runs and f"base_s{s}" in runs]
    both = seeds.get("both", {"seeds": 0})
    return {"runs": runs, "seeds": seeds, "not_run": [r[0] for r in RUNS if r[0] not in runs],
            "readings": {"varying order": {"gaps": (g := gaps("order", "new order")), "reading": helps(g)},
                         "varying width": {"gaps": (w := gaps("width", "new width")), "reading": helps(w)},
                         "combining": "not readable: fewer than 3 seeds" if both["seeds"] < 3 else
                         "combine" if both["groups"]["reserved combination"]["mean"] >= 0.80 - EPS else "not shown to combine"}}


def payload_use(answers: dict) -> dict:
    """How often an answer sizes the last region from `payload_size`, where the format has one."""
    out = {}
    has = {f: '{id: payload_size,' in ksy for name in ("varied", "wide", "frozen") for f, ksy in TRUTH[name].items()}
    for (arm, _, f), a in answers.items():
        if arm.startswith("sweep:") and has.get(f):
            c = out.setdefault(arm[6:], {"used": 0, "of": 0})
            c["of"] += 1
            c["used"] += bool(re.search(r"\bsize:\s*payload_size\b", a["ksy"]))
    return out


def part_d(answers: dict) -> dict | None:
    said = {f: bool(re.search(rf"\bendian:\s*{f[-2:]}\b", a["ksy"])) for (arm, name, f), a in answers.items() if name == "order"}
    if len(said) < 80:
        return None
    count = {arm: {e: sum(ok for f, ok in said.items() if f.startswith(arm + "_") and f.endswith(e)) for e in ("le", "be")} for arm in ("cue", "nocue")}
    pairs = {arm: sum(said[f"{arm}_{n:02d}_le"] and said[f"{arm}_{n:02d}_be"] for n in range(1, 21)) for arm in ("cue", "nocue")}
    return {**count, "both_orders_right": pairs, "reading": byte_order_reading(sum(count["cue"].values()), count["nocue"])}


TRUTH: dict[str, dict[str, str]] = {}


def main() -> None:
    from coldread.hidden import originals
    from coldread.idioms import to_ksy
    from replay import saved_answers

    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else RESULTS / "replay"
    rows = json.loads((folder / "replay.json").read_text())["rows"]
    for name in ("frozen", "varied"):
        TRUTH[name] = {f: to_ksy(s, f) for f, (s, *_) in originals(name).items()}
    TRUTH["wide"] = {f: to_ksy(s, f) for f, (s, *_) in structures("wide").items()}
    answers = {(a["arm"], a["set"], a["format"]): a for a in saved_answers()}
    report = {"arms": part_a(rows, answers), "order_and_width": part_b(rows), "sweep": part_c(rows), "payload": payload_use(answers),
              "byte_order": part_d(answers), "recited_order": recited(answers)}
    (folder / "extension.json").write_text(json.dumps(report, indent=1) + "\n")
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
