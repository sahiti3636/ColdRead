# Cold Read pilot report

Question: can Qwen2.5-Coder-7B-Instruct recover the structure of a binary format it has never seen?

**Headline: a script with no machine learning beats the fine-tuned model.** On the 20 formats with unseen layouts it scores 0.949,
or 0.889 with every generator-informed heuristic deleted, and the LoRA model 0.575. By the bands fixed before the script was run, fine-tuning gave no measurable advantage over a heuristic
off-distribution. The structure can be read from the bytes, so the model's failures are its own and not missing information.
The script's author knew the generator, but the result holds without that knowledge. Rules and results: `differ_rules.md`, `differ_results.md`,
`differ_generic_rules.md`, `differ_generic_results.md`.

**Prompted only: no, not in this setup.** Two scored runs on the same 20 formats, both on 2026-12-23. Run 1's prompt was
flawed, so it was repeated once with a repaired prompt. The second run also scored near zero, and that is the finding.

**Should the model reason first? No.** A separate probe of that protocol choice scored 0.048, under the 0.05 line fixed
in advance, with all credit from one accidental match. See "Reasoning probe".

**Can LoRA training teach it? Not shown, by the rules fixed in advance.** The trained model scores 0.935 on the
same 20 formats, but 18 of those have layouts it saw in training. On 20 formats with new layouts it gets 2 exactly right.
It gives the right byte order on ordinary files, but how it does so is unknown. See "LoRA arm".

**What did it learn, then?** To fit new field widths into familiar arrangements, while reciting field order and names from
training, even where the bytes say the opposite. See "Recombination test and byte-order probe".

**Later work:** wider test sets, random and retrieved examples, and a second byte-order test are in [extension_results.md](extension_results.md). They change no gate.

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

## Reasoning probe: should the model analyse before it answers?
A protocol variable for every arm, not a third attempt at prompt-only. Same model and 20 formats, `xxd` only. Two
changes from run 2: the reply instruction asks for an analysis and then the grammar in one block, and the token limit is
3,072 instead of 1,024. Rules and prompt were committed first: `probe_notes.md`, `frozen_probe_prompt.md`. One probe only.

### Decision
| Pre-registered rule | Measured | Outcome |
|---|---|---|
| >= 0.20: reasoning everywhere. 0.05-0.20: decide then. **< 0.05: no reasoning, go to LoRA** | earned F1 **0.048** | **No reasoning in the protocol** |

| First attempts, `xxd` | Run 2, grammar only | Probe, analysis first |
|---|---|---|
| Compile | 14/20 | **5/20** |
| Parse all 8 samples | 8/20 | 2/20 |
| Truncated | 5/20 | 2/20 |
| Copied from the prompt | 0 | 0 |
| Earned precision / recall | 0.025 / 0.025 | 0.046 / 0.050 |
| **Earned F1, pass@1** | **0.025** | **0.048** |
| Earned F1 with enumerating answers set to 0 | 0.025 (worked out afterwards) | **0** |
| Earned F1, pass@3 | 0.025 | 0.048 |
| All-leaf F1, pass@1 | 0.153 | 0.062 |

By idiom, earned F1 is 0.240 on `fixed_array` and 0 on the other four. p95 prompt length is 7,523 tokens (maximum
8,105, again on one prompt over 8,000).

### The score is close to the line, so here is where it comes from
One answer, `fmt_0019`, scored 0.96. The other 19 scored 0. On 20 formats, one perfect answer alone would give 0.05.
That answer is an accidental match, not recovered structure:
- It lists 26 single-byte fields in a row and then the rest of the file. The true layout from the same point is 26
  bytes of one-byte fields (two of them really the file length) and then the blob, so the list happens to stop in the
  right place.
- Its own analysis disagrees with its grammar. The names (`byte_5`, `byte_8`, ... `byte_80`) say every third byte, but
  the grammar puts them next to each other.
