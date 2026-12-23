"""What the Kaggle kernel does. Phase 0: check the environment, then load and time the model."""

import hashlib
import json
import random
import subprocess
import sys
import time
import traceback
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import coldread

OUT = Path("/kaggle/working/phase0_kaggle.json")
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
    java = subprocess.run(["java", "-version"], capture_output=True, text=True)
    return {"java": java.stderr.strip()}


def linux_checks():
    # A fresh interpreter, so newly installed packages are visible.
    out = Path("/tmp/linux_checks.json")
    proc = subprocess.run([sys.executable, "-m", "coldread.phase0", str(out)], capture_output=True, text=True,
                          env={"PATH": "/usr/local/bin:/usr/bin:/bin:/opt/conda/bin",
                               "PYTHONPATH": str(Path(coldread.__file__).parents[1])})
    if not out.exists():
        raise RuntimeError(proc.stderr[-3000:])
    result = json.loads(out.read_text())
    if not result["passed"]:
        report["linux_checks_failed"] = result
        raise RuntimeError(f"checks failed: {result['checks']}")
    return result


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
    from transformers import AutoModelForCausalLM, AutoTokenizer

    torch.manual_seed(coldread.SEED)
    root = find_model()
    tokenizer = AutoTokenizer.from_pretrained(root)
    start = time.monotonic()
    model = AutoModelForCausalLM.from_pretrained(root, torch_dtype=torch.float16, device_map="auto")
    load_s = time.monotonic() - start
    devices = sorted({str(p.device) for p in model.parameters()})
    dtypes = sorted({str(p.dtype) for p in model.parameters()})
    if devices != ["cuda:0", "cuda:1"] or dtypes != ["torch.float16"]:
        raise RuntimeError(f"model not sharded in fp16: {devices} {dtypes}")

    def generate(user_text, **kwargs):
        text = tokenizer.apply_chat_template([{"role": "user", "content": user_text}],
                                             tokenize=False, add_generation_prompt=True)
        inputs = tokenizer(text, return_tensors="pt").to("cuda:0")
        t0 = time.monotonic()
        # repetition_penalty is set explicitly: the model's own config changes it even when greedy.
        ids = model.generate(**inputs, do_sample=False, temperature=None, top_p=None, top_k=None,
                             repetition_penalty=1.0, **kwargs)
        seconds = time.monotonic() - t0
        n_prompt = inputs["input_ids"].shape[1]
        return n_prompt, ids[0, n_prompt:], seconds

    n, ids, _ = generate("Write a one-line Python function that adds two numbers.", max_new_tokens=80)
    sanity = tokenizer.decode(ids, skip_special_tokens=True)

    # Timing only, on synthetic bytes close to the 8,000-token budget. Not a scored prompt.
    rng = random.Random(coldread.SEED)
    hexdump = " ".join(f"{rng.randrange(256):02x}" for _ in range(3000))
    filler = tokenizer(hexdump)["input_ids"][:7900]
    prompt = "Describe these bytes:\n" + tokenizer.decode(filler)
    n_long, _, prefill_s = generate(prompt, max_new_tokens=1)
    _, long_ids, total_s = generate(prompt, max_new_tokens=coldread.MAX_NEW_TOKENS,
                                    min_new_tokens=coldread.MAX_NEW_TOKENS)
    return {
        "load_seconds": round(load_s, 1), "devices": devices, "dtypes": dtypes, "sanity_output": sanity,
        "long_prompt_tokens": n_long, "prefill_seconds": round(prefill_s, 2),
        "generated_tokens": len(long_ids), "total_seconds": round(total_s, 2),
        "decode_tokens_per_s": round((len(long_ids) - 1) / (total_s - prefill_s), 2),
        "peak_memory_gb": [round(torch.cuda.max_memory_allocated(i) / 1e9, 2) for i in range(2)],
    }


def main(bundle_sha256: str) -> None:
    report.update(bundle_sha256=bundle_sha256, python=sys.version, seed=coldread.SEED,
                  model=coldread.MODEL_KAGGLE_REF, dtype=coldread.MODEL_DTYPE)
    step("install", install) and step("linux_checks", linux_checks)
    if step("gpus", gpus):
        step("model_checksums", model_checksums) and step("model_smoke", model_smoke)
    expected = {"install", "linux_checks", "gpus", "model_checksums", "model_smoke"}
    report["passed"] = set(report["steps"]) == expected and all(s["ok"] for s in report["steps"].values())
    save()
    print("PHASE 0 PASSED" if report["passed"] else "PHASE 0 FAILED", flush=True)
    if not report["passed"]:
        sys.exit(1)
