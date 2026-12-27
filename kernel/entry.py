"""What the Kaggle kernel does: check the environment and formats, then time the model or run the pilot."""

import hashlib
import json
import random
import shutil
import subprocess
import sys
import time
import traceback
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import coldread

OUT = Path("/kaggle/working/kaggle_report.json")
STARTED = time.monotonic()
REPAIR_DEADLINE_S = 225 * 60  # leaves room to finish inside the 240-minute poll budget
# The LoRA run gets 11.5 of Kaggle's 12 hours. Training stops itself, adapter saved, in time to score.
TRAIN_DEADLINE_S, LORA_REPAIR_DEADLINE_S = 9.5 * 3600, 10.75 * 3600
LORA_EPOCHS = 2
EXTENSION_DEADLINE_S = 11 * 3600
ADAPTER = OUT.parent / "lora"
report: dict = {"steps": {}}


def save() -> None:
    OUT.write_text(json.dumps(report, indent=2, default=str) + "\n")


def step(name, func):
    """Run one step and write its outcome to disk before moving on."""
    print(f"=== {name}", flush=True)
    start = time.monotonic()
    try:
        entry = {"ok": True, "result": func()}
    except Exception as exc:
        entry = {"ok": False, "error": repr(exc), "traceback": traceback.format_exc()}
    entry["seconds"] = round(time.monotonic() - start, 2)
    report["steps"][name] = entry
    save()
    print(json.dumps(entry, indent=2, default=str)[:4000], flush=True)
    return entry["ok"]


def sh(*cmd) -> str:
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"{cmd} failed: {(proc.stdout + proc.stderr)[-2000:]}")
    return proc.stdout.strip()


def install():
    deb = Path("/tmp/ksc.deb")
    urllib.request.urlretrieve(coldread.KSC_DEB_URL, deb)
    found = hashlib.sha256(deb.read_bytes()).hexdigest()
    if found != coldread.KSC_DEB_SHA256:
        raise RuntimeError(f"ksc .deb checksum mismatch: {found}")
    sh("apt-get", "update", "-qq")
    sh("apt-get", "install", "-y", "-qq", "default-jre-headless")
    if subprocess.run(["dpkg", "-i", str(deb)], capture_output=True).returncode != 0:
        sh("apt-get", "install", "-y", "-qq", "-f")
    sh(sys.executable, "-m", "pip", "install", "-q", f"kaitaistruct=={coldread.KAITAI_RUNTIME_VERSION}")
    if report["mode"].startswith(("lora", "arms", "sweep")):  # without its dependencies, so the pinned torch and transformers stay put
        sh(sys.executable, "-m", "pip", "install", "-q", "--no-deps", f"peft=={coldread.PEFT_VERSION}")
    java = subprocess.run(["java", "-version"], capture_output=True, text=True)
    return {"java": java.stderr.strip()}


def fresh_python(module, *args) -> dict:
    """Run a package module in a new interpreter, so freshly installed packages are visible."""
    out = Path(f"/tmp/{module}.json")
    proc = subprocess.run([sys.executable, "-m", module, *args, str(out)], capture_output=True, text=True,
                          env={"PATH": "/usr/local/bin:/usr/bin:/bin", "PYTHONHASHSEED": "0",
                               "PYTHONPATH": str(Path(coldread.__file__).parents[1])})
    if not out.exists():
        raise RuntimeError(proc.stderr[-3000:])
    result = json.loads(out.read_text())
    if not result["passed"]:
        report[f"{module}_failed"] = result
        raise RuntimeError(f"{module} did not pass")
    return result


def linux_checks():
    return fresh_python("coldread.phase0")


def formats():
    result = fresh_python("coldread.verify", "/tmp/formats")
    if result["tree_sha256"] != coldread.FORMATS_SHA256:
        raise RuntimeError(f"formats differ from the locally verified ones: {result['tree_sha256']}")
    return result


def dev_formats():
    """Formats for prompt development, from another seed. The scored formats are not generated at all."""
    result = fresh_python("coldread.verify", "/tmp/dev_all", str(coldread.DEV_SEED))
    if result["tree_sha256"] != coldread.DEV_FORMATS_SHA256:
        raise RuntimeError(f"formats differ from the locally verified ones: {result['tree_sha256']}")
    chosen = coldread.DEV_ROUNDS[report["mode"] == "develop_probe"]  # the probe gets formats no prompt has seen
    for name in chosen:
        shutil.copytree(f"/tmp/dev_all/{name}", f"/tmp/dev_formats/{name}")
    return {**result, "used": chosen}


