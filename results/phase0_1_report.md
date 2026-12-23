# Phases 0 and 1: results

Source: `kaggle_v2/kaggle_report.json` (Kaggle kernel version 2), `phase0_docker.json`, `phase1_docker.json`.

## Phase 0: passed on Kaggle
| Check | Result |
|---|---|
| `ksc` / Python runtime | 0.11 / 0.11 |
| 1 GB allocation in the sandbox | `MemoryError`, recorded as `oom` |
| GPUs | 2x Tesla T4 |
| Model | `qwen-lm/qwen2.5-coder/transformers/7b-instruct/1`, weights match HF revision `c03e6d35` |
| Precision and placement | float16, sharded over both GPUs |
| Peak memory, 7,933-token prompt | 8.99 GB and 8.93 GB |
| Decode speed | 8.96 tokens/s (7,933-token prompt, 1,024 tokens generated) |
| `run_pilot.py` | 22,130 bytes, accepted by push |
| Substream offsets in `_debug` | relative to the substream; converted to absolute in `score.py` |
| Versions | Python 3.13.16, torch 2.11.0+cu130, transformers 5.20.2, accelerate 1.15.0 |

Kernel version 1 failed with a GPU out-of-memory error. transformers passed grouped key/value heads
to PyTorch, the T4's efficient attention kernel rejects those, and the fallback needed 6 GB more.
`model.py` expands the heads first and allows only the efficient kernel.

## Poll budget (brief 9.4)
One full-length answer took 120 s, so 40 first attempts take at most about 80 minutes. The budget is
3x that: **240 minutes**. All 120 possible attempts at full length would also take about 240 minutes.

## Phase 1: passed locally and on Kaggle
- 20/20 formats pass the self-check in both places, 4 per idiom, with at least 2 earned leaves per sample.
- Full-file hash, identical in both: `cb76512a8fa37c983a7873301ba9ab38fe072137f1514d5f7499c5d212a29ed7`
- No sample set was rejected: 4 attempts for 4 formats in every idiom.

## Notes for the final report
- The same endless-repeat grammar is recorded as `oom` in Docker and `timeout` on Kaggle, because every
  repeated item is stored. Treat the two labels as one "runaway" category.
- Kaitai checks remaining bytes before reading, so an oversized length is recorded as `eof`, not `oom`.
- The model's own config sets a repetition penalty of 1.1 even for greedy decoding. It is set to 1.0 here.
- Length and count fields are treated as anchored. Otherwise a length would merge with its payload.
- Byte order was sampled per format in this run, and by chance all `fixed_header` formats were little-endian
  and all `lp_string` formats big-endian. It has since been balanced at 2 and 2 per idiom, which changes the
  hash to `3af0b3eb93c96c7565991cfa434070a1e049a6388cc13ae89e4d79220130258f`. The new set passes 20/20,
  including the anchored value checks, locally and on Kaggle with the same hash (`kaggle_v3/`).
- The self-check now also compares every anchored field's value with the structure it describes. Spans alone
  cannot reveal a byte order that is wrong in both the data and the `.ksy`.
- The variance mask shows only constant/varying, so it does not surface the "small value set" signal behind
  boundary condition 3 (brief 4.6). Example: position 23 of `fmt_0017` reads as plain varying although it
  takes only two values across the 8 samples. The model can still count distinct values in the hexdump, so
  this is not unfair. If models systematically miss condition-3 boundaries, record this as the likely cause
  rather than concluding that they cannot identify record ends.
