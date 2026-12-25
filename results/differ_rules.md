# Non-ML differ baseline: rules, fixed before the first run

**Question:** what does a scripted heuristic with no machine learning score on the same formats?

This file, the code and the hashes below were committed before the differ had been run on any scored format.

## What it sees
The bytes of the 8 sample files of one format, and so their sizes. Not the true grammar, the manifest, the idiom, the prompt or any model answer.
Its only input is a list of byte strings (`infer(files)` in `src/coldread/differ.py`).

## Heuristics
1. **Constancy mask.** Align the samples from offset 0. Each byte position is constant, few-valued (at most 4 values, or at most 16 with at least
   8 instances per value) or free. Field boundaries fall where that changes. Neighbouring few-valued bytes are separate fields unless
   one decides the other. A leading printable constant run is a signature.
2. **Size fields.** Widths 1, 2 and 4 in both byte orders: the value equals the file size less a fixed constant. If the constant points
   past the field, the measured data starts there. Byte order is taken from these fields.
3. **Counts.** `value * k + c` equals the file size in every sample; or some byte of a k-byte record is constant for exactly as many
   records as the value says, so that arrays followed by other data are found too.
4. **Strings.** A length followed by that many printable characters, where the printable run stops there.
5. **Added while writing it:** chunks (following tag-length-value headers lands exactly on the end of every file); fixed arrays (a constant byte
   recurring at a fixed distance); record and chunk fields cut by pooling all instances and applying heuristic 1; up to 4 bytes allowed between a
   length or count and its data; the same mask applied again to whatever follows a variable region.

Order of preference: chunks, counted records, string, fixed array, plain header.

## Scoring
It writes one `.ksy` per format, and that goes through the same `score_grammar` as every model answer: compile, sandbox, all 8 samples must parse, leaf
spans, tiling collapse only, giveaways removed from both sides, repeated bare `u1` as one block. Byte listings score 0, as for the LoRA arm.
Sets: frozen 20, varied 20, and the 64 recombination formats (Part 1). No special-casing. Reported per set and per idiom.
A crash on a format scores 0 and is not fixed.

## Reading, by mean earned F1 on the varied 20
| Differ | Meaning |
|---|---|
| **0.575 or more** | LoRA fine-tuning gave no measurable advantage over a dumb heuristic off-distribution. That becomes the headline finding of the whole project, above the memorization result. |
| **0.40 to 0.575** | The fine-tune's off-distribution advantage is marginal and must be reported as marginal. |
| **below 0.40** | The task has a real floor, and the LoRA number means more than it currently appears to. |

For comparison, LoRA scored 0.935 (frozen), 0.575 (varied) and 0.415 (recombination).
It is run once. No heuristic is added or tuned after a score is seen.

## Stated in advance: the author was not blind
The differ was written by the same author as the generator, who knows its five idioms. The heuristics are generic and use no field names,
magic values, fixed widths or field orders from the generator, but the choice of what to look for (chunks, counted records, fixed arrays) was
made knowing such things occur. So a high score shows that these formats yield to a hand-written script by someone who knows the usual
conventions, not that any script would do. The LoRA model had 600 training examples from the same generator, so it was not blind either.
This does not change the bands.

It was developed only on hand-made toy files (`tests/test_differ.py`). It was not run on training or development formats.

## Hashes (SHA-256)
- `src/coldread/differ.py`: `e477796e8d1e307ff306f0209e46d523207f3fd9868ec5e0241381ea5207b7d1`
- `src/coldread/score.py`: `a42809f756209abe048d2da915789fb02e269613b88488ac46de532cc6d22d44`
- `src/coldread/compile.py`: `c6e164fe2463869a2ad4f8765b4e9cead14206a295bf282f4b965515823ee907`
- `src/coldread/sandbox.py`: `a610c6781b7766c6577cd807ce452f75b5ab4461eb4602d68747ab110e362aea`
- `src/coldread/pilot.py`: `6f5829bcb9ba66998b111d69adb5fc8e0dac183b41fa8c68abf39560656c728c`
- `scripts/differ_run.py`: `b61bd054823a6b253e19b96534b06dc3c9683d576f2a4921ff338ae8138a7092`
- `tests/test_differ.py`: `968e8d8f95875033cd0c90ad530f569cb8423b18c5f7b467fea6a532abf9c94f`
- Formats: `FORMATS_SHA256`, `VARIED_FORMATS_SHA256` and `RECOMBINATION_SHA256["part1"]` in `src/coldread/__init__.py`, checked by the runner.