def train_formats():
    """All 600 training formats, checked exactly like the scored ones, sharing nothing with them."""
    from coldread.train_data import check_training_set

    result = fresh_python("coldread.verify", "/tmp/train", str(coldread.TRAIN_SEED),
                          str(coldread.TRAIN_PER_IDIOM), coldread.TRAIN_PREFIX)
    if result["tree_sha256"] != coldread.TRAIN_FORMATS_SHA256:
        raise RuntimeError(f"formats differ from the locally verified ones: {result['tree_sha256']}")
    result.pop("formats")  # 600 entries, all passing
    return {**result, "checks": check_training_set(Path("/tmp/train"), Path("/tmp/formats"))}


def train_formats_quick():
    """Same files as version 9 self-checked on Kaggle, proved by the hash, so parsing them again is skipped."""
    from coldread.generate import generate_all, tree_hash
    from coldread.train_data import check_training_set

    root = Path("/tmp/train")
    generate_all(root, coldread.TRAIN_SEED, coldread.TRAIN_PER_IDIOM, coldread.TRAIN_PREFIX)
    if tree_hash(root) != coldread.TRAIN_FORMATS_SHA256:
        raise RuntimeError("formats differ from the verified ones")
    return {"tree_sha256": coldread.TRAIN_FORMATS_SHA256, "checks": check_training_set(root, Path("/tmp/formats"))}


def varied_formats():
    from coldread.train_data import check_varied_set

    result = fresh_python("coldread.verify", "/tmp/varied", str(coldread.VARIED_SEED), "4",
                          coldread.VARIED_PREFIX, "varied")
    if result["tree_sha256"] != coldread.VARIED_FORMATS_SHA256:
        raise RuntimeError(f"formats differ from the locally verified ones: {result['tree_sha256']}")
    return {**result, "checks": check_varied_set(Path("/tmp/varied"), Path("/tmp/train"), Path("/tmp/formats"))}


def lora_train():
    """The real run. The adapter is on disk in /kaggle/working before this step returns."""
    import peft
    import torch

    from coldread.model import Model
    from coldread.train import CONFIG, add_adapter, epochs, train
    from coldread.train_data import load_examples

    if peft.__version__ != coldread.PEFT_VERSION:
        raise RuntimeError(f"found peft {peft.__version__}, pinned {coldread.PEFT_VERSION}")
    holder = Model(find_model())
    order = epochs(load_examples(Path("/tmp/train"), "xxd"), LORA_EPOCHS)
    log = train(add_adapter(holder.model), holder.tokenizer, order, ADAPTER, 100, STARTED + TRAIN_DEADLINE_S)
    weights = ADAPTER / "adapter/adapter_model.safetensors"
    return {"config": CONFIG, "epochs": LORA_EPOCHS, "variant": "xxd", "peft": peft.__version__,
            "steps": len(log), "planned_steps": len(order), "stopped_early": len(log) < len(order),
            "skipped_steps": sum(e["skipped"] for e in log), "last_100_mean_loss":
            sum(e["loss"] for e in log[-100:]) / len(log[-100:]),
            "peak_memory_gb": [round(torch.cuda.max_memory_allocated(i) / 1e9, 2) for i in range(2)],
            "adapter_bytes": weights.stat().st_size,
            "adapter_sha256": hashlib.sha256(weights.read_bytes()).hexdigest()}


_tuned = None


def tuned_model():
    """Fresh base weights plus the adapter as saved, so what is scored is what is on disk."""
    global _tuned
    if _tuned is None:
        import gc

        import torch

        from coldread.model import Model
        from coldread.train import load_adapter

        gc.collect()
        torch.cuda.empty_cache()
        _tuned = Model(find_model())
        _tuned.model = load_adapter(_tuned.model, ADAPTER / "adapter").eval()
    return _tuned


