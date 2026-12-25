"""Draw docs/headline.svg from the committed result files. Usage: headline_chart.py [out.svg]"""

import json
import sys
from pathlib import Path

RESULTS = Path(__file__).resolve().parent.parent / "results"
SURFACE, INK, MUTED, GRID = "#ffffff", "#191919", "#666666", "#e4e4e4"
LORA, DIFFER, GENERIC = "#257de0", "#f47230", "#00b894"
LEFT, RIGHT, TOP, BOTTOM = 60, 740, 110, 390


def numbers() -> dict:
    def load(name):
        return json.loads((RESULTS / name).read_text())

    def lora(name):
        rows = [json.loads(line) for line in (RESULTS / "kaggle_v10" / name).open()]
        first = [0 if r["enumerated"] else r["scores"]["earned"]["f1"] for r in rows if r["attempt"] == 1]
        return sum(first) / len(first)

    def ceiling(name):  # recognise the idiom, then recite its best training layout
        answers = load(name)["answers"]
        idioms = answers[0]["by_idiom"]
        return sum(max(a["by_idiom"][i] for a in answers) for i in idioms) / len(idioms)

    differ, generic = load("differ_results.json")["sets"], load("differ_generic_results.json")["sets"]
    return {"trained": (lora("lora_frozen_runs.jsonl"), generic["frozen"]["earned_f1"], differ["frozen"]["earned_f1"],
                        ceiling("fixed_answer_floor.json")),
            "unseen": (lora("lora_varied_runs.jsonl"), generic["varied"]["earned_f1"], differ["varied"]["earned_f1"],
                       ceiling("fixed_answer_floor_varied.json"))}


def y(value: float) -> float:
    return round(BOTTOM - value * (BOTTOM - TOP), 1)


def text(x, at, words, size=13, color=INK, anchor="start", weight=400) -> str:
    return (f'<text x="{x}" y="{at}" font-size="{size}" fill="{color}" text-anchor="{anchor}" '
            f'font-weight="{weight}">{words}</text>')


def bar(center: float, value: float, color: str, aside: bool = False) -> str:
    x0, x1, top = center - 12, center + 12, y(value)
    label = (text(x0 - 6, top + 14, f"{value:.3f}", 14, anchor="end", weight=600) if aside  # clear of the ceiling line
             else text(center, top - 7, f"{value:.3f}", 14, anchor="middle", weight=600))
    return (f'<path d="M{x0} {BOTTOM}V{top + 4}Q{x0} {top} {x0 + 4} {top}H{x1 - 4}Q{x1} {top} {x1} {top + 4}V{BOTTOM}Z" '
            f'fill="{color}"/>' + label)


def draw(data: dict) -> str:
    (seen_lora, seen_generic, seen_differ, seen_bar), (new_lora, new_generic, new_differ, new_bar) = data["trained"], data["unseen"]
    title = "On unseen layouts the fine-tuned model scores below memorization, and far below both scripts"
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 470" role="img" aria-label="{title}. Trained '
             f'layouts: model {seen_lora:.3f}, generic script {seen_generic:.3f}, full script {seen_differ:.3f}. Unseen layouts: '
             f'model {new_lora:.3f}, generic script {new_generic:.3f}, full script {new_differ:.3f}, memorization ceiling {new_bar:.3f}." font-family="system-ui, -apple-system, Segoe UI, '
             f'Helvetica, Arial, sans-serif">', f'<rect width="800" height="470" fill="{SURFACE}"/>',
             text(20, 32, title, 17, weight=600),
             text(20, 54, "Share of the real field boundaries recovered (mean earned-leaf boundary F1), 20 formats per group", 13, MUTED)]
    for x, color, name in ((20, LORA, "Fine-tuned 7B model (LoRA)"), (222, GENERIC, "Script, generic parts only"),
                           (416, DIFFER, "Script, full (author knew the generator)")):
        parts += [f'<rect x="{x}" y="70" width="12" height="12" rx="2" fill="{color}"/>', text(x + 18, 81, name)]
    for tick in (0, 0.25, 0.5, 0.75, 1):
        parts += [f'<line x1="{LEFT}" x2="{RIGHT}" y1="{y(tick)}" y2="{y(tick)}" stroke="{GRID}"/>',
                  text(LEFT - 8, y(tick) + 4, f"{tick:g}", 12, MUTED, "end")]
    for center, one, two, three, limit in ((210, seen_lora, seen_generic, seen_differ, seen_bar),
                                           (480, new_lora, new_generic, new_differ, new_bar)):
        parts += [bar(center - 60, one, LORA, one < limit), bar(center, two, GENERIC), bar(center + 60, three, DIFFER)]
    # The ceiling differs between the groups, so each line covers only its own.
    parts += [f'<line x1="98" x2="322" y1="{y(seen_bar)}" y2="{y(seen_bar)}" stroke="{MUTED}" stroke-width="1.5" stroke-dasharray="2 4"/>',
              text(94, y(seen_bar) + 4, f"{seen_bar:.3f}", 12, MUTED, "end"),
              f'<line x1="368" x2="592" y1="{y(new_bar)}" y2="{y(new_bar)}" stroke="{INK}" stroke-width="2" stroke-dasharray="6 4"/>',
              text(600, y(new_bar) - 3, f"{new_bar:.3f} memorization", 13, weight=600),
              text(600, y(new_bar) + 14, "ceiling: best recited", 13), text(600, y(new_bar) + 31, "layout per idiom", 13)]
    parts += [f'<line x1="{LEFT}" x2="{RIGHT}" y1="{BOTTOM}" y2="{BOTTOM}" stroke="{MUTED}"/>',
              text(210, 412, "Trained layouts", 14, anchor="middle", weight=600),
              text(210, 430, "frozen set, 18 of 20 seen in training", 12, MUTED, "middle"),
              text(480, 412, "Unseen layouts", 14, anchor="middle", weight=600),
              text(480, 430, "varied set, 0 of 20 seen in training", 12, MUTED, "middle"),
              text(20, 458, "No machine learning in either script. Same scorer for all. The model trained on 600 formats from the same generator.", 12, MUTED),
              "</svg>"]
    return "\n".join(parts) + "\n"


if __name__ == "__main__":
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else RESULTS.parent / "docs" / "headline.svg"
    data = numbers()
    out.write_text(draw(data))
    print(data)
