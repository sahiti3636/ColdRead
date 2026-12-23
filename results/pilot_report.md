# Cold Read pilot report

Question: can Qwen2.5-Coder-7B-Instruct, prompted only, recover the structure of a binary format it has never seen?

**Answer: no, not in this setup.** Two scored runs on the same 20 formats, both on 2026-12-23. Run 1's prompt was
flawed, so it was repeated once with a repaired prompt. The second run also scored near zero, and that is the finding.

## Decision

| Gate | Requirement | Run 1 (original prompt) | Run 2 (repaired prompt) |
|---|---|---|---|
| 1. Signal | earned F1 >= 0.20 (pass@1, better layout) | 0.000 | **0.025** |
| | and compile rate >= 50% | 0% | **70%** |
| | Result | **Fail** | **Fail** |
| 2. Budget | p95 prompt <= 8,000 tokens | `xxd` 7,173, `compact` 6,320 | `xxd` 7,462, `compact` 6,609 |
| | Result | **Pass** | **Pass** |

- Run 2 is below 0.05, so it falls in the brief's "about 0: stop and report" band.
- It was agreed before run 2 that a second near-zero result means prompt-only has failed. There will be no third prompt.
- Gate 2 is judged at p95. One run 2 prompt was over the limit: `fmt_0012` in `xxd`, at 8,044 tokens.

## Both runs side by side
First attempts, 20 per layout.

| | Run 1 `xxd` | Run 1 `compact` | Run 2 `xxd` | Run 2 `compact` |
|---|---|---|---|---|
| Compile | 0/20 | 0/20 | 14/20 | 10/20 |
| Parse all 8 samples | 0/20 | 0/20 | 8/20 | 5/20 |
| Truncated | 1/20 | 7/20 | 5/20 | 4/20 |
| Copied from the prompt (3+ tell-tale strings) | 22 of 40, both layouts | | 0 | 0 |
| Earned precision / recall | 0 / 0 | 0 / 0 | 0.025 / 0.025 | 0.010 / 0.025 |
| **Earned F1, pass@1** | **0** | **0** | **0.025** | **0.014** |
| Earned F1, pass@3 | 0 | 0 | 0.025 | 0.014 |
| All-leaf F1, pass@1 (context only) | 0 | 0 | 0.153 | 0.062 |

Compile and truncation rates are separate: 4 of run 2's 9 truncated answers also compiled. No attempt in either run
crashed in our own code.

### Earned F1 by idiom, pass@1

| Idiom | Enumerated-`u1` floor | Run 1, both layouts | Run 2 `xxd` | Run 2 `compact` |
|---|---|---|---|---|
| fixed_header | 0.020 | 0 | 0.125 | 0.071 |
| lp_string | 0.015 | 0 | 0 | 0 |
| tlv_chunks | 0.154 | 0 | 0 | 0 |
| fixed_array | 0.274 | 0 | 0 | 0 |
| count_array | 0.874 | 0 | 0 | 0 |
| **Mean** | **0.267** | **0** | **0.025** | **0.014** |

The trivial and byte-slicer baselines earn 0. A script that calls every byte its own field scores ten times higher than
the model on average.

## Run 1: the prompt was part of the failure
- **Copying:** 22 of 40 first answers contained at least three of the cheat sheet's four most distinctive invented
  lines, such as `if: a > 3`. The cheat sheet was written as one realistic grammar, so it could be mistaken for a
  template.
- **Syntax:** all 40 left out the `meta:` wrapper, and none of the 80 repair answers fixed it.
- **Repaired by script (a diagnostic, not a score):** 27 of 40 compiled, none parsed its own files, and 20 of the 27
  stopped on the cheat sheet's made-up `01 02` bytes.

So run 1 measured the prompt as much as the model, and could not answer the question.

## What was changed for run 2
Only the syntax guide and its position. Task text, dumps, masks, statistics, repair prompt, model, decoding, formats,
metric and thresholds were the same.

- Four prompts were compared on 10 formats from a different seed, which share no sample or magic with the scored ones.
  The scored formats were not generated in that kernel. The selection rule was committed first and ignored earned F1.
