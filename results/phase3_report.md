# Phase 3: results

Source: `phase3_docker.json` (Docker, Linux, Python 3.13.18, `ksc` 0.11, 20 formats).

| Acceptance check | Result |
|---|---|
| Ground truth scores F1 = 1.0, all-leaf and earned-leaf | 20/20 formats |
| Trivial baseline equals `4 / (n + 3)` on every sample and earns 0 | 20/20 formats |
| Infinite-loop grammar with slow steps | `timeout` |
| Infinite-loop grammar with fast steps | `oom` (it stores every item, so memory runs out first) |

## Open problem: Gate 1 can pass with no understanding

A grammar of magic + file length + "every remaining byte is a `u1`" was added as a second scripted baseline.

| Mean earned-leaf F1 | Trivial | Every byte a `u1` | Magic + length + `u1` bytes |
|---|---|---|---|
| fixed_header | 0 | 0.019 | 0.020 |
| lp_string | 0 | 0.015 | 0.015 |
| count_array | 0 | 0.855 | 0.874 |
| tlv_chunks | 0 | 0.148 | 0.154 |
| fixed_array | 0 | 0.262 | 0.274 |
| **All 20 formats** | **0** | **0.260** | **0.267** |

Both exceed the 0.20 threshold. On `fmt_0009`, `fmt_0010` and `fmt_0012` the second one scores a perfect
1.0. Record fields are one byte wide, or are free two-byte integers whose split is forgiven, so slicing
everything into bytes lands on the true boundaries. Not resolved here: it changes the metric's definition.
