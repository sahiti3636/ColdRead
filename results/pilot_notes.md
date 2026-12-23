# Notes fixed before any pilot output was read

Written on 2026-12-23 while kernel version 4 was still running. No model answer had been read.

## How version 4 will be scored
- Version 4 runs the code in commit "Report compile rate as measured, separate from truncation; launch pilot".
- `extract_ksy` in that version takes the first fenced block, even if a scratch block comes before the YAML.
  Every raw answer is saved, so all attempts will be rescored offline with the corrected extractor. If any
  first attempt changes, both numbers will be reported. A repair turn that quoted an error about the wrong
  block cannot be undone, so any such case will be listed.
- Its session limit is 18,000 s (5 h). The push script did not log this at the time; it does now.

## Known scoring asymmetry: `flags`
An unanchored `u2` holding 2-4 distinct values cannot be told apart from two adjacent `u1` fields, just as a
free integer cannot. Brief 4.7 covers only free integers, so `flags` in `fmt_0001` and `fmt_0003` is not
marked ambiguous, and a `u1` + `u1` answer there is scored as wrong. (In `fmt_0004`, `flags` is already part
of a merged ambiguous span.) The metric stays as it is for the gate. The report will also give the score with
these two spans marked ambiguous, so the effect is visible.

## Known limits of span extraction
- `instances` are evaluated lazily and never read, so fields a model places there are not credited.
- A `process` step that changes a field's length (zlib) makes it one opaque leaf. Version 4 still used
  positions in the decoded buffer, so any answer using `process` will be rescored.
- Bit fields sharing a byte count as one leaf for that byte.
The report will say how many answers used any of these.

## Pushes and polling
- Five push attempts so far: one rejected with a 401 before anything was uploaded, then versions 1-4. The cap
  is six per session.
- The 240-minute poll budget follows brief 9.4 (v8): 3x the estimated run time, at least 90 minutes.
- The bundle hash depends on the zlib version: 1.2.12 (macOS) gives `a91e68af`, 1.2.13 (Docker) gives
  `a78cb2fd` for the same 15 files. Compare contents, not the compressed hash, across machines.
