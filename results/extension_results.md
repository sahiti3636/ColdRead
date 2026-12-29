# Extension: results

Read by the [rules committed before any answer](extension_rules.md). All scores are boundary F1 with the corrected key, byte listings 0; the original key gives the
same numbers on every set here. Full tables: [replay/tables.md](replay/tables.md), readings: [replay/extension.json](replay/extension.json).

**Parts A, B and D are complete: 588 of 588 answers, no failures. Part C has 17 of its 22 runs,** including every run its planned readings need. All 15 Kaggle pushes are used.
Gate 3 stays failed.

## Part A: five arms of the 7B model

| Arm | Wide (68 layouts) | Unseen layouts (20) | Real formats (8) | Copied a shown example, wide |
|---|---|---|---|---|
| Frozen one-shot prompt | 0.039 | 0.020 | 0.000 | |
| 3 random solved examples | 0.029 | 0.066 | 0.013 | 13 of 68 |
| 3 retrieved solved examples | 0.086 | 0.219 | 0.015 | 24 of 68 |
| LoRA (version 10) | **0.283** | **0.575** | 0.010 | |
| LoRA with retrieved examples | 0.241 | 0.474 | 0.049 | 21 of 68 |
| *Best recited training layout per family* | *0.436* | *0.618* | | |
| *Script, generic parts only* | *0.608* | *0.889* | *0.138* | |
| *Script, full* | *0.812* | *0.949* | *0.186* | |

| Planned comparison on `wide` | Difference | 95% interval | Reading |
|---|---|---|---|
| Retrieved − random | +0.057 | +0.019 to +0.098 | **Retrieval helps**, by the rule |
| Retrieved − frozen prompt | +0.047 | +0.003 to +0.092 | higher |
| Random − frozen prompt | −0.010 | −0.043 to +0.021 | no difference shown |
| LoRA − frozen prompt | +0.244 | +0.178 to +0.312 | higher |
| LoRA with retrieval − LoRA | −0.042 | −0.105 to +0.018 | no difference shown |
| LoRA − retrieved | +0.197 | +0.130 to +0.266 | higher |
| LoRA − generic script | −0.325 | −0.431 to −0.216 | lower |
| LoRA − full script | −0.529 | −0.617 to −0.438 | lower |

- **Retrieval's gain is real by the rule and small in size.** 0.086 is far below what reciting one layout per family would earn. No retrieval answer on `wide` had the right
  structure, and about a third copied a shown example's structure. On the 20 unseen layouts retrieved − random is +0.153, but the interval includes 0 (−0.020 to +0.360).
- **The LoRA model does worse on more varied layouts:** 0.283 here against 0.575 on the first 20 unseen ones. It gets 2 of 68 structures exactly right, names ignored.
- **No model arm gets above 0.05 on real formats.** With 8 formats, differences between the model arms there mean little.
- LoRA was trained without examples in its prompt, so LoRA with retrieval is outside its training distribution.

### Prompt lengths
Added after a review. Prompt tokens, mean and range. Random and retrieved prompts both hold 3 solved examples with 3 files each, and every arm may write 1,024 tokens.

| Prompt | Wide | Unseen layouts | Real formats |
|---|---|---|---|
| One example (frozen prompt, LoRA) | 6,824 (5,928–7,753) | 6,732 (5,948–7,479) | 7,204 (2,977–15,915) |
| 3 random examples | 10,995 (9,534–12,291) | 10,847 (9,853–11,936) | 11,568 (7,506–19,775) |
| 3 retrieved examples (also LoRA with retrieval) | 10,930 (9,451–12,659) | 10,850 (9,981–11,946) | 11,206 (6,865–20,262) |

- **Random and retrieved were matched by example count, not by tokens.** On `wide` the averages differ by 65 tokens (0.6%). Single formats differ more, by 475 on average and up to 2,065 either way.
  The retrieved prompt was the longer one in 27 of 68, so extra length does not explain its higher score.
- Prompts with 3 examples are about 60% longer than the one-example prompt, so comparisons between those two change length as well as content.

## Part B: order and width

| Group (7B LoRA) | Formats | Mean |
|---|---|---|
| Trained layout | 6 | 1.000 |
| New width | 6 | 0.833 |
| New order, width 2 | 12 | 0.313 |
| New order and width | 12 | 0.671 |
| Reserved combination | 12 | 0.645 |

New width − new order: +0.520 (+0.362 to +0.714). **Reading: confirmed.** The adapter fits a new width into the layout it knows and does not follow a new field order.
Limits: three distinct layouts in each of the two groups, one adapter, one seed.

**Exploratory, and a weakness in the design.** The adapter used the training order `marker, reading, status` in 46 of 48 answers. The order `status, reading, marker` cuts the bytes in exactly
the same places, so reciting scores 1.0 on it with the meanings of two fields swapped. Half of the last two groups in the table is that order, which is why they look better
than "new order". The planned comparison does not contain it. Split up:

