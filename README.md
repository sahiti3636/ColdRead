# Cold Read

Files are just bytes until you know where one field ends and the next begins.
If you show a language model eight files in a format it has never seen, can it work out where the fields are?
And does it do any better than a short script that just compares the files?

## Result

**No. A script with no machine learning beats the fine-tuned model, and the model's best scores come from memorized layouts.** On unseen layouts the
script scores 0.949. With every part that relied on knowing how the test formats are built deleted, it scores 0.889. The model scores 0.575.

**The script is not a general solution either.** On eight real file formats it scores 0.186, and on three format families it was not written for, 0.17 to 0.56.

![Bar chart. On layouts seen in training the fine-tuned model scores 0.935, the generic-only script 0.736 and the full script 0.970. On unseen layouts the model scores 0.575, below the 0.618 memorization ceiling, the generic-only script 0.889 and the full script 0.949.](docs/headline.svg)

This is a benchmark and ablation study of one 7B model (Qwen2.5-Coder-7B-Instruct) on generated file formats. Scores run from 0 to 1 and
measure how many of the real field boundaries were found, leaving out the ones anybody could guess.

| | Familiar layouts (20 formats) | Unseen layouts (20 formats) |
|---|---|---|
| Distinct layouts | 11 | 15 |
| Layouts also in the training data | 18 of 20 | 0 of 20 |
| The same, ignoring field names | 19 of 20 | 6 of 20 |
| Model, prompt only | 0.025 (no training) | not run |
| Model, fine-tuned (LoRA) | 0.935 | **0.575** |
| Best recited training layout per format type | 0.874 | **0.618** |
| **Script, full** (author knew the generator) | 0.970 | **0.949** |
| **Script, generic parts only** | 0.736 | **0.889** |

The two script scores answer different questions. 0.949: can the structure be recovered from the bytes at all? 0.889: would an engineer who knew nothing about these
formats have beaten the model?

