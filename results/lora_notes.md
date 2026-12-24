# LoRA arm: working notes

## Fixed before the smoke test

**Training formats.** 600 from seed 555001, 120 per idiom, half little-endian and half big-endian within each
idiom. Hash `0f90a087f811c14acc0a2ae45781c0db578453e62f793d61b759cfd12db55526`. Checked against the 20 scored
formats: no shared format id, magic, sample file, or run of 16 bytes.

**Examples.** The input is run 2's frozen prompt (`example_after`), unchanged. The target is the generator's
grammar, unchanged, inside the code block the prompt asks for.

**Settings.** The brief leaves these open. They are common defaults, chosen without seeing any result:
rank 16, alpha 32, no dropout, all attention and MLP projections, AdamW, learning rate 1e-4 with 5% warmup then
cosine decay, gradient clipping at 1.0, one example per step. Base weights are fp16. Adapter weights are fp32,
because loss scaling cannot work on fp16 weights. PEFT 0.22.0.

**A hole in the gate metric, fixed before any LoRA answer existed.** The generator writes fields as
`- {id: x, type: u1}`. The byte-listing detector only read the form that spreads a field over several lines, which is
how the untrained model writes. A trained model will copy the generator's style, so its byte-listing answers would
have gone undetected and kept their score. The detector now reads both forms, and also flags one integer field
repeated bare, which no real format here contains. None of the 600 correct training answers is flagged.
For the runs that recorded the flag (versions 7 and 8), the numbered-field check gives the same result as before
on every answer.

## Smoke test: what counts as a pass

20 examples, 20 steps, `xxd`, using the two longest prompts of each idiom and byte order, so memory use is close to
the worst case. No scored format is used for training or generation. It passes if:

- all 600 training formats pass the self-check on Kaggle and match the hash
- 20 steps finish, with fewer than half skipped for overflow
- the loss on one example is lower after training than before
- the saved adapter, loaded into fresh base weights, is identical and gives the same loss
- the reloaded model generates answers

It also measures speed and memory, which set the length of the real run. What it generates is not evidence of
learning: those formats were trained on.

## Smoke test result (version 9): passed

- All 600 training formats passed the self-check on Kaggle and matched the hash.
- 20 of 20 steps ran, none skipped. Loss went from 0.81 at the first step to 0.21 at the last.
- One example's loss: 0.762 untrained, 0.209 trained, 0.209 after reloading. The reloaded adapter was identical.
- Peak memory 12.4 and 12.3 GB, including the longest training example (9,302 tokens).
- 307 tokens per second, which puts one epoch of 600 at 3.6 hours for `xxd` and 3.0 for `compact`.
- Raw files are in `kaggle_v9/`. The 161 MB adapter is not committed; its SHA-256 is
  `f76bf7010e41bcdef1fb58db2808edd57f6182ae43ad4865934b7e718aa802b7`.

After 20 steps the model already writes the generator's style. Its three answers were nearly the same grammar, an
array of two-field records, although none of the three files is a fixed array.

## Problem found before the real run: one memorised answer clears the 0.20 gate

Those answers raised the question of what a fixed answer earns once the generator's layouts can be memorised.
`scripts/fixed_answer_floor.py` gives one training layout as the answer to all 20 scored formats, reading only the
magic (Docker, `fixed_answer_floor.json`). It tried every distinct layout except for `fixed_header`, where it tried the
six most common.

- **The best single answer earns 0.321**, from a fixed array of records. 12 of the 24 layouts tried reach 0.20.
- The `tlv_chunks` grammar earns exactly 0.200: right on its own four formats and 0 elsewhere.
- None of the earlier floors shows this. The byte-listing check does not fire on these answers either.
- Recognising the idiom and then giving its best single layout would earn up to 0.874 (fixed_header 0.45, the other four
  0.95 to 1.0). So a high score can come from a five-way classification rather than from working out a structure.
- Endianness is affected too: always answering one byte order now scores 50%, not 0%.
- The best layout was picked using the scored formats, so 0.321 is slightly generous as a floor.

No LoRA score exists yet. The threshold is the project owner's decision and has not been changed.

## Rules for reading the result, fixed before the training run

Approved by the project owner before any LoRA score existed.

**1. F1 is necessary, never sufficient.** On the frozen 20, earned F1 with byte-listing answers set to 0 must reach 0.20
and beat 0.321, the best single memorised answer. Clearing both is not a pass by itself. Everything from 0.321 to 0.874
can be explained by recognising the idiom and reciting a memorised layout, so **a score of 0.5 is not evidence of
structure reading**. The verdict rests on the measures below. The frozen 20 stay the headline, for comparison with
prompt-only.