def score_lora(formats_dir: str, name: str):
    from coldread.pilot import run_pilot, summarise

    runs = run_pilot(tuned_model(), Path(formats_dir), OUT.parent / f"lora_{name}_runs.jsonl",
                     STARTED + LORA_REPAIR_DEADLINE_S, variants=("xxd",))
    summary = summarise(runs)
    (OUT.parent / f"lora_{name}_summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    if summary["harness_errors"]:
        raise RuntimeError(f"{summary['harness_errors']} attempts crashed in our own code")
    return summary


def lora_frozen():
    return score_lora("/tmp/formats", "frozen")


def lora_varied():
    return score_lora("/tmp/varied", "varied")


def adapter_arrived():
    """The adapter saved by the training kernel, read through `kernel_sources`."""
    global ADAPTER
    hits = sorted(Path("/kaggle/input").rglob("adapter_model.safetensors"))
    if len(hits) != 1:
        raise RuntimeError(f"expected one adapter, found {hits}")
    found = hashlib.sha256(hits[0].read_bytes()).hexdigest()
    if found != coldread.ADAPTER_SHA256:
        raise RuntimeError(f"wrong adapter: {found}")
    ADAPTER = hits[0].parents[1]
    return {"path": str(hits[0]), "sha256": found}


def recombination_formats():
    return fresh_python("coldread.recombine")


def score_first_attempts(name: str):
    """No repairs: in version 10 every first answer compiled, so they had nothing to do."""
    from collections import Counter

    from coldread.pilot import run_pilot

    runs = run_pilot(tuned_model(), Path("/tmp/recombination") / name, OUT.parent / f"recombination_{name}_runs.jsonl",
                     float("-inf"), variants=("xxd",))
    first = [r["attempts"][0] for r in runs]
    failures = Counter(a["failure"] or "none" for a in first)
    if failures["harness_error"]:
        raise RuntimeError(f"{failures['harness_error']} attempts crashed in our own code")
    return {"answers": len(first), "failures": dict(failures), "prompt_tokens": sorted(a["prompt_tokens"] for a in first)}


def arm_b():
    return score_first_attempts("arm_b")


def arm_a():
    return score_first_attempts("arm_a")


def part1():
    return score_first_attempts("part1")


def extension_formats():
    from coldread.extension import write_formats

    root = Path("/tmp/extension")
    hashes = write_formats(root)
    shutil.copytree(Path(coldread.__file__).parents[1] / "real", root / "real")
    return hashes


def small_models():
    """Pinned revisions from Hugging Face, with the checksum of every weight file recorded."""
    from huggingface_hub import snapshot_download

    from coldread.extension import SMALL

    found = {}
    for name, (repo, revision) in SMALL.items():
        folder = Path("/tmp/models") / name
        snapshot_download(repo, revision=revision, local_dir=folder, allow_patterns=["*.json", "*.safetensors", "*.txt", "*.jinja"])
        found[name] = {"repo": repo, "revision": revision, "sha256": {
            p.name: hashlib.file_digest(p.open("rb"), "sha256").hexdigest() for p in sorted(folder.glob("*.safetensors"))}}
    return found


def arms():
    """Every comparison arm on the 7B model, adapter on or off. Answers only; scored later in Docker."""
    from coldread.extension import arms as answer

    tuned = tuned_model()

    def plain(messages):
        with tuned.model.disable_adapter():
            return tuned.generate(messages)

    return answer(plain, tuned.generate, Path("/tmp/extension"), OUT.parent / "arms_answers.jsonl", STARTED + EXTENSION_DEADLINE_S)


def sweep():
    """Two workers, one per GPU, each taking the next training run that still fits."""
    from coldread.extension import RUNS, worker

    out, deadline = OUT.parent / "sweep", time.time() + EXTENSION_DEADLINE_S - (time.monotonic() - STARTED)
    environment = str(Path(coldread.__file__).parents[1])
    import os

    os.environ["PYTHONPATH"] = environment
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(lambda gpu: worker(gpu, Path("/tmp/extension"), Path("/tmp/models"), out, deadline), "01"))
    names = [run[0] for run in RUNS]
    finished = [n for n in names if (out / "results" / f"{n}.json").exists()]
    errors = {p.stem: p.read_text()[-1500:] for p in out.glob("*.error")}
    if not finished:
        raise RuntimeError(f"no run finished: {errors}")
    return {"finished": finished, "errors": errors, "not_run": [n for n in names if n not in finished and n not in errors]}


def lora_smoke():
    """20 steps on 20 training formats (brief 11.3). Touches no scored format."""
    import peft

    from coldread.model import Model
    from coldread.train import encode, smoke
    from coldread.train_data import load_examples

    if peft.__version__ != coldread.PEFT_VERSION:
        raise RuntimeError(f"found peft {peft.__version__}, pinned {coldread.PEFT_VERSION}")
    root = find_model()
    sets = {v: load_examples(Path("/tmp/train"), v) for v in ("xxd", "compact")}
    result = smoke(lambda: Model(root), sets["xxd"], OUT.parent / "lora_smoke")
    from transformers import AutoTokenizer

    tokenizer, epoch = AutoTokenizer.from_pretrained(root), {}
    for variant, examples in sets.items():
        sizes = [tuple(map(len, encode(tokenizer, e))) for e in examples]
        total = sum(p + a for p, a in sizes)
        epoch[variant] = {"tokens": total, "longest": max(p + a for p, a in sizes),
                          "longest_answer": max(a for _, a in sizes),
                          "estimated_hours_per_epoch": round(total / result["tokens_per_second"] / 3600, 2)}
    return {**result, "peft": peft.__version__, "one_epoch_of_600": epoch}


