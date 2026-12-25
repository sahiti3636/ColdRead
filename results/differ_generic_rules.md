# Generic-only differ: classification and rules, fixed before any code

The full differ scored 0.949 on the varied 20, but its author knew the generator. This ablation deletes every heuristic that relies on that knowledge.

**Test for each heuristic:** could someone who has never seen this generator have written it, knowing only that binary formats commonly hold signatures, length prefixes, counts and
strings? What matters is whether the implementation encodes how *this* generator lays things out, not whether the structure is exotic.

This file was committed before the ablation's code existed. The author has seen the full differ's scores and misses, so the classification is not blind to those. No heuristic was scored separately.

## Deleted: generator-informed

| Heuristic | Why |
|---|---|
| **Counted records found by a constant byte** (a byte of the record that never changes, for exactly as many records as the count says) | It detects the generator's `marker`. Every generated record has one constant byte, placed there to make the stride visible. Most real records have none, so an outsider would not make it the evidence for an array. |
| **Fixed arrays found by a recurring constant byte**, with the phase search that places the record around it | The same `marker` assumption. "A fixed number of records, with no count anywhere" is also one of the generator's five shapes and not on the outsider's list. |
| **The guard against counts inside a running pattern** | It exists only to support the two above. |
| **Joining two few-valued bytes when one decides the other** | Written with the generator's two-byte `flags` in mind. They hold one set bit, so each byte decides the other. An outsider has no reason to expect that. |
| **A gap of up to 4 bytes between a length or count and its data** | The varied strings put `kind` between the length and the text, and the author knew it. An outsider would expect the data to follow the length directly. |

## Kept: generic

| Heuristic | Why |
|---|---|
| Constancy mask, with boundaries where it changes | The first thing anyone does with several samples of one format. |
| Few-valued bytes (at most 4 values) as a third class | Enum and flag bytes are everywhere. The cut-off of 4 matches the generator's largest enum, which is a fair objection, but it barely matters: 8 random bytes show 5 or fewer distinct values about once in 16,000 times, so 4 and 5 treat random data alike. |
| Printable leading bytes as a signature | Common in real formats. |
| Size fields: file size less a constant, widths 1, 2 and 4, both byte orders | A length prefix. Nothing specific to the generator. |
| Counts where `value * k + c` is the file size in every sample | A count prefix, tested by arithmetic alone. Any stride from 2 to 32. |
| A length followed by that many printable characters | A length-prefixed string. |
| **Chunks: following length fields lands exactly on the end of every file** | **The closest call.** Tag-length-value to the end of the file is how PNG, RIFF and many network protocols work, and it is a length prefix applied repeatedly. The code tries tags of 0 to 4 bytes, three length widths, both byte orders, lengths that include their own header, and trailers. The generator uses one-byte lengths, no trailers and no self-counting lengths. |
| Pooling all instances of a record or chunk before applying the mask | Follows from having found the repeat. |
| Applying the mask again after a variable region | The same mask on realigned data. |
| Runs of 1, 2 or 4 free bytes as integers; the remainder as one block | Ordinary integer sizes. |

**How the closest call will be reported.** Chunks decide 4 of the 20 varied formats. Beside the result I will state the mean with all chunk formats set to 0, which is the least the score could be if chunks were classed the other way.

**Expected in advance.** Deleting fixed-array detection may cost little. Records at fixed offsets look the same in every file, so the constancy mask can cut them field by field without
noticing a repeat. Counted arrays followed by other data should suffer most.

## The ablation is a strict subset
`src/coldread/differ_generic.py` will be `differ.py` with those parts deleted. Every threshold, limit and search order that survives stays the same, and nothing is added to compensate.
A test will compare the two files and fail if the generic one contains any line beyond the few needed to close the gaps left by the deletions.

## Scoring
Identical to the full differ: same runner, same scorer, same three sets, per idiom. Run once. A crash scores 0 and is not fixed.

## Reading, by mean earned F1 on the varied 20

| Generic-only | Meaning |
|---|---|
| **0.575 or more** | The conclusion holds without generator knowledge. The blindness caveat becomes a note about magnitude, not about the finding. |
| **0.40 to 0.575** | The baseline's advantage depends partly on knowing the format family, and the headline must be stated that way explicitly. |
| **below 0.40** | Generator knowledge is doing most of the work. 0.949 is reported as an upper bound, with the generic number beside it as the honest comparison. |

**Both numbers are reported everywhere.** They answer different questions. 0.949: is the structure recoverable at all? The generic number: would an uninformed engineer have beaten the model?
If the result is unflattering, it stands.

## Hashes (SHA-256), added with the code and before the run
- `src/coldread/differ_generic.py`: `f916b95395271f759a5f580a16e0dd8b4f41cf51ef861c217a3ba115a9f9cf78`
- `src/coldread/differ.py`: `e477796e8d1e307ff306f0209e46d523207f3fd9868ec5e0241381ea5207b7d1`
- `src/coldread/score.py`: `a42809f756209abe048d2da915789fb02e269613b88488ac46de532cc6d22d44`
- `scripts/differ_generic_run.py`: `adfdc5a4652e5941e6236a47c9446f4a8bb72b7326c3b0bdec50a09462cc08e2`
- `scripts/differ_run.py`: `b61bd054823a6b253e19b96534b06dc3c9683d576f2a4921ff338ae8138a7092`
- `tests/test_differ_generic.py`: `78af4cba785a295fe89a3b6eb998da09b821f4cfced38ee99b9d20407f3e4988`
