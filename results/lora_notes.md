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
