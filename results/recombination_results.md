# Recombination test and byte-order probe: results

**Final.**
Kernel `coldread-recombination`, version 1, 2026-12-24. Rules, formats and ceilings were committed first (`7bdab12`):
`recombination_rules.md`. The run was clean: 104 answers, no harness errors, none copied, no byte listings.

**This does not change Gate 3, which failed and stays failed.** It is a separate question on fresh formats.

**Scope:** Part 1 covers `lp_string`, `count_array`, `tlv_chunks` and `fixed_array`. `fixed_header` was not tested, so nothing here
applies to it.

## Main finding: the model adapts widths, but recites order and names

| | Result |
|---|---|
| Adapts a field's width in its familiar position (4-byte `reading`, mid-record) | **7/7** |
| Follows a new field order inside a record (`reading` first) | **0/9** |
| Handles any change to a chunk format | **0/16** |
| Names record fields by position, not by property | **7/7** |

**In those last 7 the meanings are inverted.** In every training array, `marker` was both the first field and the constant one. These
formats pull the two apart: the constant byte comes last. The model puts every boundary in the right place, then calls the
constant byte `status` and the varying one `marker`. Read from the files themselves, the byte it calls `status` holds one value
throughout, and the byte it calls `marker` holds 2 to 4. It followed position, not property. That is a direct
demonstration of positional recitation.

- **It is not limited to those 7.** All 16 arrays in the repeat half were answered `marker, reading, status`, the training order. None
  of them has that order.
- **No threshold affects this.** The names need no score at all. In the first three rows, every success scores exactly 1.0 and
  no failure scores above 0.75.
- **Limits.** Training never separated first from constant, so this shows which of the two the model followed, not that it could not
  have learned the other. The names were a planned measure, but only counts are given, because 7 is one short of the 8 needed for
  a pre-registered reading. The first three rows were grouped after the answers were seen.
- **A related planned check agrees.** `version` and `kind` did change places in training, so only the bytes tell them apart. The model
  named them correctly in 12 of 21 answers (57%). Guessing gives about 50%, and 75% was needed: not shown.

### The other changes
| Change from training | Exceeding the ceiling |
|---|---|
| `version` in front of the string length | 1/2 |
| `kind` between the string length and the text | 0/6 |
| `version` and `kind` in front of a string | 6/8 |
| `version` and `kind` in front of an array | 2/16 |

## The pre-registered band

**16 of 64 formats exceed: the exact minimum for the top band ("recombination") under the corrected floor, and below the
threshold ("suggestive, not sufficient") under the floor as first approved. The band is therefore not load-bearing.**

| Exceeding | Repeat half | New half | Total |
|---|---|---|---|
| lp_string | 1/8 | 6/8 | 7/16 |
| count_array | 3/8 | 1/8 | 4/16 |
| tlv_chunks | 0/8 | 0/8 | 0/16 |
| fixed_array | 4/8 | 1/8 | 5/16 |
| **Total** | **8/32** | **8/32** | **16/64** |
| Floor, as first approved | 4.7 | 7.6 | 12.3 |
| Floor, corrected | 2.1 | 1.0 | 3.1 |

The top band needs 16 in all, 8 in the new half, 3 idioms, 6 distinct layouts, and at least twice the floor. The count reaches the
first two with nothing to spare. It has 3 idioms and 10 layouts. 6 of the 8 in the new half are strings with the same boundaries.
Mean F1 is 0.415, below the mean ceiling of 0.550. (Found later: the manifests of 7 formats here contain a known error. They are pre-registered and not edited. Scoring those boundaries would give 0.421 and leave the 16 unchanged. See `determinability_check.md`.)

### What changed in the floor, and why
The floor asks how often an answer exceeds on a format it was *not* written for. It moves the model's answers between formats of the
same idiom and counts how many still exceed.

| | As first approved | Corrected |
|---|---|---|
| Answers moved from | the 7 other formats in the same half and idiom | the 15 others of the same idiom, in both halves |
| Left out | nothing | formats whose own true grammar would also exceed on the target |
| Answers left per format | 7 | 8 to 15 |
| **Floor for a perfect reader** | **40.1 of 64** | **0** |
| Count needed for the top band (twice the floor) | **80.3 of 64: impossible** | reachable |

**Why the first version was broken.** Many formats share the same boundaries. All 8 new strings, for example, are two one-byte
fields, a length, the text and the rest. A correct answer to one is a correct answer to the other seven, so moving it counts as a
lucky guess when it is not one. Giving all 64 formats their true grammars makes the floor 12.0 in the repeat half and 28.1 in the new
half, 40.1 in all. Twice that is more than 64. **A perfect reader would have been capped at "suggestive"**: the more
often a model was right, the higher the floor rose against it.

**Why both parts of the change were needed.** Leaving out formats that share an answer removes every donor for the new strings, so
donors were also allowed from the other half.

**To check it:** `test_true_answers_pass_the_whole_report` in `tests/test_recombination.py` feeds the true grammars through the
analysis and fails unless the corrected floor is 0 and the first one is above 32, the point where twice the floor passes 64.
The change was committed in `7bdab12`, before the run.

**A limitation of the floor in either version.** It is not a clean null, because it uses the model's own answers. If the model
does recombine, a good answer to a related format carries that over and can exceed on the target as well. The floor then partly
measures the signal it is meant to exclude. The correction removes the clearest cases, not all of them.

## Byte order: right on ordinary files, mechanism unknown
Pre-registered reading: **unresolved**.

| True order | Arm A: said right | Arm B: said right |
|---|---|---|
| Little-endian | 9/10 | **3/10** |
| Big-endian | 10/10 | 9/10 |
| Total | 19/20 | **12/20** |

- **Arm A** rules out only the strict rule "the byte that is only ever 0 or 1 is the high one". Two other shortcuts also score 20/20 there.
- **Arm B** needed 15 to show inference and 5 or fewer to show a cue. 12 is neither. Always answering one order scores 10.
- **It is not a simple shortcut either.** Each shortcut tested scores 0 on arm B. The model mostly said big-endian (16 of 20),
  which no such rule explains. (Exploratory.)
- **What can still be claimed:** the model gives the right byte order on ordinary files, 20/20 on both earlier sets.
  **What cannot:** that it infers this by matching the field to the file size.
- The arm B files are also unlike training in size, so confusion remains a possible cause.

## Files
`kaggle_recombination_v1/` (raw answers, log, report), `recombination_results.json` (every format), `recombination_formats.json`
(ceilings). Push 12 of 15.
