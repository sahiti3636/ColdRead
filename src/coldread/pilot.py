"""The pilot run: 20 formats, two prompt variants, up to three attempts each."""

import json
import re
import time
import traceback
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path

from coldread.idioms import IDIOMS
from coldread.prompts import CANDIDATES, PILOT_PROMPT, PROMPTS, copied
from coldread.render import VARIANTS, build_messages
from coldread.score import ZERO, score_grammar

MAX_ATTEMPTS = 3
MAX_STDERR = 2000
GATE1_F1, GATE1_COMPILE, GATE2_TOKENS = 0.20, 0.50, 8000

REPAIR = """\
That grammar does not compile. The Kaitai Struct compiler reported:

{stderr}

Reply with the complete corrected .ksy grammar in a single ```yaml code block and nothing else."""


@dataclass
class Generation:
    text: str
    prompt_tokens: int
    generated_tokens: int
    truncated: bool
    seconds: float


def extract_ksy(text: str) -> str:
    """The first block tagged as YAML, else the first that looks like a grammar, else the first
    block, else the whole reply. A block may be cut off before its closing fence."""
    blocks = [(tag.lower(), body) for _, tag, body in re.findall(
        r"(```|~~~)[ \t]*((?:yaml|yml|ksy)\b|[\w+-]*(?=[ \t]*\n))(.*?)(?:\1|\Z)", text, re.DOTALL | re.IGNORECASE)]
    tagged = [body for tag, body in blocks if tag in ("yaml", "yml", "ksy")]
    grammars = [body for _, body in blocks if re.search(r"^\s*(meta|seq)\s*:", body, re.MULTILINE)]
    return next(iter(tagged + grammars + [body for _, body in blocks]), text).strip() + "\n"


def attempt(model, messages: list[dict], manifest: dict, samples: dict[str, Path]) -> dict:
    generation = model.generate(messages)
    result = score_grammar(extract_ksy(generation.text), manifest, samples)
    record = {**asdict(generation), **result, "failure_before_truncation": None}
    if generation.truncated:
        # An unfinished answer scores 0, but whether it compiled and parsed is kept as measured, so
        # "writes invalid YAML" stays distinguishable from "ran out of tokens".
        record.update(failure="truncated", failure_before_truncation=result["failure"], scores=ZERO)
    return record


def needs_repair(attempts: list[dict]) -> bool:
    """Only a compiler error earns another try (brief 7.3)."""
    last = attempts[-1]
    return len(attempts) < MAX_ATTEMPTS and not last["compiled"] and last["failure"] != "harness_error"


def crashed() -> dict:
    """Stand-in record for an attempt our own code failed on, so one crash cannot end the run."""
    return {"text": "", "prompt_tokens": None, "generated_tokens": 0, "truncated": False, "seconds": 0.0,
            "compiled": False, "compiler_stderr": "", "parsed_all": False, "failure": "harness_error",
            "samples": {}, "scores": ZERO, "failure_before_truncation": None,
            "traceback": traceback.format_exc()}


def run_pilot(model, formats: Path, out: Path, deadline: float = float("inf"),
              prompt: str = PILOT_PROMPT) -> list[dict]:
    """Every first attempt runs before any repair, so a run cut short still answers Gate 1.

    `out` gets one JSON line per attempt as it finishes. No repair starts after `deadline`,
    given in time.monotonic() seconds.
    """
    if out.exists():
        raise FileExistsError(f"{out} already holds a run")
    runs = []
    for folder in sorted(p for p in formats.iterdir() if p.is_dir()):
        manifest = json.loads((folder / "manifest.json").read_text())
        paths = {p.stem: p for p in sorted((folder / "samples").iterdir())}
        for variant in VARIANTS:
            messages = build_messages([p.read_bytes() for p in paths.values()], variant, PROMPTS[prompt])
            runs.append({"format": folder.name, "idiom": manifest["idiom"], "endian": manifest["endian"],
                         "variant": variant, "prompt": prompt, "attempts": [], "repairs_cut_short": False,
                         "_context": (messages, manifest, paths)})

    def step(run: dict) -> None:
        messages, manifest, paths = run["_context"]
        try:
            record = attempt(model, messages, manifest, paths)
        except Exception:
            record = crashed()
        run["attempts"].append(record)
        key = {k: run[k] for k in ("format", "idiom", "endian", "variant", "prompt")}
        with out.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps({**key, "attempt": len(run["attempts"]), **record}) + "\n")
        print(key["prompt"], key["format"], key["variant"], f"attempt {len(run['attempts'])}:", record["failure"] or "parsed",
              f"earned F1 {record['scores']['earned']['f1']:.3f}", f"{record['seconds']:.0f}s", flush=True)
        if needs_repair(run["attempts"]):
            run["_context"] = (messages + [
                {"role": "assistant", "content": record["text"]},
                {"role": "user", "content": REPAIR.format(stderr=record["compiler_stderr"][:MAX_STDERR])},
            ], manifest, paths)

    for run in runs:
        step(run)
    for run in runs:
        while needs_repair(run["attempts"]):
            if time.monotonic() > deadline:
                run["repairs_cut_short"] = True
                break
            step(run)
        del run["_context"]
    return runs


