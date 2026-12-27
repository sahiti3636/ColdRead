"""Compare grammars without their field names, keeping what lengths and repeat counts refer to."""

import re

import yaml

WORD = re.compile(r"[A-Za-z_][\w.]*")
KEPT = ("type", "size", "size-eos", "repeat", "repeat-expr", "repeat-until", "encoding", "if", "terminator", "process")


def parse(ksy: str) -> dict | None:
    try:
        doc = yaml.safe_load(ksy)
    except (yaml.YAMLError, ValueError, RecursionError):
        return None
    return doc if isinstance(doc, dict) and isinstance(doc.get("seq"), list) else None


def items(seq) -> list[dict]:
    return [f for f in seq if isinstance(f, dict)] if isinstance(seq, list) else []


def subtype(doc: dict, name) -> list[dict]:
    kinds = doc.get("types")
    body = kinds.get(name) if isinstance(kinds, dict) and isinstance(name, str) else None
    return items(body.get("seq")) if isinstance(body, dict) else []


def normal_form(ksy: str) -> tuple | None:
    """Every field in order, sub-types expanded, names replaced by positions. None if it is not a readable grammar.

    A name inside `size`, `repeat-expr` and so on becomes the position of the field it refers to, so two grammars match
    only if their lengths and counts come from the same fields. The signature's bytes and the byte order are left out."""
    doc = parse(ksy)
    if doc is None:
        return None

    def expand(fields: list[dict], outer: tuple[dict, ...], depth: int) -> tuple:
        here = {str(f.get("id")): i for i, f in enumerate(fields)}
        scopes = (*outer, here)

        def rename(match) -> str:
            level, parts = len(scopes) - 1, match.group(0).split(".")
            while parts and parts[0] in ("_root", "_parent"):
                level = 0 if parts.pop(0) == "_root" else level - 1
            if parts and 0 <= level < len(scopes) and parts[0] in scopes[level]:
                return ".".join([f"@{len(scopes) - 1 - level}:{scopes[level][parts[0]]}", *parts[1:]])
            return match.group(0)

        out = []
        for f in fields:
            inner = subtype(doc, f.get("type"))
            entry = []
            for key in KEPT:
                if key not in f or f[key] is False:
                    continue
                if key == "type":
                    entry.append((key, expand(inner, scopes, depth + 1) if inner and depth < 5 else str(f[key])))
                elif key == "repeat-until":  # `_.x` is a field of the item just read
                    names = {str(x.get("id")): i for i, x in enumerate(inner)}
                    entry.append((key, re.sub(r"\b_\.(\w+)", lambda m: f"_.@{names.get(m.group(1), m.group(1))}", str(f[key]))))
                else:
                    entry.append((key, WORD.sub(rename, str(f[key])) if key in ("size", "repeat-expr", "if") else str(f[key])))
            if "contents" in f:
                entry.append(("contents", len(f["contents"]) if isinstance(f["contents"], (list, str)) else 1))
            out.append(tuple(entry))
        return tuple(out)

    return expand(items(doc["seq"]), (), 0)


def references(ksy: str) -> list[tuple[str, tuple[str, ...], str]]:
    """(what is set, path of the field whose size or count is set, name it comes from) for every one-name reference."""
    doc, found = parse(ksy), []
    if doc is None:
        return found

    def visit(fields: list[dict], path: tuple[str, ...], depth: int) -> None:
        for f in fields:
            where = (*path, str(f.get("id")))
            for key, what in (("size", "length"), ("repeat-expr", "count")):
                for name in re.findall(r"[A-Za-z_]\w*", str(f.get(key, ""))):
                    if name not in ("_root", "_parent"):
                        found.append((what, where, name))
            inner = subtype(doc, f.get("type"))
            if inner and depth < 5:
                visit(inner, where, depth + 1)

    visit(items(doc["seq"]), (), 0)
    return found


def structure_form(ksy: str) -> tuple | None:
    """`normal_form` without differences of spelling: a 4-byte signature written as a number, `u2le` for `u2`, text for bytes.

    Byte order is scored on its own, so a suffix that states it is dropped here."""
    form = normal_form(ksy)
    if form is None:
        return None

    def plain(fields: tuple) -> tuple:
        out = []
        for field in fields:
            entry = {k: v for k, v in field if k != "encoding"}
            if isinstance(entry.get("type"), tuple):
                entry["type"] = plain(entry["type"])
            elif entry.get("type") == "str":
                del entry["type"]
            elif "type" in entry:
                entry["type"] = re.sub(r"^([usf][248])(le|be)$", r"\1", entry["type"])
            out.append(tuple(sorted(entry.items(), key=lambda kv: kv[0])))
        return tuple(out)

    fields = list(plain(form))
    if fields and dict(fields[0]) in ({"contents": 4}, {"type": "u4"}, {"size": "4"}):
        fields[0] = (("signature", 4),)
    return tuple(fields)
