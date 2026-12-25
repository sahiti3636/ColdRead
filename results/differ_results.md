# Non-ML differ baseline: results

**A script with no machine learning scores 0.949 on the 20 formats with unseen layouts. The fine-tuned model scores 0.575.**

**With every generator-informed heuristic deleted, the script scores 0.889** (`differ_generic_results.md`). 0.949 answers whether the structure is recoverable at all. 0.889 answers whether an
uninformed engineer would have beaten the model. The other two sets: 0.970 full and 0.736 generic (frozen), 0.996 and 0.922 (recombination). Everything below is about the full version.

Pre-registered reading (0.575 or more): **LoRA fine-tuning gave no measurable advantage over a dumb heuristic off-distribution. This
is the headline finding of the project, above the memorization result.** The script did not just reach the line: it is 0.374 above the model.

Rules, code and hashes were committed first (`differ_rules.md`, commit `ae3bae4`). It was then run once, on 2026-12-25, in Docker. Nothing
was changed after a score was seen.

## Scores
Mean earned F1, byte listings set to 0. Neither arm has any byte listings on these sets.

| Set | Differ | LoRA | Formats at F1 1.0: differ | LoRA | Differ better / LoRA better / equal |
|---|---|---|---|---|---|
| Frozen 20 (18 layouts in training) | **0.970** | 0.935 | 19 | 17 | 2 / 1 / 17 |
| **Varied 20 (0 in training)** | **0.949** | 0.575 | 18 | 8 | 12 / 1 / 7 |
| Recombination 64 | **0.996** | 0.415 | 62 | 16 | 48 / 1 / 15 |

F1 1.0 means every scored boundary is right. It is looser than the "exact structure" measure in `lora_notes.md`, which also checks how fields
are used.

| Idiom | Frozen: differ | LoRA | Varied: differ | LoRA | Recombination: differ | LoRA |
|---|---|---|---|---|---|---|
| fixed_header | 0.850 | 0.676 | 0.893 | 0.393 | not in this set | |
| lp_string | 1.000 | 1.000 | 0.850 | 0.667 | 1.000 | 0.645 |
| count_array | 1.000 | 1.000 | 1.000 | 0.843 | 1.000 | 0.442 |
| tlv_chunks | 1.000 | 1.000 | 1.000 | 0.107 | 1.000 | 0.112 |
| fixed_array | 1.000 | 1.000 | 1.000 | 0.865 | 0.983 | 0.462 |

All 104 grammars compiled and parsed every sample. The byte order was right on all 104. Each format took under 0.1 seconds.

## Where the model recited, the script mostly reads the bytes
The groups come from `recombination_results.md`. Comparing the differ on them was not pre-registered.

| Change from training | LoRA | Differ |
|---|---|---|
| A wider field in its familiar position | 7/7 | 6/7 |
| A new field order inside a record | 0/9 | 8/9 |
| A changed chunk format | 0/16 | 16/16 |

## What it gets wrong
Five formats, left as they are:
- `fmt_0003`, `var_0003`: a two-byte `flags` field is read as two one-byte fields.
- `var_0005`: the string is missed. By chance the byte after the text is also printable in 6 of 8 samples, and the rule wants a clean stop in at least 3.
  With random bytes that has about a 3.4% chance per format.
- `rep_0026`, `rep_0031`: a `status` byte with few values is mistaken for a record count.

**An unreliable rule:** two neighbouring few-valued bytes are joined when one decides the other. It is right on 3 of the 5 two-byte `flags` fields, and in two of those (`fmt_0004`, `var_0001`)
the hint is weak and the right answer is luck. That luck adds nothing to the scores, because the manifests forgive any split there. See `determinability_check.md`.

**Known error in the manifests:** 7 boundaries in the recombination set are wrongly called undeterminable. They are not edited, because they are pre-registered. Scoring them would leave
the full differ at 0.996, and move the generic one from 0.922 to 0.918 and LoRA from 0.415 to 0.421.

## What this does and does not mean
- **The task is solvable from these bytes.** So the model's low scores are not caused by missing information.
- **The author was not blind.** The differ was written by the author of the generator, who knew that chunks, counted records and fixed arrays occur. It
  uses no names, widths or orders from the generator, but some of its heuristics do rely on knowing it. Without those it scores 0.889. The LoRA
  model had 600 training examples from the same generator.
- **It says nothing about real formats.** The five idioms are clean, and each file holds one. Compression, checksums, nesting and
  offsets would break most of these heuristics.
- **It scores boundaries only.** The differ gives no field names or meanings.
- **It says nothing about larger models or longer training.** Neither was tried.
- **It is a small sample:** 20 varied formats, 4 per idiom.

## Checks
- The true grammars scored 1.0 on all 104 formats in the same run, and all three format hashes matched.
- The differ is passed a list of byte strings and nothing else. The manifest is read only after it has answered.
- Raw output, including every grammar: `differ_results.json`. Development used only the toy files in `tests/test_differ.py`.
