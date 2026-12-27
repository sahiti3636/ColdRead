"""The extension's GPU work: comparison arms on the 7B model, and a training sweep on two small ones.

Answers are only written down here. They are scored later, in Docker, by scripts/replay.py.
"""

import gc
import hashlib
import json
import os
import subprocess
import sys
import time
import traceback
from pathlib import Path

import coldread
from coldread.train_data import folders, sample_bytes

SMALL = {
    "qwen1.5b": ("Qwen/Qwen2.5-Coder-1.5B-Instruct", "2e1fd397ee46e1388853d2af2c993145b0f1098a"),
    "granite2b": ("ibm-granite/granite-3.3-2b-instruct", "707f574c62054322f6b5b04b6d075f0a8f05e0f0"),
}
STEPS = 1200  # every run in a comparison takes this many, except the two that vary training length

# (name, model, training design, seed, changes), most important first: a run cut short loses the end of this list.
RUNS = [(f"{arm}_s{seed}", "qwen1.5b", arm, seed, {}) for seed in (1, 2, 3) for arm in ("base", "order", "width", "both")]
RUNS[4:4] = [("granite_base_s1", "granite2b", "base", 1, {}), ("payload_s1", "qwen1.5b", "payload", 1, {})]
RUNS[6:6] = [("qwen_untrained", "qwen1.5b", None, 0, {}), ("granite_untrained", "granite2b", None, 0, {})]
RUNS += [("rank4_s1", "qwen1.5b", "base", 1, {"rank": 4, "alpha": 8}), ("rank64_s1", "qwen1.5b", "base", 1, {"rank": 64, "alpha": 128}),
         ("data150_s1", "qwen1.5b", "base", 1, {"examples": 150}), ("data300_s1", "qwen1.5b", "base", 1, {"examples": 300}),
         ("steps600_s1", "qwen1.5b", "base", 1, {"steps": 600}), ("steps2400_s1", "qwen1.5b", "base", 1, {"steps": 2400})]
SWEEP_SETS = ("varied", "factorial", "frozen", "wide")


def write_formats(root: Path) -> dict[str, str]:
    """Every set the answers are for, checked against the committed hashes."""
    from coldread.generate import generate_all, tree_hash
    from coldread.wide import SETS, write_set, write_training

    generate_all(root / "frozen")
    generate_all(root / "varied", coldread.VARIED_SEED, 4, coldread.VARIED_PREFIX, True)
    for name in SETS:
        write_set(root / name, name)
    for arm in ("base", "order", "width", "both", "payload"):
        write_training(root / f"train_{arm}", arm)
    found = {p.name: tree_hash(p) for p in sorted(root.iterdir())}
    if found != coldread.EXTENSION_SHA256:
        raise RuntimeError(f"formats differ from the committed ones: {found}")
    return found


def write_row(out: Path, row: dict) -> None:
    with out.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(row) + "\n")


def done(out: Path) -> set[tuple]:
    return {(r["arm"], r["set"], r["format"]) for r in map(json.loads, out.open())} if out.exists() else set()


# --- comparison arms, 7B ----------------------------------------------------------------------

