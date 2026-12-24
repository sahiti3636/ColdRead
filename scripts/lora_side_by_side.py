"""Exact matches on both sets, per format and per idiom, and the pre-registered band for the varied set.

Usage: lora_side_by_side.py <frozen metrics.json> <varied metrics.json> <out.json>
"""

import json
import sys
from pathlib import Path


def band(matches: list[str]) -> str:
    """`matches` holds the idiom of each exact match on the varied set. Boundaries fixed before any result."""
    n, idioms = len(matches), len(set(matches))
    if n >= 5 and idioms >= 3:
        return "real structure reading"
    if n >= 3 and idioms >= 2:
        return "suggestive, not sufficient"
    return "no evidence"


def main() -> None:
    frozen, varied = (json.loads(Path(p).read_text())["rows"] for p in sys.argv[1:3])
    exact = {name: [r for r in rows if r["exact_structure"]] for name, rows in (("frozen", frozen), ("varied", varied))}
    idioms = list(dict.fromkeys(r["idiom"] for r in frozen))
    report = {
        "exact_matches": {name: {"yes": len(rows), "of": 20} for name, rows in exact.items()},
        "by_idiom": {i: {name: sum(r["idiom"] == i for r in rows) for name, rows in exact.items()} for i in idioms},
        "per_format": {i: {name: {r["format"]: r["exact_structure"] for r in rows if r["idiom"] == i}
                           for name, rows in (("frozen", frozen), ("varied", varied))} for i in idioms},
        "varied_band": band([r["idiom"] for r in exact["varied"]]),
        "payload_size": {name: {"formats_with_it": sum(r["payload_size_placed"] is not None for r in rows),
                                "placed": sum(bool(r["payload_size_placed"]) for r in rows),
                                "invented_where_absent": sum(bool(r["payload_size_invented"]) for r in rows)}
                         for name, rows in (("frozen", frozen), ("varied", varied))}}
    Path(sys.argv[3]).write_text(json.dumps(report, indent=1) + "\n")
    print(json.dumps({k: v for k, v in report.items() if k != "per_format"}, indent=1))


if __name__ == "__main__":
    main()