| Order | Width 2 | Width 4 |
|---|---|---|
| marker, reading, status (trained) | 1.000 | 0.833 |
| status, reading, marker (same cuts) | 1.000 | 1.000 |
| reading, marker, status | 0.342 | 0.341 |
| reading, status, marker | 0.284 | 0.290 |

## Part C: training sweep on small models

These are results about Qwen2.5-Coder-1.5B and Granite 3.3 2B, not the 7B model. 17 of 22 runs are complete, including all three seeds of the four planned arms.
Mean of three seeds, lowest and highest in brackets:

| Trained on | Trained layout | New width | New order | New order and width | Reserved combination | Wide |
|---|---|---|---|---|---|---|
| base | 0.949 (0.919–0.986) | 0.542 (0.535–0.545) | 0.272 (0.157–0.372) | 0.321 (0.261–0.419) | 0.502 (0.453–0.539) | 0.267 (0.245–0.281) |
| order varied | 0.651 (0.537–0.781) | 0.429 (0.416–0.437) | **0.888** (0.848–0.938) | 0.353 (0.320–0.393) | 0.451 (0.384–0.509) | 0.291 (0.251–0.334) |
| width varied | 0.975 (0.955–1.000) | **0.980** (0.970–1.000) | 0.229 (0.220–0.245) | 0.592 (0.585–0.606) | 0.542 (0.481–0.581) | 0.254 (0.235–0.289) |
| both varied | 0.959 (0.877–1.000) | 0.992 (0.976–1.000) | 0.835 (0.705–0.935) | 0.888 (0.820–0.985) | 0.674 (0.450–0.945) | 0.272 (0.209–0.315) |

| Planned question | Seeds 1, 2, 3 | Reading |
|---|---|---|
| Does varying order help on new orders? (order − base, needs 0.20 and all positive) | +0.720, +0.567, +0.560 | **Helps** |
| Does varying width help on new widths? (width − base, same rule) | +0.425, +0.425, +0.465 | **Helps** |
| Do the two combine? (`both` on reserved combinations, needs a mean of 0.80) | 0.628, 0.450, 0.945 | **Not shown to combine** |

- **Reciting the field order is largely a product of the training data, at least at 1.5B.** The order the base arm gets wrong is learned once training varies it. "New order" here means new to the base arm;
  the `order` arm trained on those two orders, in other formats.
- **It learns what it is shown and little more.** Varying one thing does not help with the other, and no arm does better on `wide`: all four are between 0.25 and 0.29, against 0.608 for the generic script.
- **Varying order alone costs accuracy on the trained layout,** 0.651 against 0.949. Varying both does not.
- **Combining depends heavily on the seed.** Half of the reserved group is `status, reading, marker`, which reciting gets right (Part B). The half that tests combining (`reading, status, marker` at width 4,
  exploratory) gives 0.727, 0.284 and 1.000, mean 0.670. The reading would be the same.

One seed each, so descriptive only:

| Run | Trained layout | New width | New order | Wide |
|---|---|---|---|---|
| base, seed 1, for comparison | 0.919 | 0.545 | 0.157 | 0.273 |
| Adapter rank 4 instead of 16 | 0.938 | 0.574 | 0.433 | 0.294 |
| Targets that use `payload_size` | 0.983 | 0.535 | 0.178 | 0.224 |
| Granite 3.3 2B | 0.811 | 0.604 | 0.422 | 0.249 |

- Both small models score 0 untrained.
- With targets that size the last region from `payload_size`, the model did so in 7 of 15 formats that have the field. No other run ever did.
- **Not run, because GPU time ended:** rank 64, 150 and 300 training formats, 600 and 2,400 steps. Nothing is claimed about data size or training length.
- `order`, seed 2, was cut off at step 1,047 in the first kernel, gave no answers there, and was rerun in full in the second.

## Part D: byte order

| Files | Little-endian right | Big-endian right | Total |
|---|---|---|---|
| `cue` (usual length bytes) | 20 of 20 | 19 of 20 | 39 of 40 |
| `nocue` (only the file size settles it) | 5 of 20 | 19 of 20 | 24 of 40 |

**Reading: a cue.** 27 of 40 with at least 12 in each order was needed for "read from the file size". Without the cue the adapter mostly answers big-endian. This settles the question the first
probe left open: 100% correct byte order on ordinary files does not mean the model compares the length with the file size.

## Checks
- The replay reproduced all 332 previously published scores exactly, and every true grammar scored 1.0.
- Kaggle rebuilt every set and training arm with the committed hashes. The 7B adapter's hash matched the released file.
- Raw answers: [kaggle_arms_v1/](kaggle_arms_v1/), [kaggle_sweep_v1/](kaggle_sweep_v1/), [kaggle_sweep_v2/](kaggle_sweep_v2/). The sweep's adapters are not in the repository; their hashes are in each `sweep/results/` folder.