def arms(model, tuned, root: Path, out: Path, deadline: float) -> dict:
    """`model` answers with the adapter switched off, `tuned` with it on. Both are `(messages) -> Generation`."""
    from coldread.fewshot import family_hits, messages, plan
    from coldread.wide import layout_key

    real = Path(root / "real")
    tests = {name: root / name for name in ("varied", "wide", "real")}
    excluded = {layout_key((f / "spec.ksy").read_text()) for n in ("varied", "wide") for f in folders(root / n)}
    plans = {n: plan(p, root / "train_base", excluded, layout_key) for n, p in tests.items()}
    info = {"right_family": {n: family_hits(plans[n], root / "train_base", tests[n]) for n in ("varied", "wide")}}
    jobs = [("lora", "factorial", f.name, sample_bytes(f), []) for f in folders(root / "factorial")]
    jobs += [("lora", "order", f.name, sample_bytes(f), []) for f in folders(root / "order")]
    kinds = (("lora", "none"), ("prompt", "none"), ("prompt_retrieved", "retrieved"), ("prompt_random", "random"),
             ("lora_retrieved", "retrieved"))
    for name in tests:  # set by set, so a run cut short leaves complete comparisons
        for i, row in enumerate(plans[name]):
            jobs += [(arm, name, row["format"], row["samples"], row[shown]) for arm, shown in kinds
                     if not (arm == "lora" and name == "varied")]  # version 10 already answered those
    finished, late, failed = done(out), 0, 0
    for arm, name, format_id, samples, examples in jobs:
        if (arm, name, format_id) in finished:
            continue
        if time.monotonic() > deadline:
            late += 1
            continue
        try:
            generation = (tuned if arm.startswith("lora") else model)(messages(samples, examples))
        except Exception:  # our failure, not the model's: recorded apart, so the comparison shows a gap instead of a zero
            write_row(out.with_name("arms_errors.jsonl"), {"arm": arm, "set": name, "format": format_id, "error": traceback.format_exc()})
            failed += 1
            continue
        write_row(out, {"arm": arm, "set": name, "format": format_id, "examples": [e["format"] for e in examples], **vars(generation)})
        print(arm, name, format_id, generation.prompt_tokens, generation.generated_tokens, f"{generation.seconds:.0f}s", flush=True)
    assert real.exists()
    return {**info, "planned": len(jobs), "not_reached": late, "failed": failed}


# --- training sweep, one small model per GPU ---------------------------------------------------

class Small:
    """A small model on one GPU, with the same generation settings as coldread.model.Model."""

    def __init__(self, folder: Path, device: str = "cuda"):
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer
        from transformers.integrations import sdpa_attention

        sdpa_attention.use_gqa_in_sdpa = lambda *args, **kwargs: False
        self.device = device
        self.tokenizer = AutoTokenizer.from_pretrained(folder)
        self.model = AutoModelForCausalLM.from_pretrained(folder, dtype=torch.float16 if device == "cuda" else torch.float32,
                                                          attn_implementation="sdpa").to(device)

    def generate(self, messages: list[dict]):
        import torch

        from coldread.pilot import Generation
        from coldread.train import _kernel

        text = self.tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        ids = self.tokenizer(text, return_tensors="pt", add_special_tokens=False).to(self.device)
        n, start = ids["input_ids"].shape[1], time.monotonic()
        with torch.inference_mode(), _kernel(self.device):
            out = self.model.generate(**ids, max_new_tokens=coldread.MAX_NEW_TOKENS, do_sample=False, temperature=None, top_p=None,
                                      top_k=None, repetition_penalty=1.0)[0, n:]
        stop = self.model.generation_config.eos_token_id
        stop = set(stop if isinstance(stop, list) else [stop])
        return Generation(self.tokenizer.decode(out, skip_special_tokens=True), n, len(out),
                          bool(len(out)) and int(out[-1]) not in stop, time.monotonic() - start)


def order_of(examples: list[dict], seed: int, count: int | None, steps: int) -> list[dict]:
    """`steps` examples: whole passes over the first `count` per family, each pass in its own order."""
    from random import Random

    if count:
        per, kept = count // 5, {}
        examples = [e for e in examples if (kept.setdefault(e["idiom"], []).append(e) or len(kept[e["idiom"]]) <= per)]
    rng, out = Random(f"{coldread.SEED}:{seed}"), []
    while len(out) < steps:
        out += rng.sample(examples, len(examples))
    return out[:steps]


