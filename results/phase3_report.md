# Phase 3: results

Source: `phase3_docker.json` (Docker, Linux, Python 3.13.18, `ksc` 0.11, 20 formats). "Reachable" figures:
`reachable_floor.json`.

| Acceptance check | Result |
|---|---|
| Ground truth scores F1 = 1.0, all-leaf and earned-leaf | 20/20 formats |
| Trivial baseline equals `4 / (n + 3)` on every sample and earns 0 | 20/20 formats |
| Byte-slicer earns 0 | 20/20 formats |
| Infinite-loop grammar with slow steps | `timeout` after 3.0 s |
| Infinite-loop grammar with fast steps | `oom` after 1.9 s, at item 2,361,689 |

## Metric change: a repeated one-byte unit is one leaf

**What changed.** A repeated `u1`, or a repeated record that holds only one byte, is now scored as a single
raw block instead of one leaf per byte. The test is whether the grammar asserts a repeating unit wider than
one byte. Ground truth is unaffected: its repeated units are always at least three bytes wide.

**Why.** `u1` repeated N times and `size: N` describe the same bytes and claim the same thing, "N unstructured
bytes"; the full-study design already treats them as equivalent. Before the change, a grammar of magic +
file length + repeated `u1` had a mean earned F1 of 0.267, above the 0.20 gate, and a perfect 1.0 on
`fmt_0009`, `fmt_0010` and `fmt_0012`. Record fields are one byte wide, or are free two-byte integers whose
split is forgiven, so slicing into bytes landed on the true boundaries.

**When.** Settled on 2026-12-23, before the model had been shown any format or produced any scored output.
The 0.20 threshold did not change.

## Floor: three scripted baselines, mean earned F1

| Idiom | Trivial | Byte-slicer | Enumerated `u1` | Enumerated `u1`, within 1,024 tokens |
|---|---|---|---|---|
| fixed_header | 0 | 0 | 0.020 | 0.042 |
| lp_string | 0 | 0 | 0.015 | 0.028 |
| count_array | 0 | 0 | **0.874** | **0.625** |
| tlv_chunks | 0 | 0 | 0.154 | 0.140 |
| fixed_array | 0 | 0 | 0.274 | **0.465** |
| **All 20 formats** | **0** | **0** | **0.267** | **0.260** |

The first three are rescored with every run and belong beside the model's score.

## Known caveat: Boundary F1 cannot rule out enumerated bytes on record idioms

A grammar that writes `b0, b1, b2, ...` as separately named `u1` fields clears 0.20 without understanding
anything. On an array of one-byte fields its spans are identical to the correct answer's. The difference is
that it misses the repeating unit, which is what Structural Recall measures, and that is out of scope here.

This is within the model's reach. Naming every byte of the largest sample takes 8,603 tokens, but 69 named
bytes followed by a raw block fit in the 1,024-token answer limit and still score 0.260.

So a Gate 1 pass that rests on `count_array` and `fixed_array` is weak evidence by itself. Compare those
idioms with this floor and check the raw grammars for enumerated bytes. `fixed_header` and `lp_string` have
a floor near zero, so scores there are much harder to get by accident.
