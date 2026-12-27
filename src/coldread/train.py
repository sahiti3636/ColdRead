"""LoRA fine-tuning (brief 11.3): fp16 base weights, fp32 adapter weights, one example per step."""

import gc
import json
import math
import time
from contextlib import nullcontext
from pathlib import Path
from random import Random

import torch
from peft import LoraConfig, PeftModel, get_peft_model
from torch.nn.attention import SDPBackend, sdpa_kernel

from coldread import SEED
from coldread.pilot import extract_ksy

CONFIG = {
    "rank": 16, "alpha": 32, "dropout": 0.0,
    "target_modules": ["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
    "learning_rate": 1e-4, "weight_decay": 0.0, "max_grad_norm": 1.0, "warmup_fraction": 0.05,
    "schedule": "linear warmup, then cosine to 0", "batch_size": 1, "optimizer": "AdamW",
    "initial_loss_scale": 1024.0, "seed": SEED,
}
END = "<|im_end|>"  # Qwen's end-of-turn token; the sweep sets it for other model families


def encode(tokenizer, example: dict) -> tuple[list[int], list[int]]:
    """Prompt and answer tokens. The prompt is tokenised alone, exactly as it is when generating."""
    prompt = tokenizer.apply_chat_template(example["messages"], tokenize=False, add_generation_prompt=True)
    return tokenizer(prompt)["input_ids"], tokenizer(example["answer"] + END)["input_ids"]


def answer_loss(model, prompt: list[int], answer: list[int]) -> torch.Tensor:
    """Mean loss over the answer. Scores for the prompt are never computed: they would need over 4 GB."""
    device = next(model.parameters()).device
    ids = torch.tensor([prompt + answer], device=device)
    logits = model(input_ids=ids, use_cache=False, logits_to_keep=len(answer) + 1).logits[0, :-1]
    return torch.nn.functional.cross_entropy(logits.float(), torch.tensor(answer, device=logits.device))


def _kernel(kind: str):
    """On a T4 only the efficient kernel avoids a full score matrix; anything else becomes an error."""
    return sdpa_kernel(SDPBackend.EFFICIENT_ATTENTION) if kind == "cuda" else nullcontext()


def evaluate(model, tokenizer, example: dict) -> float:
    model.eval()
    with torch.inference_mode(), _kernel(next(model.parameters()).device.type):
        return answer_loss(model, *encode(tokenizer, example)).item()


def learning_rate_factor(step: int, total: int) -> float:
    warmup = max(1, round(total * CONFIG["warmup_fraction"]))
    if step < warmup:
        return (step + 1) / warmup
    return 0.5 * (1 + math.cos(math.pi * (step - warmup) / max(1, total - warmup)))


def add_adapter(base) -> PeftModel:
    torch.manual_seed(SEED)
    model = get_peft_model(base, LoraConfig(
        r=CONFIG["rank"], lora_alpha=CONFIG["alpha"], lora_dropout=CONFIG["dropout"],
        target_modules=CONFIG["target_modules"], bias="none", task_type="CAUSAL_LM"))
    kinds = {str(p.dtype) for p in model.parameters() if p.requires_grad}
    if kinds != {"torch.float32"}:
        raise RuntimeError(f"adapter weights must be fp32 for loss scaling, found {kinds}")
    return model


def epochs(examples: list[dict], count: int) -> list[dict]:
    """Every example once per epoch, in a different fixed order each time."""
    rng = Random(SEED)
    return [e for _ in range(count) for e in rng.sample(examples, len(examples))]


def train(model: PeftModel, tokenizer, order: list[dict], out: Path, save_every: int,
          deadline: float = float("inf")) -> list[dict]:
    """One step per entry of `order`. Every step is logged to disk as it finishes.

    Stops early, with the adapter saved, once time.monotonic() passes `deadline`."""
    kind = next(model.parameters()).device.type
    weights = [p for p in model.parameters() if p.requires_grad]
    optimizer = torch.optim.AdamW(weights, lr=CONFIG["learning_rate"], weight_decay=CONFIG["weight_decay"])
    scaler = torch.amp.GradScaler(kind, init_scale=CONFIG["initial_loss_scale"])
    model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    log, bad_run = [], 0
    out.mkdir(parents=True, exist_ok=True)
    for step, example in enumerate(order):
        model.train()
        start = time.monotonic()
        prompt, answer = encode(tokenizer, example)
        rate = CONFIG["learning_rate"] * learning_rate_factor(step, len(order))
        for group in optimizer.param_groups:
            group["lr"] = rate
        # The kernel choice must also cover backward(), which recomputes each layer.
        with _kernel(kind):
            with torch.autocast(kind, dtype=torch.float16):
                loss = answer_loss(model, prompt, answer)
            scaler.scale(loss).backward()
        scaler.unscale_(optimizer)
        norm = torch.nn.utils.clip_grad_norm_(weights, CONFIG["max_grad_norm"]).item()
        scale = scaler.get_scale()
        scaler.step(optimizer)
        scaler.update()
        optimizer.zero_grad(set_to_none=True)
        entry = {"step": step + 1, "format": example["format"], "idiom": example["idiom"], "loss": loss.item(),
                 "grad_norm": norm if math.isfinite(norm) else None, "learning_rate": rate, "loss_scale": scale,
                 "skipped": not math.isfinite(norm),  # overflow: the scaler drops the step and halves the scale
                 "prompt_tokens": len(prompt), "answer_tokens": len(answer),
                 "seconds": round(time.monotonic() - start, 2)}
        log.append(entry)
        with (out / "training_log.jsonl").open("a") as handle:
            handle.write(json.dumps(entry) + "\n")
        print(entry, flush=True)
        # One overflow is dropped by the scaler. Ten in a row mean training has broken down.
        bad_run = bad_run + 1 if entry["skipped"] else 0
        if bad_run == 10:
            raise RuntimeError(f"ten overflows in a row at step {step + 1}")
        if kind == "cuda":
            torch.cuda.empty_cache()  # prompts vary in length, which would slowly fragment memory
        late = time.monotonic() > deadline
        if (step + 1) % save_every == 0 or step + 1 == len(order) or late:
            model.save_pretrained(out / "adapter")
        if late:
            break
    model.gradient_checkpointing_disable()
    return log


def adapter_weights(model: PeftModel) -> dict[str, torch.Tensor]:
    return {n: p.detach().cpu().clone() for n, p in model.named_parameters() if "lora_" in n}


def load_adapter(base, folder: Path) -> PeftModel:
    return PeftModel.from_pretrained(base, folder)


def smoke_order(examples: list[dict], tokenizer, per_design: int = 2) -> list[dict]:
    """The longest prompts of every idiom and byte order, longest of all first, so memory peaks at step 1."""
    size = lambda e: sum(map(len, encode(tokenizer, e)))
    groups: dict = {}
    for example in sorted(examples, key=size, reverse=True):
        group = groups.setdefault((example["idiom"], example["endian"]), [])
        if len(group) < per_design:
            group.append(example)
    chosen = sorted((e for g in groups.values() for e in g), key=size, reverse=True)
    rest = chosen[1:]
    Random(SEED).shuffle(rest)
    return chosen[:1] + rest


def smoke(load, examples: list[dict], out: Path) -> dict:
    """Train briefly, save, reload into fresh base weights, and prove the reloaded model is the trained one.

    `load` returns a new coldread.model.Model each call.
    """
    holder = load()
    tokenizer = holder.tokenizer
    order = smoke_order(examples, tokenizer)
    probe = order[-1]
    cuda = torch.cuda.device_count() if torch.cuda.is_available() else 0
    before = evaluate(holder.model, tokenizer, probe)
    model = add_adapter(holder.model)
    for i in range(cuda):
        torch.cuda.reset_peak_memory_stats(i)
    log = train(model, tokenizer, order, out, save_every=10)
    peak = [round(torch.cuda.max_memory_allocated(i) / 1e9, 2) for i in range(cuda)]
    after, kept = evaluate(model, tokenizer, probe), adapter_weights(model)
    del model, holder
    gc.collect()
    if cuda:
        torch.cuda.empty_cache()

    holder = load()
    model = holder.model = load_adapter(holder.model, out / "adapter")
    loaded = adapter_weights(model)
    reloaded = evaluate(model, tokenizer, probe)
    same = kept.keys() == loaded.keys() and all(torch.equal(kept[n], loaded[n]) for n in kept)
    answers = []
    for example in order[:1] + order[-2:]:
        g = holder.generate(example["messages"])
        answers.append({"format": example["format"], **vars(g), "exact_match": extract_ksy(g.text) == extract_ksy(example["answer"])})
    used = [e for e in log if not e["skipped"]]
    rate = sum(e["prompt_tokens"] + e["answer_tokens"] for e in log[1:]) / sum(e["seconds"] for e in log[1:])
    result = {
        "config": CONFIG, "steps": len(log), "skipped_steps": len(log) - len(used),
        "trainable_parameters": sum(t.numel() for t in kept.values()), "losses": [round(e["loss"], 4) for e in log],
        "one_example_loss": {"untrained": before, "trained": after, "after_reload": reloaded},
        "adapter_identical_after_reload": same, "tokens_per_second": round(rate, 1),
        "peak_memory_gb": peak, "generated": answers}
    problems = [text for bad, text in (
        (not same or abs(reloaded - after) > 1e-3, "the reloaded adapter is not the trained one"),
        (not after < before, "training did not lower the loss"),
        (len(used) < len(log) / 2, "most steps were skipped"),
        (not all(a["text"].strip() for a in answers), "an answer was empty")) if bad]
    if problems:
        raise RuntimeError(f"{problems}: {json.dumps(result)[:6000]}")
    return result
