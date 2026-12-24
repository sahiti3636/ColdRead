# Recombination test and byte-order probe: results

Kernel `coldread-recombination`, version 1, 2026-12-24. Rules, formats and ceilings were committed first (`7bdab12`):
`recombination_rules.md`. The run was clean: 104 answers, no harness errors, none copied, no byte listings.

**This does not change Gate 3, which failed and stays failed.** It is a separate question on fresh formats.

## Summary
| Question | Pre-registered reading | Measured |
|---|---|---|
| Part 1: does the model recombine? | **recombination**, at the exact minimum | 16 of 64 exceed (16 needed), 8 in the new half (8 needed) |
| Part 2: is byte order inferred? | **unresolved** | arm A 19/20, arm B 12/20 |

**Scope:** Part 1 covers `lp_string`, `count_array`, `tlv_chunks` and `fixed_array`. `fixed_header` was not tested.

## Part 1: recombination, narrowly

| | Repeat half | New half | Needed |
|---|---|---|---|
| Exceeding | 8/32 | 8/32 | 16 in all, 8 new |
| lp_string | 1/8 | 6/8 | |
| count_array | 3/8 | 1/8 | |
| tlv_chunks | 0/8 | 0/8 | |
| fixed_array | 4/8 | 1/8 | |
| Answer-swap floor | 2.1 | 1.0 | at most half the count |

They come from 3 idioms and 10 distinct layouts (3 and 6 needed). Mean F1 is 0.415, below the mean ceiling of 0.550.

### How much weight this can carry
- **There is no slack.** One fewer exceeding format in either half would have dropped the reading to a lower band.
- **The band depends on the floor that was corrected after approval.** With the floor as first approved, the expectation is 12.3, and
  16 is not twice that, so the reading would be "suggestive, not sufficient". That floor could not work: a perfect reader
  would also have been capped at "suggestive". The change was committed before any answer existed, but the verdict turns on it.
- **The margin does not matter.** All 16 score exactly 1.0, and no other answer scores above 0.75.
- **The new half rests on strings.** 6 of its 8 are strings with the same boundaries. The other three idioms give 2 of 24.

### What the model can and cannot vary (looked at afterwards, exploratory)
| Change from training | Exceeding |
|---|---|
| 4-byte `reading` in the middle of a record, where training has it | **7/7** |
| `reading` moved to the front of the record | **0/9** |
| `version` in front of the string length | 1/2 |
| `kind` between the string length and the text | 0/6 |
| `version` and `kind` in front of a string | 6/8 |
| `version` and `kind` in front of an array | 2/16 |
| Any change to chunks | 0/16 |

The model fits new widths into a familiar arrangement and can put familiar header fields in front of a string. It never
followed a new field order inside a record or chunk: it wrote the training order instead.

### Boundaries right, meanings recited?
- **Record names: 7 recited, 0 follow the bytes, 0 other.** Below the threshold of 8, so counts only and no reading.
- **`version` against `kind`: 12 of 21 right (57%). Not shown** (75% needed). Guessing the order gives about 50%.

In all 7 of those arrays the boundaries are perfect, and the constant byte is called `status` while the changing one is called `marker`.

## Part 2: byte order is unresolved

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
