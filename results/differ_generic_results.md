# Generic-only differ: results

**With every generator-informed heuristic deleted, the script scores 0.889 on the 20 formats with unseen layouts. The full script scores 0.949 and the fine-tuned model 0.575.**

Pre-registered reading (0.575 or more): **the conclusion holds without generator knowledge. The blindness caveat becomes a note about magnitude, not about the finding.**

The two numbers answer different questions, and neither replaces the other:
- **0.949, full:** is the structure recoverable at all?
- **0.889, generic only:** would an uninformed engineer have beaten the model?

The classification (`differ_generic_rules.md`, commit `999f917`) came before the code, and the code and hashes (`55a0bd0`) before the only run, on 2026-12-25. Nothing was changed after a score was seen.

## Scores
Mean earned F1, byte listings set to 0.

| Set | Full | Generic only | LoRA | Generic better / LoRA better / equal |
|---|---|---|---|---|
| Frozen 20 (18 layouts in training) | 0.970 | **0.736** | 0.935 | 1 / 7 / 12 |
| **Varied 20 (0 in training)** | 0.949 | **0.889** | 0.575 | 12 / 1 / 7 |
| Recombination 64 | 0.996 | **0.922** | 0.415 | 47 / 5 / 12 |

| Idiom | Frozen: full | generic | LoRA | Varied: full | generic | LoRA | Recombination: full | generic | LoRA |
|---|---|---|---|---|---|---|---|---|---|
| fixed_header | 0.850 | 0.743 | 0.676 | 0.893 | 0.893 | 0.393 | not in this set | | |
| lp_string | 1.000 | 1.000 | 1.000 | 0.850 | 0.683 | 0.667 | 1.000 | 0.875 | 0.645 |
| count_array | 1.000 | 0.936 | 1.000 | 1.000 | 0.866 | 0.843 | 1.000 | 0.818 | 0.442 |
| tlv_chunks | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.107 | 1.000 | 1.000 | 0.112 |
| fixed_array | 1.000 | **0.000** | 1.000 | 1.000 | 1.000 | 0.865 | 0.983 | 0.995 | 0.462 |

All 104 grammars compiled and parsed every sample.

## What counts against it
- **On trained layouts it loses to the model,** 0.736 to 0.935. All four frozen fixed arrays score 0: their records are all single bytes, so the script writes a long run of numbered one-byte fields, and
  the byte-listing rule zeroes that. Without the rule it would score 0.936. The rule applies to every arm, so 0.736 is the score. One recombination format (`new_0010`) is zeroed the same way.
- **On the varied fixed arrays it scores 1.0 without noticing the repeat.** It lists every field of every record, one by one. The boundaries are right, but it has not found an array. The listing rule does not fire
  because two- and four-byte fields interrupt the runs of single bytes. This was expected before the run (see the rules).
- **How much rests on those two calls, on the varied set:**

| | Varied 20 |
|---|---|
| As pre-registered | **0.889** |
| Chunk formats set to 0 (the closest call; promised in the rules) | 0.689 |
| Fixed arrays set to 0 instead (added after the run) | 0.689 |
| Both set to 0 (added after the run) | 0.489 |

Either one alone leaves the script above the model. Taking both away puts it below 0.575. These figures set the script's scores to 0 but leave the model's alone, so they are lower limits and not fair comparisons.

## What the deleted knowledge was worth
0.060 on the varied set, from three formats: `var_0006` and `var_0008` (a byte between the length and the text) and `var_0010` (a counted array followed by other data).
On the recombination set it is 0.074: strings with that same extra byte, and counted arrays followed by other data.

| Change from training (not pre-registered) | LoRA | Full | Generic only |
|---|---|---|---|
| A wider field in its familiar position | 7/7 | 6/7 | 4/7 |
| A new field order inside a record | 0/9 | 8/9 | 7/9 |
| A changed chunk format | 0/16 | 16/16 | 16/16 |

## Blind check of the classification
Run by the project owner after the results were in. Two independent engineers were each given eight heuristics, unlabelled, and asked whether each was generic or specialized to one generator. They saw
no scores and were not told that anything depended on the answer. H1 to H8 are the numbers on their list. H5 to H8 are heuristics the ablation deleted.

| | This ablation | The two engineers |
|---|---|---|
| H4, chunks found by following lengths to the end of the file | kept | both: generic |
| H5 | deleted | both: would keep it |
| H6 | deleted | split |
| H7 | deleted | split |
| H8 | deleted | both: specialized. One called it the clearest tell in the set |

- **Two disagreements:** they disagreed with each other on H6 and H7. Both also disagreed with this ablation on H5, always in the direction of keeping more.
- **What it shows:** the line drawn here was stricter than either of theirs, so 0.889 is a conservative figure and not one tuned upward. Versions using their lines were not run, so no score is given for them.

**Why chunks are generic.** Both engineers gave the same reason, and it is stronger than the appeal to PNG and RIFF in the rules file: the heuristic confirms itself. Following the lengths either lands exactly on the end of
all 8 files, or it breaks down within two or three units. The file-size test (H2) works the same way. This suggests a better question than "is the structure common?": does the
heuristic carry its own confirmation? That argument came after the run. The rules file still gives the original one, and is not edited.

**A caveat they raised, which does not apply to the code.** Both noted that H4, as described to them, fixes a one-byte tag and a one-byte length, which hints at knowing the widths. Both forgave it, because trying
widths and keeping what verifies would lead to the same place. That is what the code does: `find_chunks` tries tags of 0 to 4 bytes, lengths of 1, 2 and 4 bytes, and both byte orders. The description they saw was narrower than
the implementation. Its real limits are a tag of at most 4 bytes and chunks that run to the end of the file.

## Limits
- The same author classified the heuristics, and had already seen the full script's scores. The blind check above suggests that an outsider would have deleted less.
- Deleting code removes knowledge the script states, not everything its author knew. Limits such as the 64-byte header window and the cut-off of 4 values were kept.
- The limits in `differ_results.md` apply here too: five clean idioms, no real formats, 4 formats per idiom.

Raw output: `differ_generic_results.json`. `tests/test_differ_generic.py` fails if the ablation contains any line beyond the few that close gaps left by deletions.
