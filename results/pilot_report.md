# Cold Read pilot report

Run: [Kaggle kernel version 4](https://www.kaggle.com/code/sahitipotini/coldread-pilot), 2026-12-23. 40 runs, 120
attempts, no harness crashes. Raw data: `kaggle_v4/`. Diagnostics: `pilot_diagnostics.json`.

## Decision

| Gate | Requirement | Measured | Result |
|---|---|---|---|
| 1. Signal | earned F1 >= 0.20 and compile rate >= 50%, pass@1, better variant | F1 **0.000**, compile rate **0%** (both variants) | **Fail** |
| 2. Budget | p95 prompt <= 8,000 tokens | `xxd` **7,173**, `compact` **6,320** | **Pass** |

Gate 1 falls in the "about 0: stop and report" band. **It should not be read as "a 7B model cannot recover
structure".** The model mostly failed before structure came into it, and the prompt contributed to that.

## Results by idiom, mean earned F1

| Idiom | Enumerated-`u1` floor | `xxd` pass@1 | `compact` pass@1 | pass@3, both |
|---|---|---|---|---|
| fixed_header | 0.020 | 0 | 0 | 0 |
| lp_string | 0.015 | 0 | 0 | 0 |
| tlv_chunks | 0.154 | 0 | 0 | 0 |
| fixed_array | 0.274 | 0 | 0 | 0 |
| count_array | 0.874 | 0 | 0 | 0 |

The trivial and byte-slicer baselines earn 0 on every idiom. Precision, recall and all-leaf F1 are also 0
throughout, because no grammar compiled.

| First attempts | `xxd` | `compact` |
|---|---|---|
| Compile rate | 0/20 | 0/20 |
| Truncation rate | 1/20 | 7/20 |
| Truncated but compiled | 0 | 0 |
| All 8 samples parsed | 0/20 | 0/20 |

With every score at zero, the run cannot say which rendering is better. `compact` led to more runaway answers.

## What went wrong

1. **Every answer left out the `meta:` wrapper.** All 40 first attempts put `id:` at the top level, which `ksc`
   rejects. The prompt's cheat sheet shows `meta:` correctly.
2. **Many answers copied the cheat sheet.** 22 of 40 contain at least three of its four most distinctive lines,
   such as `contents: [0x01, 0x02]` and `if: a > 3`, which have nothing to do with the files. The cheat sheet was
   written as one realistic grammar, so it could be mistaken for a template. That is a flaw in the prompt.
3. **Eight answers listed numbered fields until they hit the token limit** (`unknown1`, `unknown2`, ...). These
   are the same eight that were truncated. This is the enumeration behaviour predicted in `phase3_report.md`.
4. **Repairs never helped.** All 80 repair answers still had the misplaced keys. In 19 of 40 runs the second
   and third attempts were identical.

### Is it only syntax? No.
A diagnostic, not a score: the misplaced keys were moved under `meta:` and the non-existent `type: bytes` was
removed by script, then first attempts were rescored.

| First attempts | As written | `meta:` added | Also without `type: bytes` |
|---|---|---|---|
| Compile, `xxd` / `compact` | 0 / 0 | 11 / 4 | 16 / 11 |
| Parse all 8 samples | 0 / 0 | 0 / 0 | 0 / 0 |
| Mean earned F1 | 0 / 0 | 0 / 0 | 0 / 0 |

So 27 of 40 compile once repaired, but none parses its own files. Most stop on a fixed-bytes check, typically the
`[0x01, 0x02]` copied from the cheat sheet. Fixing syntax alone would not have passed Gate 1.

## What this pilot does and does not show
- **Shown:** with this prompt, this model produces no usable grammar, and its answers are often copied from the
  prompt instead of derived from the bytes.
- **Not shown:** whether the model can recover structure when the prompt does not offer something to copy.

## Suggested next step (not started)
Repeat the pilot **once**, with a redesigned prompt and everything else fixed:
- Replace the cheat sheet with a short worked example: a few bytes of an unrelated format and its full grammar,
  plus syntax rules stated in prose, including "start with `meta:`".
- Develop the prompt only on formats from a **different seed**, so the 20 scored formats are never tuned on.
- Keep the same model, thresholds, metric and scored formats, and report both runs side by side.
- If the second run is also near zero, treat the prompt-only design as failed.

## Checks promised in `pilot_notes.md`
- Rescoring all first attempts with the corrected extractor changed nothing: 0 of 40 compile.
- Marking the two `flags` spans ambiguous cannot change a score, because no grammar parsed.
- No answer used `instances` or `process`.
- Prompt token counts match the local counts in `phase2_tokens.json` for all 40 prompts.

## Known limits of the metric
- **Enumerated bytes:** Boundary F1 cannot separate enumerated `u1` fields from correct structure on record idioms.
  A pass driven by `count_array` and `fixed_array` would be weak evidence. See `phase3_report.md`.
- **Small value sets:** the variance mask does not show them (example: position 23 of `fmt_0017`). If models
  systematically miss condition-3 boundaries, that is the likely cause.
- **`flags`:** a `u1` + `u1` answer for `flags` in `fmt_0001` and `fmt_0003` would be scored as wrong although the
  bytes cannot rule it out.
- **Runaway loops** are recorded as `oom` or `timeout` depending on machine speed.

## Changes made before any model output
- Byte order balanced at 2 little-endian and 2 big-endian formats per idiom.
- A repeated one-byte unit is scored as one raw block (`phase3_report.md`).
- Repetition penalty set to 1.0; the model's own default is 1.1 even for greedy decoding.

## Setup
Qwen2.5-Coder-7B-Instruct, `qwen-lm/qwen2.5-coder/transformers/7b-instruct/1`, weights matching HF revision
`c03e6d358207e414f1eca0bb1891e29f1db0e242`; float16 on 2x T4; greedy decoding; seed 20261223; 1,024 new tokens.
Python 3.13.16, torch 2.11.0+cu130, transformers 5.20.2, accelerate 1.15.0, `ksc` 0.11, `kaitaistruct` 0.11,
Kaggle CLI 2.0.0. Formats hash `3af0b3eb93c96c7565991cfa434070a1e049a6388cc13ae89e4d79220130258f`. The pilot
step took 86 minutes.
