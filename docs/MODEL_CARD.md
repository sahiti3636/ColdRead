# Cold Read LoRA adapter (version 10)

A LoRA adapter that makes Qwen2.5-Coder-7B-Instruct write a Kaitai Struct grammar from eight hexdumps. It was trained to **test** whether fine-tuning teaches a
model to work out unknown binary formats. **It mostly does not:** use it to reproduce or study that result, not to reverse-engineer files.

| | |
|---|---|
| Base model | [Qwen2.5-Coder-7B-Instruct](https://huggingface.co/Qwen/Qwen2.5-Coder-7B-Instruct), revision `c03e6d358207e414f1eca0bb1891e29f1db0e242`, Apache-2.0 |
| Adapter licence | Apache-2.0, the same as the base model |
| File | `adapter_model.safetensors`, 161,533,192 bytes, SHA-256 `1e0abf858c2423fd1a51ea327ef49f96fa5c28265813a1c7ffe35fc52d5afb58` |
| Download | [release `lora-v10`](https://github.com/sahiti3636/ColdRead/releases/tag/lora-v10) |
| Software | PEFT 0.22.0, transformers 5.20.2, torch 2.11.0 |

## Training
- **Data:** 600 generated formats (seed 555001), 120 in each of five families, half in each byte order. No real files and no personal data. Rebuilt exactly by
  `coldread.generate`; hash in `src/coldread/__init__.py`.
- **Input and target:** the frozen one-shot prompt with eight files, and the generator's own grammar.
- **Settings:** rank 16, alpha 32, no dropout, all attention and MLP projections, AdamW at 1e-4 with 5% warmup and cosine decay, batch size 1, 2 epochs (1,200 steps).
  fp16 base weights, fp32 adapter weights, two T4 GPUs, 7.8 hours. One run, one seed.

## Results
Earned boundary F1, greedy decoding, one attempt.

| Test set | This adapter | Best recited training layout per family |
|---|---|---|
| 20 formats, 18 with layouts from training | 0.935 | 0.874 |
| 20 formats with unseen layouts | 0.575 | 0.618 |
| 64 follow-up formats | 0.415 (0.421 with the corrected key) | 0.518 (0.522) |
| 68 formats, 68 layouts, three new families | 0.283 | 0.436 |
| 8 real formats | 0.010 | |

A short script without machine learning scores 0.949, 0.812 and 0.186 on the second, fourth and fifth sets.

## Known behaviour
- **It recites field order.** In all 16 follow-up arrays with a new order, it still answered `marker, reading, status`, the order used in training.
- **It takes byte order from a shortcut.** 39 of 40 right on ordinary files, 24 of 40 when only the file size could settle it.
- **Its field-order habit probably comes from its training data.** Every training record started with the marker. A 1.5B model trained on mixed orders did not have this problem
  ([results](../results/extension_results.md)). This adapter was not retrained.
- **It names fields by position.** It calls the first byte of a record `marker` even when another byte is the constant one.
- **It fails on changed chunk formats** (0 of 16).
- **Its answers always look right.** Nearly every one compiles and parses, including the wrong ones, so check them against the bytes.

## Use
Prompts must be built exactly as in training: `build_messages(samples, "xxd", PROMPTS["example_after"])` from this repository, with eight files of the same format.

```python
from peft import PeftModel
from transformers import AutoModelForCausalLM

base = AutoModelForCausalLM.from_pretrained("Qwen/Qwen2.5-Coder-7B-Instruct", revision="c03e6d358207e414f1eca0bb1891e29f1db0e242", dtype="float16", device_map="auto")
model = PeftModel.from_pretrained(base, "lora_v10")  # the unpacked release folder
```