- The model did pick up the every-third-byte pattern shown in the variance mask, but misread it. It gives the "constant"
  bytes the values 00, 01, 05 and 07, which are mostly the varying `status` field. The real constant, `d7`, is never
  mentioned. It also continues the pattern to byte 78, although it ends at byte 27.
- It never says there are records, and misses the file length.

It meets the definition of an enumerating answer that was fixed in advance. This is the known weakness of the metric
on record formats, shown by a real answer.

### Why reasoning did not help
- **The analyses are descriptions, not deductions.** They mostly restate the variance mask: the first four bytes are
  constant, the rest varies. None of the 20 links a field to the size of the file.
- **Byte order is still not inferred.** All 20 say little-endian. Half are big-endian.
- **Grammars got worse.** With an analysis between the worked example and the answer, compile rate fell from 70% to 25%.
  The commonest error is the non-existent `type: bytes`, in 6 of the 15 that failed.
- **Syntax is not hiding structure.** With those mistakes fixed by script (a diagnostic announced in advance), 11 of 20
  compile and 4 parse every sample, but earned F1 stays at 0.048. The "limited by syntax" label does not apply.
- **Length was not the limit.** 2 of 20 answers were cut off, and the average answer used 738 of 3,072 tokens.

### Limits
- One wording, one model, greedy decoding, `xxd` only. Larger or reasoning-trained models may behave differently.
- The analysis and the longer limit changed together, so their effects cannot be separated.
- The prompt compiled only 3 of 10 answers in development. It was used anyway, as the rules required, because no pushes
  remained.
- **Recorded limitation for the full study:** all arms answer without visible reasoning.

## LoRA arm (Gate 3)
Trained on 600 generated formats for 2 epochs, then scored on the frozen 20 and on 20 varied formats whose layouts never
occur in training. Full rules, all fixed before any score existed, and full results: `lora_notes.md`.

| First attempts, `xxd` | Prompt-only | LoRA, frozen 20 | LoRA, varied 20 |
|---|---|---|---|
| Earned F1, byte listings set to 0 | 0.025 | 0.935 | 0.575 |
| Best memorised layout per idiom | | 0.874 | 0.618 |
| **Exact structure** | 0/20 | **16/20** | **2/20, one idiom** |
| Endianness | 10/20 | 20/20 | 20/20 |

- **Gate 3: failed.** 0.935 is above the 0.20 line, but it was agreed beforehand that this is necessary and not sufficient,
  because one memorised grammar already scores 0.321.
- **The verdict rests on exact structure on the varied set: "no evidence" of real structure reading.** That band applies
  below 3 matches from 2 idioms.
- **Byte order is right on both sets,** where prompt-only always answered little-endian. A later probe could not show that it is
  inferred from the file size. See the next section.
- **Exploratory only:** on 5 varied formats the model beat every training layout by combining familiar pieces in new ways.
  This was noticed after the fact, so it got its own pre-registered test, below.

## Recombination test and byte-order probe (separate from Gate 3)
**This cannot overturn Gate 3, which stays failed.** Same adapter, 104 fresh formats, rules and ceilings committed first. Full
results: `recombination_results.md`.

- **The model adapts widths, but recites order and names.** It fitted a wider field into its familiar position 7 times out of 7. It
  followed a new field order inside a record 0 times out of 9, and handled a changed chunk format 0 times out of 16.
- **It names fields by position, not property.** In training, `marker` was always both first and constant. In those 7 formats the constant
  byte comes last. The model got every boundary right, then called the constant byte `status` and the varying one `marker`.
  The meanings are inverted, 7 times out of 7. This needs no band, floor or threshold.
- **The band is not load-bearing.** 16 of 64 formats beat every training layout: the exact minimum for the top band under the
  corrected floor, and below the threshold under the floor as first approved. The results file shows what changed and why.