def develop():
    from coldread import pilot, prompts
    from coldread.model import Model

    (OUT.parent / "dev_prompts.json").write_text(json.dumps(
        {name: prompts.PROMPTS[name] for name in prompts.CANDIDATES}, indent=1) + "\n")
    table = pilot.develop(Model(find_model()), Path("/tmp/dev_formats"), OUT.parent)
    if any(row["harness_errors"] for row in table.values()):
        raise RuntimeError("some attempts crashed in our own code")
    return table


def develop_probe():
    from coldread import pilot, prompts
    from coldread.model import Model

    names = prompts.REASONING_CANDIDATES
    (OUT.parent / "dev_prompts.json").write_text(json.dumps({n: prompts.PROMPTS[n] for n in names}, indent=1) + "\n")
    model = Model(find_model(), prompts.PROBE_MAX_NEW_TOKENS)
    table = pilot.develop(model, Path("/tmp/dev_formats"), OUT.parent, names, ("xxd",))
    if any(row["harness_errors"] for row in table.values()):
        raise RuntimeError("some attempts crashed in our own code")
    return table


def probe():
    """One scored run: the frozen reasoning prompt, `xxd` only."""
    from coldread.model import Model
    from coldread.pilot import run_pilot, summarise
    from coldread.prompts import PROBE_MAX_NEW_TOKENS, PROBE_PROMPT, PROMPTS

    runs = run_pilot(Model(find_model(), PROBE_MAX_NEW_TOKENS), Path("/tmp/formats"),
                     OUT.parent / "probe_runs.jsonl", STARTED + REPAIR_DEADLINE_S, PROBE_PROMPT, ("xxd",))
    summary = {"prompt": PROBE_PROMPT, "prompt_text": PROMPTS[PROBE_PROMPT],
               "max_new_tokens": PROBE_MAX_NEW_TOKENS, **summarise(runs)}
    (OUT.parent / "probe_summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    if summary["harness_errors"]:
        raise RuntimeError(f"{summary['harness_errors']} attempts crashed in our own code")
    return summary


def acceptance():
    """Rescore the ground truth and every baseline, so every run carries its own floor."""
    return fresh_python("coldread.phase3")


def pilot():
    from coldread.model import Model
    from coldread.pilot import run_pilot, summarise
    from coldread.prompts import PILOT_PROMPT, PROMPTS

    runs = run_pilot(Model(find_model()), Path("/tmp/formats"), OUT.parent / "pilot_runs.jsonl",
                     deadline=STARTED + REPAIR_DEADLINE_S)
    summary = {"prompt": PILOT_PROMPT, "prompt_text": PROMPTS[PILOT_PROMPT], **summarise(runs)}
    (OUT.parent / "pilot_summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    if summary["harness_errors"]:
        raise RuntimeError(f"{summary['harness_errors']} attempts crashed in our own code")
    return summary


def gpus():
    import accelerate
    import torch
    import transformers

    names = [torch.cuda.get_device_name(i) for i in range(torch.cuda.device_count())]
    info = {
        "nvidia_smi": sh("nvidia-smi", "--query-gpu=name,memory.total,driver_version", "--format=csv,noheader"),
        "devices": names, "torch": torch.__version__, "cuda": torch.version.cuda,
        "transformers": transformers.__version__, "accelerate": accelerate.__version__,
    }
    if len(names) != 2 or not all("T4" in n for n in names):
        raise RuntimeError(f"expected 2x T4, got {info}")
    found = (info["torch"], info["transformers"], info["accelerate"], sys.version[:4])
    pinned = (coldread.TORCH_VERSION, coldread.TRANSFORMERS_VERSION, coldread.ACCELERATE_VERSION,
              coldread.PYTHON_MINOR)
    if found != pinned:
        raise RuntimeError(f"the Kaggle image changed: found {found}, pinned {pinned}")
    return info


def find_model() -> Path:
    hits = sorted(p.parent for p in Path("/kaggle/input").rglob("model.safetensors.index.json"))
    if len(hits) != 1:
        raise RuntimeError(f"expected one attached model, found {hits}")
    return hits[0]


def model_checksums():
    root = find_model()

    def digest(path):
        with path.open("rb") as handle:
            return hashlib.file_digest(handle, "sha256").hexdigest()

    paths = sorted(p for p in root.iterdir() if p.is_file())
    with ThreadPoolExecutor(max_workers=4) as pool:
        found = dict(zip([p.name for p in paths], pool.map(digest, paths)))
    wrong = [n for n, sha in coldread.MODEL_WEIGHTS_SHA256.items() if found.get(n) != sha]
    if wrong:
        raise RuntimeError(f"weights differ from HF revision {coldread.MODEL_HF_REVISION}: {wrong}")
    return {"path": str(root), "sha256": found, "matches_hf_revision": coldread.MODEL_HF_REVISION,
            "generation_config": json.loads((root / "generation_config.json").read_text())}


def model_smoke():
    import torch

    from coldread.model import Model

    start = time.monotonic()
    model = Model(find_model())
    load_s = time.monotonic() - start
    ask = lambda text: [{"role": "user", "content": text}]

    sanity = model.generate(ask("Write a one-line Python function that adds two numbers."), 80)

    # Timing only, on synthetic bytes close to the 8,000-token budget. Not a scored prompt.
    rng = random.Random(coldread.SEED)
    hexdump = " ".join(f"{rng.randrange(256):02x}" for _ in range(4000))
    filler = model.tokenizer(hexdump)["input_ids"][:7900]
    prompt = ask("Describe these bytes:\n" + model.tokenizer.decode(filler))
    prefill = model.generate(prompt, 1)
    full = model.generate(prompt, min_new_tokens=coldread.MAX_NEW_TOKENS)
    return {
        "load_seconds": round(load_s, 1), "devices": model.devices, "dtypes": model.dtypes,
        "sanity": vars(sanity), "long_prompt_tokens": full.prompt_tokens,
        "prefill_seconds": round(prefill.seconds, 2), "generated_tokens": full.generated_tokens,
        "total_seconds": round(full.seconds, 2),
        "decode_tokens_per_s": round((full.generated_tokens - 1) / (full.seconds - prefill.seconds), 2),
        "peak_memory_gb": [round(torch.cuda.max_memory_allocated(i) / 1e9, 2) for i in range(2)],
    }


def main(bundle_sha256: str, mode: str) -> None:
    report.update(mode=mode, bundle_sha256=bundle_sha256, python=sys.version, seed=coldread.SEED,
                  model=coldread.MODEL_KAGGLE_REF, dtype=coldread.MODEL_DTYPE)
    plan = {
        "formats": [install, linux_checks, formats, acceptance],
        "full": [install, linux_checks, formats, acceptance, gpus, model_checksums, model_smoke],
        "pilot": [install, linux_checks, formats, acceptance, gpus, model_checksums, pilot],
        "develop": [install, linux_checks, dev_formats, gpus, model_checksums, develop],
        "develop_probe": [install, linux_checks, dev_formats, gpus, model_checksums, develop_probe],
        "lora_smoke": [install, linux_checks, formats, train_formats, gpus, model_checksums, lora_smoke],
        "lora": [install, linux_checks, formats, train_formats_quick, varied_formats, acceptance, gpus,
                 model_checksums, lora_train, lora_frozen, lora_varied],
        "lora_recombination": [install, adapter_arrived, linux_checks, formats, recombination_formats, acceptance, gpus,
                               model_checksums, arm_b, arm_a, part1],
        "arms": [install, adapter_arrived, extension_formats, gpus, model_checksums, arms],
        "sweep": [install, extension_formats, gpus, small_models, sweep],
        "probe": [install, linux_checks, formats, acceptance, gpus, model_checksums, probe],
    }[mode]
    for func in plan:
        # Each step relies on the ones before it, except that the scorings of different sets are independent.
        if not step(func.__name__, func) and func not in (lora_frozen, arm_b, arm_a):
            break
    expected = {func.__name__ for func in plan}
    report["passed"] = set(report["steps"]) == expected and all(s["ok"] for s in report["steps"].values())
    save()
    print("ALL STEPS PASSED" if report["passed"] else "SOME STEPS FAILED", flush=True)
    if not report["passed"] and mode not in ("lora", "lora_recombination", "arms", "sweep"):  # a failed kernel might not keep its output
        sys.exit(1)
