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
