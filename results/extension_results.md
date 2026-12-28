# Extension: results

Read by the [rules committed before any answer](extension_rules.md). All scores are boundary F1 with the corrected key, byte listings 0; the original key gives the
same numbers on every set here. Full tables: [replay/tables.md](replay/tables.md), readings: [replay/extension.json](replay/extension.json).

**Parts A, B and D are complete: 588 of 588 answers, no failures. Part C has 9 of its 22 runs.** The remaining runs are in the last Kaggle push.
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

## Part C: training sweep on small models (interim)

These are results about Qwen2.5-Coder-1.5B and Granite 3.3 2B, not the 7B model. **None of the planned readings can be made yet:** they need three seeds per arm.

| Run | Trained layout | New width | New order | New order and width | Reserved combination | Wide |
|---|---|---|---|---|---|---|
| base, seed 1 | 0.919 | 0.545 | 0.157 | 0.282 | 0.453 | 0.273 |
| base, seed 2 | 0.986 | 0.545 | 0.372 | 0.419 | 0.539 | 0.281 |
| order, seed 1 | 0.781 | 0.437 | **0.877** | 0.320 | 0.461 | 0.251 |
| width, seed 1 | 0.955 | **0.970** | 0.245 | 0.585 | 0.581 | 0.239 |
| both, seed 1 | 0.877 | 1.000 | 0.865 | 0.820 | 0.628 | 0.209 |
| payload targets, seed 1 | 0.983 | 0.535 | 0.178 | 0.168 | 0.164 | 0.224 |
| Granite base, seed 1 | 0.811 | 0.604 | 0.422 | 0.174 | 0.277 | 0.249 |

- One seed so far: varying the order in training goes with a much better score on new orders, and varying the width with a better score on new widths. None of this carries over to `wide`.
- Both small models score 0 untrained.
- With targets that size the last region from `payload_size`, the model did so in 7 of 15 formats that have the field. No other run ever did.
- `order`, seed 2, ran out of time at step 1,047 of 1,200. It gave no answers and is being rerun.
- The planned "combine" reading averages the reserved combinations, and half of those are the free-pass order above. The rule stays as written. The half that tests it (`reading, status,
  marker` at width 4) will be reported beside it.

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
- Raw answers: [kaggle_arms_v1/](kaggle_arms_v1/), [kaggle_sweep_v1/](kaggle_sweep_v1/). The sweep's adapters are not in the repository; their hashes are in `kaggle_sweep_v1/sweep/results/`.