**"Unseen" has a limit:** 6 of those 20 formats match a training layout once field names are ignored. The newer [wide set](#wider-tests) has 68 layouts and no such match.

What failed, and what is still open:

- **Gate 1, prompting: failed.** It scored 0.025 and needed 0.20. Asking the model to reason first did not help: its one good answer was an
  accidental match.
- **Gate 3, fine-tuning: failed.** 0.935 looks like success, but 18 of those 20 layouts were in the training data. On unseen layouts the model
  got the exact structure of 2 out of 20, both of the same type. The pre-registered reading is "no evidence" that it reads structure.
- **The script wins off-distribution.** The rule, fixed before it ran: at 0.575 or more, fine-tuning gave no measurable advantage over a
  heuristic. The full script scored 0.949 and the generic one 0.889. The information was in the bytes, and the model did not use it.
- **On trained layouts the generic script loses,** 0.736 to 0.935. It lists four fixed arrays byte by byte, and the scoring rules give such lists 0.
- **What the model memorized.** It fits new widths into a familiar arrangement, but recites field order and names from training even when the bytes
  say otherwise:

  | Change from training | Fine-tuned model | Script, full | Script, generic only |
  |---|---|---|---|
  | Wider field, same position | 7/7 | 6/7 | 4/7 |
  | Fields reordered inside a record | **0/9** | 8/9 | 7/9 |
  | Altered chunk format | **0/16** | 16/16 | 16/16 |

  In those first 7, it also swapped the meanings: it called the constant byte `status` and the varying byte `marker`, because of where they
  sat in training.
- **Byte order comes from a shortcut.** The model gets it right on ordinary files (20/20 on both sets), and on 39 of 40 in a later test. When only comparing the length
  field with the file size could settle it, it got 24 of 40, mostly by answering big-endian. The first probe (12/20) had left this open.

Gate 2 only asked whether the prompts fit in the context window. They do.

## Wider tests

Added later, with [rules committed first](results/extension_rules.md) and [full results here](results/extension_results.md). Both scripts were frozen before these sets existed and ran once.

| Boundary score | Wide set: 68 formats, 68 layouts, none in training | Real formats: AU, BMP, BSON, cpio, DBF, gzip, SSH keys, TGA |
|---|---|---|
| Model, prompt only | 0.039 | 0.000 |
| Model, 3 random solved examples | 0.029 | 0.013 |
| Model, 3 retrieved solved examples (RAG) | 0.086 | 0.015 |
| Model, fine-tuned (LoRA) | **0.283** | 0.010 |
| Model, LoRA with retrieved examples | 0.241 | 0.049 |
| Best recited training layout per family | 0.436 | |
| **Script, generic parts only** | **0.608** | 0.138 |
| **Script, full** | **0.812** | 0.186 |

- **Retrieval helps a little.** Retrieved examples beat random ones by 0.057 (95% interval 0.019 to 0.098), but 0.086 is still close to nothing. About a third of the answers copied a shown example's structure.
  Adding retrieval to the fine-tuned model showed no gain.
- **The model does not follow a new field order: now a planned result.** On 48 new array formats it scored 0.833 on new widths and 0.313 on new orders. It answered in the training order 46 times out of 48.
- **The training data is a large part of the reason, at least in a smaller model.** With a 1.5B model and three seeds, training on mixed field orders raised scores on those orders from 0.27 to 0.89, and mixed widths
  raised wide fields from 0.54 to 0.98. It did not generalize further: combining the two was not shown to work (0.67, needed 0.80), and no training mix helped on the wide set (0.25 to 0.29).
- **The full script on the wide set:** 0.977 on the five original families, 0.353 on the three new ones (generic: 0.724 and 0.287).
- **The script's lead belongs to the families its author knew.** On the original five it holds up on new layouts. On new families and real files it does not.
- **Real formats are judged strictly.** The [files and the answer key](benchmarks/README.md) come from other people's software. Neighbouring constants cannot be told apart from
  eight files, so 1.0 is out of reach there.
- **Unseen files change little.** Every saved grammar was also run on eight new files of its format. The largest drop is 0.044.

## Planned and exploratory findings

| Finding | Status |
|---|---|
| Prompting and fine-tuning both failed their gates | Planned: thresholds fixed first |
| Exact structure on unseen layouts: "no evidence" of reading structure | Planned: bands fixed first |
| Full script 0.949, generic script 0.889 against the model's 0.575 | Planned: bands fixed first |
| Byte order: unresolved in the first probe, a shortcut in the second | Planned |
| Scripts and all model arms on the wide set and on real formats | Planned: sets and measures fixed first |
| Retrieved examples beat random ones, slightly | Planned |
| Model adapts widths but not field order, on 48 new formats | Planned, after an exploratory first look (7/7 and 0/9) |
| Varying order or width in training helps a 1.5B model on that same thing; combining not shown | Planned |
| Chunk changes (0/16) | **Exploratory:** grouped after seeing the answers |
| Training order recited in 46 of 48 answers | **Exploratory** |
| Memorization ceiling of 0.708, picking the best layout per format | **Exploratory** |
| Results by family, failure modes of the script, layout overlap without names | **Exploratory** |

## One example

The model gets eight files like this one and must write a grammar in [Kaitai Struct](https://kaitai.io), a language for describing file formats.
Here is the smallest file of format `rep_0014`, whole:

```
00000000: 57 46 4b 4f 00 4b 11 6e 3d 78 03 f0 38 78 08 be  WFKO.K.n=x..8x..
00000010: 30 78 03 81 64 78 08 7f 79 78 08 a2 9b 78 03 a1  0x..dx..yx...x..
00000020: 54 78 08 d3 f6 78 03 0b 86 78 08 f7 0d 78 08 b9  Tx...x...x...x..
00000030: 5a 78 03 20 34 78 08 49 19 78 03 50 10 78 03 e6  Zx. 4x.I.x.P.x..
00000040: d4 78 08 d8 5c 78 08 a1 6f 78 03                 .x..\x..ox.
```

`57 46 4b 4f` is a signature, `00 4b` is the file size (75) and `11` is a count (17). Then come 17 records of 4 bytes. The `78` that
returns every 4 bytes is always the **third** byte of its record.

<table>
<tr><th>The truth</th><th>The fine-tuned model (score 0.34)</th></tr>
<tr><td>

```yaml
seq:
  - {id: magic, contents:
     [0x57, 0x46, 0x4b, 0x4f]}
  - {id: file_len, type: u2}
  - {id: num_records, type: u1}
  - {id: records, type: record,
     repeat: expr,
     repeat-expr: num_records}
types:
  record:
    seq:
      - {id: reading, type: u2}
      - {id: marker, type: u1}
      - {id: status, type: u1}
```

</td><td>

```yaml
seq:
  - {id: magic, contents:
     [0x57, 0x46, 0x4b, 0x4f]}
  - {id: file_len, type: u2}
  - {id: num_records, type: u1}
  - {id: records, type: record,
     repeat: expr,
     repeat-expr: num_records}
types:
  record:
    seq:
      - {id: marker, type: u1}
      - {id: reading, type: u2}
      - {id: status, type: u1}
```

</td></tr>
</table>

So the first records are really cut like this, and the model cuts them like that:

| | Record 1 | Record 2 | Record 3 |
|---|---|---|---|
| Truth: `reading`, `marker`, `status` | `6e 3d` · `78` · `03` | `f0 38` · `78` · `08` | `be 30` · `78` · `03` |
| Model: `marker`, `reading`, `status` | `6e` · `3d 78` · `03` | `f0` · `38 78` · `08` | `be` · `30 78` · `03` |

The outer structure is right, and so is the record size. But every record in training started with a constant `marker` byte, so the model puts one
first here too, although that byte varies from record to record and the constant `78` is two places later. The model even labelled its answer
`train_0304`, the name of a training format with the same record layout. Both versions of the script find every boundary in this format.

**[See more examples byte by byte](docs/demo.html)**: download the page and open it in a browser. (Line breaks added and the `meta` header left out. The full answer is in
[the raw output](results/kaggle_recombination_v1/recombination_part1_runs.jsonl).)

## Limitations

- **Train and test come from one generator** with five building blocks: a fixed header, a length-prefixed string, a counted array, tagged chunks and
  a fixed array. Each format uses one.
- **"Unseen layouts" are new combinations of those same building blocks,** not real formats and not new kinds of structure.
- **Only eight real formats.** Everything does badly on them, the scripts included.
- **One model, one training budget:** 600 formats, 2 epochs, one run, one seed. Changes to the training itself were only tried on
  smaller models (1.5B and 2B). Data size and training length were planned but not run.
- **18 of the 20 familiar test layouts appear in training** (19 without field names). That is why 0.935 is not evidence of generalization.
- **The script's author also wrote the generator.** That affects the size of the script's lead, not the finding: with the generator-informed parts deleted it still scores 0.889. The parts were
  [classified](results/differ_generic_rules.md) and the reading fixed before that run, but by the same author, who had already seen the full script's scores.
  Two engineers who [classified the heuristics blind](results/differ_generic_results.md#blind-check-of-the-classification) would both have deleted less, so 0.889 is a conservative figure.
- **The generic script gets some credit without understanding.** It cuts fixed arrays into the right fields without noticing that they repeat. Setting those four formats to 0 gives 0.689. Setting the four
  chunk formats to 0 instead, the closest call in the classification, also gives 0.689. Doing both gives 0.489, which is below the model.
- **The full script has real failure modes.** In `var_0005` it loses a string boundary because the byte after the text is printable in 6 of 8 samples, about a 3.4% chance per format. It misreads two of the
  five two-byte `flags` fields (`fmt_0003`, `var_0003`) and gets two others right by luck, though that luck adds nothing to its score. Twice it mistakes a status byte for a record count (`rep_0026`, `rep_0031`).
- **The answer key has a known error, recorded but not fixed.** It wrongly treats 7 boundaries in the follow-up set as impossible to determine. A [full scan](results/determinability_check.md) found no more of that kind.
  The key was pre-registered, so it is not edited after results exist. A corrected version is [scored beside it](results/replay/tables.md): the model moves from 0.415 to 0.421. **The finding does not depend on it:** the model is below the memorization ceiling as registered (0.575 against 0.618) and
  with every disputed boundary scored (0.573 against 0.593).
- **0.618 assumes a memorizer that recites one layout per format type.** One that could pick the best training layout for each file would reach 0.708.
  The model is below both. The first rule assumes only that the format's family is recognized. The second assumes the best layout is always chosen, which needs the answer key.
- **Small samples:** 4 formats per type in each 20-format set. Resampling distinct layouts, the model trails the full script on unseen layouts by 0.374 (95% interval 0.135 to 0.603) and the
  generic one by 0.314 (0.089 to 0.545).
- **The main metric counts boundaries, not meaning.** Names, length and count references, array structure and exact structure without names are
  [scored separately](results/replay/tables.md). On unseen layouts the model gets 8 of 20 structures right if names are ignored, 2 of 20 if they count.
- **The 16-of-64 count in the follow-up test is not load-bearing.** Its reading depends on which of two baselines is used. See
  [the details](results/recombination_results.md).

## How it works

```mermaid
flowchart LR
    G["Generator<br/>5 building blocks"] --> S["Formats<br/>8 sample files each"]
    G --> T["True field positions"]
    S --> P["Prompt only"]
    S --> L["LoRA fine-tuned"]
    S --> D["Script, no ML"]
    P --> K[".ksy grammar"]
    L --> K
    D --> K
    K --> C["ksc compile"]
    C --> R["Parser runs sandboxed<br/>on all 8 samples"]
    R --> B["Field spans"]
    B --> F["F1 score"]
    T --> F
```

Every answer takes the same path, whoever wrote it. A grammar that fails to compile, or fails on any one sample, scores 0. Boundaries that anybody could
guess (the signature, the file length and "the rest of the file") do not count. Rules and thresholds were committed before each scored run.

## Reproduce

You need Docker. This rebuilds the formats from their seeds, checks their hashes, and runs the tests, both scripts and the chart:

```bash
docker build -t coldread:py3.13 docker/
docker run --rm -v "$PWD":/work coldread:py3.13 python -m pytest -q
docker run --rm -v "$PWD":/work coldread:py3.13 python scripts/differ_run.py differ_check.json          # full script, about 30 s
docker run --rm -v "$PWD":/work coldread:py3.13 python scripts/differ_generic_run.py generic_check.json # generic only
docker run --rm -v "$PWD":/work coldread:py3.13 python scripts/headline_chart.py
```

To rescore every saved answer and rebuild all comparison tables, without a GPU (a few minutes; it stops if any published score is not reproduced exactly):

```bash
docker run --rm -v "$PWD":/work coldread:py3.13 python scripts/replay.py
```

To redo the analysis of the 104 saved follow-up answers:

```bash
docker run --rm -v "$PWD":/work coldread:py3.13 python scripts/recombination_report.py \
  results/kaggle_recombination_v1 results/recombination_formats.json recombination_check.json
```

The model runs need Kaggle with two T4 GPUs. Put your own username in `kernel/kernel-metadata.json`, then run
`KERNEL_MODE=pilot bash scripts/build_kernel.sh` (prompt only) or `KERNEL_MODE=lora KERNEL_TIMEOUT_S=<seconds>` (training took 7.8 hours, then scoring).
The trained adapter is a [release download](https://github.com/sahiti3636/ColdRead/releases/tag/lora-v10), described in its [model card](docs/MODEL_CARD.md).

| Pinned | Version |
|---|---|
| Model | Qwen2.5-Coder-7B-Instruct, revision `c03e6d358207e414f1eca0bb1891e29f1db0e242`, fp16 |
| Python | 3.13 |
| Kaitai compiler and Python runtime | 0.11, 0.11 |
| torch, transformers | 2.11.0+cu130, 5.20.2 |
| accelerate, peft | 1.15.0, 0.22.0 |
| Kaggle CLI | 2.0.0 |
| Seeds | test 20261223, training 555001, unseen layouts 888013, follow-up 900001 |

## Where to look

| File | What it holds |
|---|---|
| [pilot_report.md](results/pilot_report.md) | The main report, all arms and gates |
| [differ_rules.md](results/differ_rules.md), [differ_results.md](results/differ_results.md) | The full script: rules first, then results |
| [differ_generic_rules.md](results/differ_generic_rules.md), [differ_generic_results.md](results/differ_generic_results.md) | The generic-only version: what was deleted and why, then results |
| [replay/tables.md](results/replay/tables.md) | Every arm on every set, all measures, corrected key, intervals |
| [extension_rules.md](results/extension_rules.md), [extension_results.md](results/extension_results.md) | The wider tests: rules first, then results |
| [MODEL_CARD.md](docs/MODEL_CARD.md), [demo.html](docs/demo.html) | The adapter, and answers shown byte by byte |
| [determinability_check.md](results/determinability_check.md) | The check of the answer key, and its known error |
| [lora_notes.md](results/lora_notes.md) | Fine-tuning: rules, bands and full results |
| [recombination_rules.md](results/recombination_rules.md), [recombination_results.md](results/recombination_results.md) | The follow-up test: what the model memorized, and byte order |
| [src/coldread/](src/coldread/) | Generator, renderer, sandbox, scorer, training and both scripts (`differ.py`, `differ_generic.py`) |
