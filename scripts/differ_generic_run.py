"""Run the generic-only differ through the full differ's runner, changing only which `infer` answers.

Usage: differ_generic_run.py <out.json>  (Linux only; run once)
"""

import json
import sys
from pathlib import Path

import differ_run
from coldread.differ_generic import infer


def band(varied_f1: float) -> str:
    if varied_f1 >= 0.575:
        return "the conclusion holds without generator knowledge"
    return ("the advantage depends partly on knowing the format family" if varied_f1 >= 0.40
            else "generator knowledge does most of the work: 0.949 is an upper bound")


if __name__ == "__main__":
    differ_run.infer, differ_run.band = infer, band
    differ_run.main()
    for name, block in json.loads(Path(sys.argv[1]).read_text())["sets"].items():
        without = sum(r["earned_f1"] for r in block["rows"] if r["idiom"] != "tlv_chunks") / len(block["rows"])
        print(f"{name}: {block['earned_f1']:.4f}, with every chunk format set to 0: {without:.4f}")
