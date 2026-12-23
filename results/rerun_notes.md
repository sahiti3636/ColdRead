# Rerun: rules fixed in advance

Written on 2026-12-23, before any development output existed.

## Why there is a rerun
In run 1 (kernel version 4), 22 of 40 first answers copied invented fields from the prompt's cheat sheet. After
scripted syntax repair, 27 of 40 compiled, and 20 of those stopped on its made-up `01 02` bytes. Run 1 measured the
prompt as much as the model. There will be **one** rerun. If it is also near zero, prompt-only has failed and that is
the finding.

## What changes and what does not
- Changes: only the syntax guide in the prompt, and where it is placed.
- Unchanged: task text, dumps, masks, statistics, repair prompt, model, decoding, scored formats, metric, thresholds.
- The worked example makes a prompt slightly richer than pure prompt-only. It is fixed, shares no idiom with the
  benchmark, and is not one of the study's few-shot arms. The report will say so if it is chosen.

## Development
- Formats come from seed 777001 (hash in `src/coldread/__init__.py`). They share no sample and no magic with the
  scored formats, and the development kernel never generates the scored ones.
- Round 1 uses two formats per idiom (one per byte order). The other ten are kept for a second round if needed.
- Four candidates, in `src/coldread/prompts.py`: rules in sentences, with or without a worked example, placed before
  or after the samples. Each gets 20 first attempts (10 formats, both layouts). No repairs.

## How the prompt is chosen
1. A candidate is out if more than 2 of its 20 answers copy the prompt (three or more tell-tale strings from it).
2. Of the rest, the highest number of compiling answers wins, over both layouts together.
3. If candidates are within 2 answers of each other: more answers parsing all samples, then fewer truncated answers,
   then the shorter prompt.

Earned F1 on development formats is recorded and reported but **not** used to choose, because the aim is a working
instrument, not a higher score.

A second round happens only if no candidate compiles in at least half its answers. It may change only the wording that
caused compile errors or copying. After that, the best candidate is used whatever it gives.

## Budget
- Push cap raised by Sahiti to 9. Five are used, so 4 remain: at most 3 for development, 1 for the scored run.
- GPU quota on 2026-12-23 before starting: 28.21 of 30 hours left, resetting 2026-12-26 00:00 UTC. Read with
  `kaggle quota` from CLI 2.2.6 in a temporary environment, because the pinned 2.0.0 has no such command.