**2. The variation set** is the direct test. 20 formats, seed 888013, hash
`3f27a9ac0906910994b339e5933c18b989caed94312d440f5a542b43d0324bcb`, same five idioms and byte-order balance.

- *What varies:* header fields and their order (3 to 5 fields, two of the four with `payload_size`); record field order
  and width, including 4-byte readings; an extra one-byte field in the string format; length-before-tag or an extra byte
  in the chunk format.
- *What is guaranteed:* no layout appears in the 600 training formats. The set shares no id, magic, sample file or
  16-byte run with the training or frozen sets. All 20 pass the self-check.
- *How the seed was chosen:* the first from 888001 that met those conditions. No model output was involved.
- 18 of the frozen 20 have layouts that do appear in training (all but fmt_0001 and fmt_0002).
- Memorised layouts still earn something here, because different layouts can share boundaries. Best single answer: 0.339.
  Best layout per idiom: 0.618, against 0.874 on the frozen set. So a memoriser drops on F1 without reaching 0, and only
  a varied-set score above 0.618 is out of its reach. (`fixed_answer_floor_varied.json`)

**3. Measures reported on both sets, first attempts:**

- *Exact structure:* same fields, types, order, sizes and repeats as the true grammar, ignoring the format's name and
  byte order. On the variation set a recited training layout scores 0 by construction, so this is the cleanest measure.
- *Endianness:* always answering one order scores 50%. Counts as learned at 15 of 20 or better (2% by guessing).
- *Details within an idiom:* record width, record count, header field order.
- *Expression use:* the grammar uses an anchored field in an expression and parses all 8 samples. Two rates:
  sizing the blob from `payload_size` or `file_len`, and all other uses.
- *`payload_size` placement:* named at the right position when present, and not named when absent.

**Limits of the expression rate.** Every training target ends with `size-eos: true` and none sizes the blob from
`payload_size`, so training teaches the model not to do it. A blob-sizing rate near 0 is expected and says nothing about
reading. The other uses (`size: name_len`, `repeat-expr: num_records`, `size: len`) are part of the memorised layouts, so on
the frozen set they do not rule out memorisation. `payload_size` placement covers the same ability and is something the
targets do teach. The targets were left unchanged because the brief fixes them.

## The training run

600 formats, 2 epochs, `xxd` only, settings as in the smoke test. One kernel trains and then scores both sets. The adapter
is saved to `/kaggle/working` every 100 steps and at the end, before scoring starts, and scoring loads that saved copy.
A scoring crash does not fail the kernel. Training stops itself at 9.5 hours so scoring always has time. The 600-format
self-check is not repeated: the hash proves they are the files that passed on Kaggle in version 9.

The measures are computed by `scripts/lora_metrics.py`, written and tested after the launch and before any result. They match
fields by the generator's own names, which only a trained model can know. So the prompt-only figures in
`prompt_only_metrics.json` are a fair comparison for endianness, record width and record count only.

## Added while the run was training, before any number existed

**Decided by the project owner.** The training targets stay as they are. Targets using `size: payload_size` are held back as
a contingency, to be decided once there is data.

**Bands for exact matches on the varied 20.** Both boundaries are fixed.

| Exact matches | Spread | Reading |
|---|---|---|
| 5 or more | at least 3 idioms | real structure reading |
| 3 or more | at least 2 idioms | suggestive, explicitly not sufficient |
| anything else | | no evidence |

The owner's middle band was written as "3-4 from at least 2 idioms", which leaves three cases open. They are settled here:
5 or more from exactly 2 idioms is suggestive, 3 or 4 from more idioms is still only suggestive, and any number from a
single idiom is no evidence. The count and its spread are always reported next to the band.

**Exact matches are reported on both sets side by side**, per format and per idiom. High on frozen and 0 on varied is
memorisation.

**`payload_size` placement is uninformative on both sets.** It appears in 3 of the frozen 20 and 2 of the varied 20. An
always-include habit would score full marks on so few. It is reported as raw counts, never as a percentage, and carries no
weight in the verdict.

**0.339 is a necessary bar on the varied set**, as 0.321 is on the frozen one. The single-layout floor barely moves
between the sets, while the per-idiom one drops from 0.874 to 0.618. The varied set therefore breaks per-idiom
memorisation, not one global template. The shared 6-byte prefix contributes only by lining up the fields after it: the
magic and file length themselves are excluded from earned F1.

## Result (version 10, 2026-12-24)

