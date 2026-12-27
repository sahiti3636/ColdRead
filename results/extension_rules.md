# Extension: rules fixed before any answer

Committed before either script or any model has answered a new set. None of the earlier sets, manifests, hashes, rules or results is edited.
**Gate 3 failed and stays failed.** Nothing here can change that; this extends the benchmark around it.

## New sets
| Set | What it is | Formats | Seed |
|---|---|---|---|
| wide | five original families (10 each) and three new ones: `grid`, `sentinel`, `directory` (6 each). 68 distinct layouts, none in training even with field names ignored | 68 | 930001 |
| factorial | arrays in 4 field orders × reading widths 2 and 4, six per cell | 48 | 940001 |
| order | 20 layouts, each in both byte orders, with and without the usual cue, at matched file sizes | 80 | 950001 |
| real | eight real formats, written and described by other people's software (`benchmarks/README.md`) | 8 | – |

Hashes are in `src/coldread/__init__.py`. The new families were written by the author of the scripts, after the scripts were frozen. Neither script was changed or
tried on any of them before this commit. The real formats are the only set whose files and answer key both come from outside this project.

## Measures
All from `scripts/replay.py`: boundary F1 under the original and the corrected key, F1 on eight hidden files, exact structure with names ignored, and separate scores
for references, array units and field names. **Primary: boundary F1, corrected key, byte listings 0.** The original key is always reported next to it.
Intervals are 95%, from resampling distinct layouts (10,000 draws).

## Part A: comparison arms, Qwen2.5-Coder-7B
Five arms: frozen one-shot prompt, 3 random solved training examples, 3 retrieved ones, the version 10 LoRA adapter, LoRA with retrieved examples.
Same formats, decoding (greedy, 1,024 new tokens) and scoring. Random and retrieved prompts have the same budget: 3 examples, 3 files each.
Retrieval reads only sample bytes. Training formats whose layout matches any varied or wide test layout are not in the index. Its settings were written once and
not tuned. The adapter was trained without examples in its prompt, so LoRA with retrieval is out of its training distribution.

- **Retrieval helps** if retrieved − random has an interval above 0 on `wide`. The same rule reads every other pair. If the interval contains 0, the reading is "no difference shown".
- **Copying** is an answer whose structure equals a shown example's and is not the true one. It is reported as a rate for every arm with examples.

## Part B: order and width, defined in advance
The earlier 7/7 and 0/9 were grouped after the answers were seen. The groups are now fixed (`group()` in `wide.py`): trained layout, new width, new order, new order
and width, and reserved combination.

- **Confirmed for the 7B adapter** if new-width formats average at least 0.80 and new-order formats (width 2) at most 0.60 *and* the interval of the difference is above 0.
- Anything else: not confirmed.

## Part C: training sweep on small models
Qwen2.5-Coder-**1.5B**, because one T4 can train it and a 7B run takes 7.8 hours on two. **Its results are about the 1.5B model, not the 7B one.**
600 formats and 1,200 steps throughout, except where size or length is the thing varied.

| Training arm | Array orders | Reading widths |
|---|---|---|
| base | constant marker first, always | 1, 2 |
| order | marker anywhere | 1, 2 |
| width | marker first | 1, 2, 4 |
| both | marker anywhere | 1, 2, 4 |

`rsm` with width 4 and `srm` with width 2 are in no arm. Three seeds per arm; a seed changes the adapter's start and the order of examples, not the data.

- **Varying order in training helps** if order − base on new-order formats is at least 0.20 on average and positive in all 3 seeds. The same rule reads width − base on new-width formats.
- **The two combine** if `both` scores at least 0.80 on the reserved combinations in the mean of its 3 seeds.
- One seed each, so descriptive only: adapter rank 4 and 64, 150 and 300 formats, 600 and 2,400 steps, targets that size the last region from `payload_size`,
  and a second model family (Granite 3.3 2B). Both small models are also run untrained.

Runs are in a fixed priority order (`RUNS` in `extension.py`). If GPU time ends first, the runs at the end are reported as not run.

## Part D: byte order again
The first probe's arms differed in file size as well as in the cue. Here both use the same ranges (257 to 274 and 513 to 530), and every layout appears in both orders with
identical values. In `nocue` files both length bytes are always 1 or 2, so only comparing the value with the file size settles the order.

- **Read from the file size** if `nocue` has at least 27 of 40 right (under 2% by guessing) with at least 12 of 20 in each order.
- **A cue** if `nocue` is below that and `cue` has at least 36 of 40.
- Otherwise unresolved.

## Budget
3 of the 15 Kaggle pushes remain: one for Parts A, B and D, two for Part C.