- Three prompts compiled 0 of 20 answers each, all with run 1's `meta:` mistake. The fourth, rules in sentences plus a
  worked example placed after the data, compiled 14 of 20 and was not copied.
- Its text was committed before the scored run: `frozen_prompt.md`. Full record: `rerun_notes.md`.
- **Caveat:** run 2's prompt contains one fixed, unrelated solved example, so it is slightly more than pure prompt-only.
  That makes the task easier, not harder.

## Run 2: valid grammars, almost no structure
With copying gone and most `xxd` grammars compiling, the failure is no longer mainly syntax.

1. **Answers follow a template.** 32 of 40 begin with `magic` then `version`. No format here has a version straight
   after the magic: those bytes are always the file length. The two commonest answers are `magic, version, flags, data`
   (8) and `magic, version, data` (7).
2. **Byte order is not inferred.** All 40 answers say little-endian. Half the formats are big-endian.
3. **All the earned credit comes from one field in one format:** `payload_size` in `fmt_0003`.
   - `xxd` found its position but called it `flags` and did not use it.
   - `compact` called it `length` and used it to size the data that follows. This is the only sign of real structure in
     the 40 answers. One case cannot be told apart from luck.
4. **A blind template does nearly as well overall.** `magic`, `u1`, `u1`, rest of file, written without looking past the
   first four bytes, gets all-leaf F1 0.121. The model gets 0.153 (`xxd`) and 0.062 (`compact`). Both are mostly
   credit for giveaway fields.
5. **Repairs rarely helped.** 1 of 16 failed grammars was fixed, and 27 of 31 repair answers were identical to the one
   before. The better compiler message did not change the model's mind.
6. **Truncation hides nothing.** The 9 truncated answers list numbered fields until the token limit. Scored as if the
   limit did not exist, all 9 still get 0, because none parses all the samples.

## Which rendering is better? Still open
Run 2 leans towards `xxd` on compiling (14 against 10) and parsing (8 against 5). But all earned credit in both layouts
comes from the same field of the same format, so there is **no evidence about which layout helps a model find
structure**. Run 1 scored zero in both. Passing Gate 2 shows only that both
layouts fit in context.

## What this does and does not show
- **Shown:** with a working prompt, this model can usually write a valid grammar in the `xxd` layout, but it fills in
  a familiar-looking header instead of reading the bytes.
- **Not shown:** that all 7B models, or larger ones, would fail. This is one model, one final prompt, greedy decoding
  and 4 formats per idiom.
- **Not tested:** letting the model reason before answering. Both prompts asked for the grammar and nothing else.

## For the redesign (not started, a decision for Sahiti)
- **Prompt-only is a floor near zero** for this model. In the full study it would tell little apart on its own.
- **Any prompt used by another arm should be checked for copying.** Few-shot and RAG arms put whole grammars in the
  prompt, which is what caused the copying in run 1.
- **Add a blind-template baseline** beside the enumerated-`u1` one. Together they cover both ways the model guesses.
- **Open question:** whether the full study should allow reasoning before the grammar.

## Checks
- Kaggle regenerated the same 20 formats in both runs, and in run 2 rescored the ground truth (1.0) and the baselines
  before the model ran.
- The prompt text recorded by the run 2 kernel matches the frozen text.
- Run 1 was rescored with a corrected answer extractor: nothing changed.
- Marking the two `flags` spans ambiguous, as promised in `pilot_notes.md`, changes no score in either run.
- No answer in either run used `instances` or `process`.
- Raw data: `kaggle_v4/` (run 1), `kaggle_v5/` (development), `kaggle_v6/` (run 2). Diagnostics:
  `pilot_diagnostics.json`, `rerun_diagnostics.json`.
- Pushes: 7 of the 9 allowed, counting one rejected attempt.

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
Kaggle CLI 2.0.0. Same setup and formats for both runs. Formats hash `3af0b3eb93c96c7565991cfa434070a1e049a6388cc13ae89e4d79220130258f`. The pilot
step took 86 minutes in run 1 and 53 in run 2.
