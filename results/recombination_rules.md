# Recombination test and endianness-cue probe: rules

**Status: approved by the project owner on 2026-12-24, with four additions, before any model saw these formats.** The formats,
hashes and ceilings are in `recombination_formats.json`. One rule was corrected after approval and before the run, because it
could not work as written: see "Corrected before the run".

## What this cannot do
**This test cannot overturn Gate 3.** Gate 3 failed on its pre-registered band (2 exact matches on the varied set, from one
idiom) and stays failed, whatever happens here. This is a separate question, on fresh formats, prompted by something
noticed in the Gate 3 answers after they were scored. Its result goes in its own section of the report and is never
combined with Gate 3 numbers. If it comes out positive, the claim is "the trained model recombines familiar pieces", not
"the LoRA arm passed".

## Setup, both parts
- The same adapter from version 10 (SHA-256 `1e0abf85...afb58`), no retraining. Same frozen prompt, `xxd`, greedy, 1,024 new tokens.
- First attempts only, no repair turns: they changed nothing in version 10.
- All formats pass the usual self-check, and share no id, magic, sample file or 16-byte run with any earlier set.
- Seeds: 900001 (Part 1), 910001 (arm A) and 920001 (arm B), each the first one tried. A Part 1 format whose ceiling was
  above 0.90 was redrawn until it was not; the 13 redraws are recorded. No model output was involved.
- Formats, hashes and every ceiling are committed **before** the push. A seed is never changed after an answer exists.

---

## Part 1: does the model recombine?

### Measure
For each format, the **ceiling** is the best earned F1 that any of the 116 training layouts gets on it, given the right magic
and byte order. A model that only recites training layouts cannot pass it.

An answer **exceeds** if all of these hold:
1. It is not a byte-listing answer. Those are set to 0 first. This matters: listing bytes scores 0.889 on
   `var_0018`, whose ceiling is 0.774, so it would otherwise count.
2. Earned F1 is at least the ceiling **+ 0.10**.
3. Earned F1 is at least **0.50**. Chunk formats have ceilings near 0.2, so without this a mostly wrong answer at 0.3
   would count.

**Scope: whatever Part 1 returns, it covers four idioms, not five.** `fixed_header` is not tested, so no Part 1 result, positive
or negative, says anything about headers. The band is always reported with this sentence beside it.

### Formats: 64, all able to show the effect
- **Every format has a ceiling of at most 0.90.** Otherwise a margin of 0.10 is unreachable. On the first varied set, 7 of 20
  formats had a ceiling of 1.0, so no answer could have exceeded.
- **Four idioms, 16 each, balanced by byte order. `fixed_header` is left out:** 3 of its 4 varied formats had a ceiling of
  1.0, because 98 header layouts occur in training.
- **Two halves of 32, eight per idiom:**

| Half | Layouts | What it tests |
|---|---|---|
| **Repeat** | The kinds of variation in the first varied set | Whether the earlier observation holds on new bytes |
| **New** | A familiar body with `version` and `kind`, in either order, in front of it. `fixed_array` also gets a 4-byte `reading` | Whether it goes beyond the combinations that suggested the idea |

The new half matters because the idea came from the repeat kinds, and strings and chunks have only two such layouts each.
`fixed_array` had a ceiling of 0.94 without the 4-byte `reading`, hence the addition.

**As built:** ceilings run from 0.17 to 0.86 in the repeat half and 0.20 to 0.80 in the new half, with 17 and 15 distinct layouts. No
layout occurs in training. The fast ceiling calculation matched the real scorer on 320 of 320 checks.

### Floor: exceeding without reading
Recitation cannot exceed, but guessing can. **Answer-swap floor:** give each format the model's answers to *other* formats of the
same idiom, with magic and byte order corrected, and count how often those exceed. Donors whose own true grammar would also
exceed on the target are left out. Every format keeps 8 to 15 donors.

#### Corrected before the run
As approved, donors were all other formats in the same half and idiom. Testing the analysis on *perfect* answers showed that
this cannot work: many formats in a half share the same boundaries, so a swapped correct answer is still correct. A perfect
reader got a floor of 40 of 64, and the top band needs twice the floor, so nothing could have reached it. With the corrected
floor a perfect reader gets 0. No model answer existed when this was changed. Both versions are reported.

The 10% rate below came from the first version. Under the corrected one, the first varied set gives 0. The 10% row is
therefore a cautious assumption, not a measured rate. The bands themselves are unchanged.

### Bands
| Exceeding | Spread | Reading |
|---|---|---|
| 16 or more of 64, with 8 or more in the new half | at least 3 idioms and 6 distinct layouts | **recombination** |
| 16 or more, but fewer than 8 in the new half | same | **holds only for the combinations already noticed** |
| 12 or more | at least 2 idioms | suggestive, not sufficient |
| anything else | | **no evidence at this power** |

**The design is much better at rejecting guessing than at finding a modest effect.** At a true rate of 10%, reaching 16 has a chance
of 0.04%. At a true rate of 25%, it has only a 55% chance. So the bottom band is always reported as "no evidence at this
power". It is never reported as recombination refuted.

The top two bands also require the count to be at least twice the answer-swap expectation. Otherwise the reading is
"suggestive" at most.