def one_run(run: tuple, root: Path, models: Path, out: Path, deadline: float, steps: int | None = None, limit: int | None = None,
            device: str = "cuda") -> dict:
    """Train one adapter, then answer every sweep set with it."""
    import torch

    from coldread import train as T
    from coldread.fewshot import messages
    from coldread.train_data import load_examples

    name, model_name, arm, seed, changes = run
    out.mkdir(parents=True, exist_ok=True)
    small = Small(models / model_name, device)
    # The sweep varies these; everything else is the original configuration.
    T.CONFIG.update({k: changes[k] for k in ("rank", "alpha") if k in changes})
    T.SEED = coldread.SEED + seed
    T.END = small.tokenizer.eos_token
    if arm is None:  # the frozen prompt on the untrained model
        answer_sets(small, name, root, out / "sweep_answers.jsonl", ("varied", "frozen"), messages, limit)
        return {"run": name, "model": model_name, "training": None, "answered": True}
    planned = steps or changes.get("steps", STEPS)
    order = order_of(load_examples(root / f"train_{arm}", "xxd"), seed, changes.get("examples"), planned)
    started = time.monotonic()
    small.model = T.add_adapter(small.model)
    log = T.train(small.model, small.tokenizer, order, out / name, 10 ** 9, deadline)
    small.model.eval()
    result = {"run": name, "model": model_name, "training": arm, "seed": seed, "changes": changes, "config": dict(T.CONFIG),
              "steps": len(log), "planned_steps": planned, "skipped_steps": sum(e["skipped"] for e in log),
              "loss_last_100": sum(e["loss"] for e in log[-100:]) / len(log[-100:]), "train_seconds": round(time.monotonic() - started),
              "adapter_sha256": hashlib.sha256((out / name / "adapter/adapter_model.safetensors").read_bytes()).hexdigest()}
    if len(log) == planned:
        answer_sets(small, name, root, out / "sweep_answers.jsonl", SWEEP_SETS, messages, limit)
        result["answered"] = True
    result["seconds"] = round(time.monotonic() - started)
    if device == "cuda":
        result["peak_memory_gb"] = round(torch.cuda.max_memory_allocated() / 1e9, 2)
    return result


def answer_sets(small: Small, arm: str, root: Path, out: Path, names: tuple, messages, limit: int | None = None) -> None:
    for name in names:
        for folder in folders(root / name)[:limit]:
            generation = small.generate(messages(sample_bytes(folder), []))
            write_row(out, {"arm": arm, "set": name, "format": folder.name, "examples": [], **vars(generation)})


def worker(gpu: str, root: Path, models: Path, out: Path, deadline: float) -> None:
    """One run per process, so nothing leaks from one to the next. `out/claims` hands each run to one GPU."""
    claims = out / "claims"
    claims.mkdir(parents=True, exist_ok=True)
    for i, run in enumerate(RUNS):
        need = 0.5 * 3600 if run[2] is None else 3600 * (0.3 + 1.4 * run[4].get("steps", STEPS) / STEPS) * (1.5 if run[1] == "granite2b" else 1)
        if run[0] in coldread.SWEEP_DONE or (out / "results" / f"{run[0]}.json").exists() or time.time() + need > deadline:
            continue
        try:
            (claims / run[0]).touch(exist_ok=False)
        except FileExistsError:
            continue
        with (out / f"{run[0]}.log").open("w") as log:
            subprocess.run([sys.executable, "-m", "coldread.extension", str(i), str(root), str(models), str(out), str(deadline)],
                           env={**os.environ, "CUDA_VISIBLE_DEVICES": gpu}, stdout=log, stderr=subprocess.STDOUT)
        print(run[0], "finished:", (out / "results" / f"{run[0]}.json").exists(), flush=True)


def main() -> None:
    index, root, models, out, deadline = int(sys.argv[1]), *map(Path, sys.argv[2:5]), float(sys.argv[5])
    results = out / "results"
    results.mkdir(parents=True, exist_ok=True)
    run = RUNS[index]
    try:
        result = one_run(run, root, models, out, time.monotonic() + deadline - time.time())
        (results / f"{run[0]}.json").write_text(json.dumps(result, indent=1) + "\n")
    except Exception:
        (out / f"{run[0]}.error").write_text(traceback.format_exc())
        raise
    finally:
        gc.collect()


if __name__ == "__main__":
    main()