- **Scope:** four idioms, not five. `fixed_header` was not tested.
- **Byte order: right on ordinary files, mechanism unknown.** 19/20 when one shortcut is removed, 12/20 when all the tested ones mislead. 15 was needed.

## Non-ML differ baseline
A script sees only the 8 sample files, writes a grammar, and is scored like any other answer. Run once, on 2026-12-25, after
its rules and bands were committed (`ae3bae4`). Full results: `differ_results.md`.

| Mean earned F1 | Differ, full | Differ, generic only | LoRA |
|---|---|---|---|
| Frozen 20 | **0.970** | 0.736 | 0.935 |
| **Varied 20** (decides the reading) | **0.949** | **0.889** | 0.575 |
| Recombination 64 | **0.996** | **0.922** | 0.415 |

The full score says the structure is recoverable. The generic score says an uninformed engineer would have beaten the model on unseen layouts, though not on trained ones.

The recombination manifests wrongly call 7 boundaries undeterminable. As pre-registered artifacts they are not edited: the error is recorded and quantified in
`determinability_check.md`. Scoring those boundaries would give LoRA 0.421 instead of 0.415 there and leave the full differ at 0.996 (the generic one: 0.922 to 0.918). The model is below the memorization ceiling
under either treatment: 0.575 against 0.618 as registered, 0.573 against 0.593 with every disputed boundary scored.

The reading needed 0.575 on the varied set. This does not change Gate 3, which had already failed.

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
- **Tested separately:** letting the model reason first did not help. See "Reasoning probe".

## For the full study
- **Protocol:** no reasoning before the grammar, in any arm.
- **Copying gate, now permanent:** an arm where more than 5% of first answers contain three or more tell-tale strings
  from its prompt gets no reported score. The code withholds it. Run 1 would have been withheld. Few-shot and RAG arms
  need strings taken from each example they show.
- **Blind-template baseline, now permanent:** magic, `u1`, `u1`, rest. Earned F1 0, all-leaf F1 0.121.
- **LoRA must beat the enumerated-`u1` floor, not just prompt-only.** That floor is 0.267 overall and 0.874 on
  `count_array`, while prompt-only is 0.025. A trained model that learned to list bytes would look like a success. Report
  every arm per idiom and with enumerating answers set to 0.
- **Every trained arm needs a varied set.** On the frozen formats alone, this run would have looked like a near-perfect result.

## Checks
- Kaggle regenerated the same 20 formats in both runs, and in run 2 rescored the ground truth (1.0) and the baselines
  before the model ran.
- The prompt text recorded by the run 2 kernel matches the frozen text.
- Run 1 was rescored with a corrected answer extractor: nothing changed.
- Marking the two `flags` spans ambiguous, as promised in `pilot_notes.md`, changes no score in either run.
- No answer in either run used `instances` or `process`.
- Raw data: `kaggle_v4/` (run 1), `kaggle_v5/` (development), `kaggle_v6/` (run 2). Diagnostics:
  `pilot_diagnostics.json`, `rerun_diagnostics.json`.
- Probe: `kaggle_v7/` (development), `kaggle_v8/` (scored). Diagnostics: `probe_dev_diagnostics.json`,
  `probe_diagnostics.json`. Same formats hash, no crashes in our own code, and the recorded prompt matches the frozen one.
- Pushes: all 9 allowed, counting one rejected attempt.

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
`c03e6d358207e414f1eca0bb1891e29f1db0e242`; float16 on 2x T4; greedy decoding; seed 20261223; 1,024 new tokens
(3,072 in the probe). Python 3.13.16, torch 2.11.0+cu130, transformers 5.20.2, accelerate 1.15.0, `ksc` 0.11, `kaitaistruct` 0.11,
Kaggle CLI 2.0.0. Same setup and formats for both runs. Formats hash `3af0b3eb93c96c7565991cfa434070a1e049a6388cc13ae89e4d79220130258f`. The pilot
step took 86 minutes in run 1, 53 in run 2 and 43 in the probe.
