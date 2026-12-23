"""Load the pinned model across two T4s and generate greedily."""

import time
from dataclasses import dataclass
from pathlib import Path

import torch
from torch.nn.attention import SDPBackend, sdpa_kernel
from transformers import AutoModelForCausalLM, AutoTokenizer
from transformers.integrations import sdpa_attention

from coldread import MAX_NEW_TOKENS, SEED


@dataclass
class Generation:
    text: str
    prompt_tokens: int
    generated_tokens: int
    truncated: bool
    seconds: float


class Model:
    def __init__(self, root: Path):
        # transformers hands grouped key/value heads straight to PyTorch, but the only efficient
        # kernel a T4 supports rejects them, and the fallback builds a full score matrix (6 GB for
        # a 7,600-token prompt). Expanding the heads first computes the same thing.
        sdpa_attention.use_gqa_in_sdpa = lambda *args, **kwargs: False
        torch.manual_seed(SEED)
        self.tokenizer = AutoTokenizer.from_pretrained(root)
        self.model = AutoModelForCausalLM.from_pretrained(
            root, dtype=torch.float16, device_map="auto", attn_implementation="sdpa")
        self.devices = sorted({str(p.device) for p in self.model.parameters()})
        self.dtypes = sorted({str(p.dtype) for p in self.model.parameters()})
        if self.devices != ["cuda:0", "cuda:1"] or self.dtypes != ["torch.float16"]:
            raise RuntimeError(f"model not sharded in fp16: {self.devices} {self.dtypes}")

    def generate(self, messages: list[dict], max_new_tokens: int = MAX_NEW_TOKENS, **kwargs) -> Generation:
        text = self.tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        inputs = self.tokenizer(text, return_tensors="pt").to("cuda:0")
        n_prompt = inputs["input_ids"].shape[1]
        start = time.monotonic()
        # Only the efficient kernel is allowed, so a silent fallback becomes an error. The model's
        # own config applies a repetition penalty of 1.1 even to greedy decoding; it is turned off.
        with torch.inference_mode(), sdpa_kernel(SDPBackend.EFFICIENT_ATTENTION):
            ids = self.model.generate(**inputs, max_new_tokens=max_new_tokens, do_sample=False,
                                      temperature=None, top_p=None, top_k=None,
                                      repetition_penalty=1.0, **kwargs)[0, n_prompt:]
        seconds = time.monotonic() - start
        stop = self.model.generation_config.eos_token_id
        stop = set(stop if isinstance(stop, list) else [stop])
        return Generation(self.tokenizer.decode(ids, skip_special_tokens=True), n_prompt, len(ids),
                          int(ids[-1]) not in stop, seconds)
