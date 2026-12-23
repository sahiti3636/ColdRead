# Reasoning probe: rules fixed in advance

Written on 2026-12-23, before any probe output existed, including development output.

## Question
Should every arm of the full study let the model analyse the bytes before writing the grammar? This is a protocol
variable. It is not a third attempt at prompt-only, which failed in run 2 and stays failed. There is **one** probe.

## Decision rule (set by Sahiti)
Mean earned F1 at pass@1 on the 20 scored formats, `xxd` only:

| Earned F1 | Decision |
|---|---|
| >= 0.20 | Reasoning becomes the protocol for every arm |
| 0.05 to 0.20 | Report it, decide then |
| < 0.05 | No reasoning in the protocol, record it as a limitation, move straight to LoRA |

If it reaches 0.20, the report flags the consequence for LoRA (its training data would need derivations) and nothing
is acted on.

## A label that does not change the rule
Listing bytes as numbered `u1` fields needs no reasoning, yet a script doing it with 69 fields scores **0.260**
(`reachable_floor.json`), above the 0.20 line. The 3,072-token limit makes finishing such a list easier. So:
- An answer with 8 or more consecutive numbered fields of the same shape counts as **enumerating**.
- The report gives F1 as measured and also with enumerating answers set to 0.
- If the first is >= 0.20 and the second is not, the result is labelled **"passed by enumeration"**. The rule's row is
  still reported, and Sahiti decides.
- Results are also given per idiom beside the baselines. A pass carried by `count_array` and `fixed_array` is weak.

## What changes from run 2
1. The reply instruction, in the task text and at the end: analysis first, then the grammar in one ```yaml block.
2. `max_new_tokens` 3,072 instead of 1,024. The truncation rate is reported. Cut-off answers still score 0.
3. Only the last grammar block is scored. No block means a score of 0, recorded as `no_grammar`.

Unchanged: model, decoding, formats, dumps, masks, statistics, rules, worked example, repair prompt, metric.
Changes 1 and 2 happen together, so a gain could come from either. Run 2's truncated answers all scored 0 even with the
limit ignored, which makes the limit alone an unlikely cause, but the probe cannot separate them.

## Development (one push)
- The ten formats of seed 777001 held back from run 2's development. No prompt has been tried on them. `xxd`, first
  attempts only. The scored formats are not generated in that kernel.
- Four wordings, in `src/coldread/prompts.py`: free, byte by byte, limited to 300 words, and free with a reminder that
  the block starts with `meta:`. None says what to look for (such as lengths or counts), because a hint would be a
  second change.

Choosing one:
1. Out if more than 1 of 10 answers copies the prompt, or fewer than 8 of 10 have at least 50 words before the block.
2. Of the rest, the most compiling answers wins.
3. If within 1 of each other: fewer truncated, then more parsing all samples, then the shorter prompt.

Earned F1 on development formats is recorded but not used. If no wording survives step 1, stop and report without a
scored run. Otherwise the winner is used whatever it gives, because no pushes remain for a second round.

## Copying gate, permanent for every arm
An arm where more than **5%** of first answers contain three or more tell-tale strings from its prompt gets **no
reported score**: the code withholds F1. Run 1 (22 of 40) would have been withheld; run 2 (0 of 40) passes.
A test fails if a prompt shows a grammar without listing its tell-tale strings. Few-shot and RAG arms will need strings
taken from each retrieved example.

## Baselines
`blind_template` (magic, `u1`, `u1`, rest) joins the permanent three. It earns 0; all-leaf F1 0.121.

## Budget
7 of 9 pushes used. This takes the last two: one development, one scored. GPU quota before starting: 26.29 of 30 hours.

## Development (kernel version 7): result
Ten first attempts per wording, `xxd`.

| Wording | Compile | Truncated | Copied | 50+ words of analysis | Earned F1 |
|---|---|---|---|---|---|
| reason_free | 0 | 1 | 0 | 10 | 0 |
| reason_bytewise | 0 | 2 | 0 | 10 | 0 |
| reason_brief | 0 | 0 | 0 | 10 | 0 |
| **reason_free_meta** | **3** | 2 | 0 | 10 | 0 |

- `reason_free_meta` wins on step 2 with no near-tie. Text in `frozen_probe_prompt.md`.
- **It is a weaker instrument than run 2's prompt**, which compiled 14 of 20 in development. With an analysis between
  the worked example and the grammar, `id` drifts back out of `meta:`, and `type: bytes` returns.
- To see whether that hides structure, the known syntax mistakes were fixed by script and all 40 answers rescored
  (`scripts/diagnose_probe.py`, `probe_dev_diagnostics.json`). 22 then compile and 4 parse all samples, but earned F1
  is still **0 for all 40**. No analysis links any field to the size of the file.

## Added before the scored run
The same scripted fix will be applied to the scored answers and reported as a diagnostic. The decision uses F1 as
written. If F1 as written is < 0.05 but at least 0.05 after the fix, the result is labelled **"limited by syntax"** and
goes to Sahiti before LoRA starts.

## Scored probe (kernel version 8): result
Earned F1 0.048 at pass@1, 0 with enumerating answers set to 0, and 0.048 after the scripted syntax fix. By the rule:
**no reasoning in the protocol, recorded as a limitation, move to LoRA.** Neither label applies. Details in
`pilot_report.md`.