| True rate per format | Chance of 12+ of 64 | Chance of 16+ of 64 | Chance of 8+ of 32 |
|---|---|---|---|
| 10% (assumed for guessing) | 2.4% | 0.04% | 1.2% |
| 25% | 91% | 55% | 57% |
| 38% (5 of 13, the rate seen before) | >99% | 99% | 96% |

These treat formats as independent. Formats sharing a layout are not fully so, which is why distinct layouts are counted
too and the real error rates are somewhat higher.

### Boundaries right, meanings recited?
On the first varied set the model named record fields `marker, reading, status`, the training order, in all 7 arrays where it
found the records. No varied format has that order. Earned F1 cannot see this.

**Record names.** Over the 16 repeat-half arrays, none in training order, take those where the answer's record widths are
right. Each is one of: **follows the bytes** (the constant byte is `marker`, the small-set byte is `status`), **recited**
(training order), or **other**.

| Of at least 8 such arrays | Reading |
|---|---|
| 80% or more recited | boundaries read, meanings recited |
| 80% or more follow the bytes | both read |
| otherwise | mixed |

With fewer than 8, only the counts are reported.

**Limit:** in training, `marker` was always both the first field and the constant one. So the model had no way to learn which of
the two the name means. "Recited" shows which rule it follows, not that it failed to understand.

**A fairer check: `version` against `kind`.** In training headers these moved around, so only the bytes tell them apart: `version`
is constant, `kind` is not. In the new half, take answers that have two one-byte fields in the right place, and count
how often the constant one is `version` and the varying one is `kind` or `flags`. Guessing the order gives about 50%.
Counts as read at 75% or more of at least 16 answers. **With 15 or fewer, only the raw counts are reported, with no reading.**

This measure never changes the band above. It is reported beside it.

---

## Part 2: was byte order inferred, or was it a cue?
The current result is 20/20 on two sets. The worry is a two-byte shortcut: "byte 4 is 0 or 1, so big-endian".

**One large sample does not remove the shortcut, only its strictest form.** The other seven files are under 256 bytes, so
their high byte is still 0. Tested without the model, on 100 trial formats per arm:

| Shortcut | First 40 formats | Arm A: one sample over 512 | Arm B: conflict |
|---|---|---|---|
| The byte that is only ever 0 or 1 is the high one | 40/40 | gives no answer | **0/100** |
| The byte that is 0 more often is the high one | 40/40 | **100/100** | **0/100** |
| The byte that is smaller on average is the high one | 40/40 | **100/100** | **0/100** |

So a model using either of the last two would score 20/20 on arm A and look vindicated. Two arms are therefore proposed, 20 formats
each, training-style layouts, 4 per idiom, balanced by byte order.

**Arm A, as requested.** 7 compact samples and 1 of 520 to 600 bytes. (Six compact plus one large makes only 7 samples; the
eighth is compact here.)

| Correct | Reading |
|---|---|
| 15 or more | the strict 0-or-1 rule is ruled out, nothing more |
| 6 to 14 | the result depended on that rule |
| 5 or fewer | misled by something else: report and investigate |

**Arm B, the deciding one.** File sizes 256 (five times), 257, 512 and 513. The *low* byte is now the one that is 0 or 1,
so every shortcut above gives the wrong answer. Only matching the field to the file size gives the right one. Formats with
`payload_size` are left out, because that field would still carry the old cue.

| Correct | Reading |
|---|---|
| **15 or more** | **byte order is inferred from the file size: the result survives** |
| 6 to 14 | unresolved: the sizes are also unlike training, so confusion is possible |
| **5 or fewer** | **it was a cue** |

On arm B a cue-user scores near 0, not near 10.

**When the arms disagree:**
- **A passes, B at 5 or fewer:** the model learned which byte is usually small. The endianness claim is withdrawn.
- **B passes, A does not:** B is strictly harder, so arm A is probably built wrong. Investigate before reporting either, rather
  than publish a contradiction.

The four sizes in arm B are the only ones that keep the low byte in {0, 1} and the high byte in {1, 2}.

**Prompt length, measured on the built formats.** Arm A averages 6,590 tokens (maximum 7,429). Arm B averages 10,420 (maximum 10,955),
all 20 over 8,000. Part 1 averages 6,742, with 2 of 64 over (maximum 9,174). Arm B exceeds the 8,000-token Gate 2 budget. That is accepted: Gate 2 is settled, and this is a diagnostic, not a scored arm.
Every length is recorded.

---

## The run
- **One push** (12 of 15): 104 generations. At version 10's 21 seconds each that is about 40 minutes, plus longer
  arm B prompts and setup, so roughly an hour. Session limit 2 hours.
- **Getting the adapter there.** Only one file can be pushed, and dataset commands are not allowed. The plan is a new kernel,
  `coldread-recombination`, that lists the training kernel under `kernel_sources` and so reads its saved output. The SHA-256 is
  checked before anything is generated. This is untested here; if the adapter does not arrive intact, the run stops.
- Order: arm B, arm A, then Part 1. Results are saved after every answer.
- One attempt. A crash in our own code may be fixed and rerun once. A disappointing result is not rerun.
- All outcomes are reported, including "no evidence".

## Correction made alongside
`pilot_report.md` said the 0.20 gate "is cleared". It now says **Gate 3: failed**, with the 0.935 explained as the
number that was agreed to be necessary and not sufficient.