def _summary(attempts: list[dict]) -> dict:
    n = len(attempts)
    means = {kind: {m: sum(a["scores"][kind][m] for a in attempts) / n for m in ("precision", "recall", "f1")}
             for kind in ("earned", "all")}
    return {"n": n, **means, "compilation_rate": sum(a["compiled"] for a in attempts) / n,
            "truncation_rate": sum(a["truncated"] for a in attempts) / n,
            "truncated_but_compiled": sum(a["truncated"] and a["compiled"] for a in attempts),
            "multi_file_parse_rate": sum(a["parsed_all"] for a in attempts) / n,
            "failures": dict(Counter(a["failure"] or "none" for a in attempts))}


def summarise(runs: list[dict]) -> dict:
    """Aggregate and per-idiom results for both variants, plus the two gate measurements."""
    # Harness errors score 0 but are our fault, not the model's: any at all makes the run suspect.
    report: dict = {"variants": {}, "harness_errors": sum(a["failure"] == "harness_error"
                                                          for r in runs for a in r["attempts"])}
    for variant in VARIANTS:
        chosen = [r for r in runs if r["variant"] == variant]
        tokens = sorted(r["attempts"][0]["prompt_tokens"] for r in chosen
                        if r["attempts"][0]["prompt_tokens"] is not None) or [0]
        report["variants"][variant] = {
            "pass@1": _summary([r["attempts"][0] for r in chosen]),
            "pass@3": _summary([r["attempts"][-1] for r in chosen]),
            "by_idiom": {i: {"pass@1": _summary([r["attempts"][0] for r in chosen if r["idiom"] == i]),
                             "pass@3": _summary([r["attempts"][-1] for r in chosen if r["idiom"] == i])}
                         for i in IDIOMS if any(r["idiom"] == i for r in chosen)},
            "prompt_tokens": {"min": tokens[0], "p95": tokens[-(-95 * len(tokens) // 100) - 1], "max": tokens[-1]},
            "repairs_cut_short": sum(r["repairs_cut_short"] for r in chosen),
        }
    best = max(VARIANTS, key=lambda v: report["variants"][v]["pass@1"]["earned"]["f1"])
    first = report["variants"][best]["pass@1"]
    p95 = {v: report["variants"][v]["prompt_tokens"]["p95"] for v in VARIANTS}
    report["gate1"] = {"better_variant": best, "earned_f1": first["earned"]["f1"],
                       "compilation_rate": first["compilation_rate"],
                       "passed": first["earned"]["f1"] >= GATE1_F1 and first["compilation_rate"] >= GATE1_COMPILE}
    report["gate2"] = {"p95_prompt_tokens": p95, "passed": {v: p95[v] <= GATE2_TOKENS for v in VARIANTS}}
    return report


def develop(model, formats: Path, out: Path) -> dict:
    """Compare the candidate prompts on development formats: first attempts only, no repairs."""
    table = {}
    for prompt in CANDIDATES:
        runs = run_pilot(model, formats, out / f"dev_{prompt}.jsonl", deadline=float("-inf"), prompt=prompt)
        summary = summarise(runs)
        table[prompt] = {"harness_errors": summary["harness_errors"], "variants": {}}
        for variant, v in summary["variants"].items():
            texts = [extract_ksy(r["attempts"][0]["text"]) for r in runs if r["variant"] == variant]
            table[prompt]["variants"][variant] = {
                **v["pass@1"], "copied_from_prompt": sum(map(copied, texts)), "prompt_tokens": v["prompt_tokens"]}
        (out / "dev_summary.json").write_text(json.dumps(table, indent=1) + "\n")
    return table
