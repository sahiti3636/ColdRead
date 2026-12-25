# Do the manifests and the differ agree on what the bytes determine?

**Status: open. C is not empty, so nothing has been changed and the generic-only ablation has not been started.**

The manifests claim which leaves the samples determine (brief 4.6, 4.7). The differ tests that claim. 104 formats, 669 leaves (field definitions).
"Recovered" means the differ's own spans, before any collapse, contain every instance of the leaf in all 8 samples.

| | Leaves | Formats |
|---|---|---|
| Recovered, manifest says determinable | 602 | |
| **A.** Missed, flagged | 3 | `new_0028`, `rep_0026`, `rep_0031` |
| **B.** Missed, manifest says determinable | 11 | `fmt_0003`, `var_0003`, `var_0005`, `rep_0026`, `rep_0031` |
| **C.** Recovered, flagged | **53** | below |

B is the differ's five known failures. In `var_0005`, `rep_0026` and `rep_0031` the blob is lost too.

## C splits in two
**35 leaves: no conflict.** These are free 2- or 4-byte integers (33 `reading`, 2 `value`), flagged only because their inside could be split. The manifest says their
outer edges are determinable, and those are what the differ found. Writing `u4` rather than two `u2` is the differ's convention, not something it read. Full list: `determinability_check.json`.

**18 leaves in 9 formats: a real conflict.** The manifest says the boundary between two fields cannot be determined and merges them. The differ drew all 9 boundaries,
in the right place in all 8 samples.

| Boundary | Formats | Which is wrong |
|---|---|---|
| `kind` / first chunk `tag` | `new_0018`, `new_0022`, `new_0023`, `new_0024` | **Manifest** |
| `version` / first record `marker` | `new_0027`, `new_0028`, `new_0032` | **Manifest** |
| `flags` / `kind` | `fmt_0004`, `var_0001` | **Neither clearly.** The differ made a guess that came out right |

These are all the undeterminable boundaries in the three sets.

## One case by hand: `new_0018`, sample 00 (75 bytes)

```
offset  0  1  2  3   4  5   6   7   8   9   10 ... 18   19  20   21 ... 48   49  50   51 ... 74
       4a 49 4d 43  00 4b  04  02  15  09   9 bytes     0e  1c   28 bytes    18  18   24 bytes
```
- Bytes 4-5: `00 4b` = 75, the file size.
- Byte 9: `09`. Nine bytes on is byte 19.
- Byte 20: `1c` = 28. That runs from 21 to 48, so the next chunk starts at 49.
- Byte 50: `18` = 24. That runs from 51 to 74, the exact end of the file.

Between the end of one payload and the next length there is exactly **one** byte (19, then 49). So a chunk header is one byte and a length. The first length is at 9, so the
first chunk starts at **8**, and byte 7 is outside the chunks. The same chain ends exactly at the end of all 8 files.
The values agree: byte 8 holds `15`, `18` or `0e`, and `0e` and `18` come back at 19 and 49. Byte 7 holds `02`, `06` or `08`.

**The manifest is wrong.** Its test looks only at the two neighbouring fields. Both have 4 or fewer values and neither is constant or anchored, so none of its four conditions fires.
It has no condition for "this field starts a repeating unit". Condition 4 covers where a measured region ends, not where the first unit begins.

The `version` / `marker` cases have the same cause. Both bytes are constant, so comparing them shows nothing, but the marker recurs at a fixed distance and is preceded by other values each later time.

**`flags` / `kind` is different.** The differ joins two bytes when one decides the other. In `fmt_0004` the two `flags` bytes are `00 01` four times and `40 00` four times, a pattern two
unrelated two-valued bytes would show by chance about 3% of the time (2 in 70). In `var_0001` it rests on a single sample (`00 20` once, `10 00` seven times). The same rule gets the `flags` fields of `fmt_0003` and `var_0003` wrong. That is
a hint, not a determination, so the manifest is defensible.

## Effect on scores, if these boundaries were scored
Flagged leaves are not left out of the earned set. The two fields are merged and count as **one** earned leaf instead of two, so the error is in the number of leaves. Computed in memory only
(`scripts/determinability_whatif.py`):

| Mean earned F1 | Now | 7 clear cases split | All 9 split |
|---|---|---|---|
| LoRA, frozen 20 | 0.935 | 0.935 | 0.946 |
| **LoRA, varied 20** | **0.575** | **0.575** | 0.573 |
| Memorization ceiling, varied 20 | 0.618 | 0.618 | 0.593 |
| LoRA, recombination 64 | 0.415 | 0.421 | 0.421 |
| Differ, all three sets | 0.970 / 0.949 / 0.996 | same | same |

The 7 clear cases are all in the recombination set, so no frozen or varied score moves. The 16-of-64 count does not change either: of the 7, only `new_0028` exceeds its ceiling, before and after.
Not recomputed: prompt-only runs and the other floors. They use the frozen and varied sets, so only the two `flags` cases could affect them.

## Why strings score 0.850 on the varied set
**Neither explanation fits: it is one unlucky format out of four.** The scores are 1, 1, 1 and 0.4.

- **Not leaf arithmetic.** Varied strings have three earned leaves, not two, because each adds a `version` or `kind`. In `var_0005` the differ lost two of the three and added one false span:
  precision 1/2, recall 1/3, F1 0.4. Keeping one leaf of three softens the loss: the same failure in a long array would score lower.
- **Not harder in general.** The differ gets 23 of 24 strings fully right across the three sets.
- **What happened:** the rule wants the byte after the text to be unprintable in at least 3 of 8 samples. Here it was in 2. With random bytes that happens about 3.4% of the time, or 0.8 times in 24 formats.
  So strings do carry a small built-in risk, and with 4 formats per idiom one hit costs 0.15.