**By the rules above: the varied-set band is "no evidence" of real structure reading. Endianness meets its bar.** A later probe
could not show that byte order is inferred rather than read from a cue: see `recombination_results.md`.

The run was clean: 1,200 of 1,200 steps, none skipped, not stopped early, 7.8 hours of training, no harness errors, no
copied answers. Mean loss was 0.289 over the first 100 steps and 0.046 over the last 100.

| First attempts, `xxd` | Prompt-only (frozen) | LoRA, frozen 20 | LoRA, varied 20 |
|---|---|---|---|
| **Earned F1, byte listings set to 0** | 0.025 | **0.935** | **0.575** |
| Raw earned F1 | 0.025 | 0.935 | 0.575 |
| Best single memorised layout (necessary bar) | | 0.321 | 0.339 |
| Best memorised layout per idiom | | 0.874 | 0.618 |
| **Exact structure** | 0/20 | **16/20** | **2/20** |
| Endianness | 10/20 (always `le`) | 20/20 | 20/20 |
| Record widths | 0/8 | 8/8 | 6/8 |
| Record count | 0/4 | 4/4 | 3/4 |
| Header field order | n/a | 0/4 | 0/4 |
| Compile / truncated / parse all 8 | 14 / 5 / 8 | 20 / 0 / 20 | 20 / 0 / 19 |
| Byte-listing answers | 7/20, all scoring 0 | 0/20 | 0/20 |

Pass@3 equals pass@1 on both sets: every first answer compiled, so there was nothing to repair.

### Exact matches side by side, with earned F1

| Idiom | Exact, frozen | Exact, varied | F1, frozen | F1, varied |
|---|---|---|---|---|
| fixed_header | 0/4 | 0/4 | 0.676 | 0.393 |
| lp_string | 4/4 | 2/4 (`var_0005`, `var_0007`) | 1.0 | 0.667 |
| count_array | 4/4 | 0/4 | 1.0 | 0.843 |
| tlv_chunks | 4/4 | 0/4 | 1.0 | 0.107 |
| fixed_array | 4/4 | 0/4 | 1.0 | 0.865 |

Per format: `lora_side_by_side.json`. All 16 frozen matches are layouts that occur in training. The two frozen formats whose
layouts do not (`fmt_0001`, `fmt_0002`) are both wrong.

### Reading it

- **Exact matches, varied:** 2, from one idiom. The band needs at least 3 from 2 idioms to be even suggestive.
- **F1, varied:** 0.575 beats the necessary 0.339 but not 0.618, so a per-idiom memoriser could have scored it.
- **F1, frozen:** 0.935 clears 0.20 and 0.321, and also 0.874. The model therefore does more than pick an idiom: it
  chooses the right record width and count for each file. It is still choosing among layouts it has seen.
- **Endianness:** 20/20 on both sets, against 15 needed. A memorised layout cannot supply this. The cue may be simple,
  though: every file is at most 400 bytes, so the high byte of the length field is always 0 or 1.
- **Expression use:** other uses 12/12 frozen, 8/12 varied. Blob sizing 0/13 on both, as expected, and uninformative.
- **`payload_size`** (raw counts, no weight): placed 2 of 3 frozen, 1 of 2 varied. Invented once on frozen and
  twice on varied.

### Noticed after seeing the answers: exploratory, does not change the verdict

- **On 5 varied formats the model beat every training layout.** They are `var_0005`, `0007`, `0012`, `0018` and `0020`, from three
  idioms. It scored 1.0; the best of all 116 training layouts, given the right byte order, scores 0.66 to 0.77
  (`recall_ceiling_varied.json`). It put a `version` byte before the string length, and used a 4-byte `reading` inside
  records. Neither combination occurs in training, though each piece does.
- **It also recites when the bytes disagree.** In all 7 varied arrays where it found the records, it named the fields
  `marker, reading, status`, the training order. No varied format has that order. Boundary F1 cannot see this, and
  exact structure can. In `tlv_chunks`, all four varied formats failed.
- **Overall it is below that ceiling:** 0.575 against 0.708 for the best training layout picked per format with the
  answers in hand.

This suggests limited recombination of known pieces. It is a hypothesis for a new, pre-registered test on fresh formats.
It cannot count as confirmation, because the measure was chosen after reading these answers.

### Limits

4 formats per idiom, one training run, one seed, `xxd` only. The 0.618 bar used only the six most common header layouts, so
it is slightly low.

Raw files: `kaggle_v10/`. Adapter: 161 MB, not committed, SHA-256
`1e0abf858c2423fd1a51ea327ef49f96fa5c28265813a1c7ffe35fc52d5afb58`.
