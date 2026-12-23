"""Wrapper around the Kaitai Struct compiler (ksc)."""

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

KSC = "kaitai-struct-compiler"
MAX_KSY_LINES = 500
KSC_TIMEOUT_S = 60


@dataclass
class CompileResult:
    ok: bool
    stderr: str
    module_path: Path | None = None


def ksc_version() -> str:
    out = subprocess.run([KSC, "--version"], capture_output=True, text=True, timeout=KSC_TIMEOUT_S)
    match = re.search(r"\d+\.\d+\S*", out.stdout + out.stderr)
    if not match:
        raise RuntimeError(f"cannot read ksc version from {out.stdout!r} {out.stderr!r}")
    return match.group(0)


def compile_ksy(ksy_text: str, out_dir: Path) -> CompileResult:
    """Compile a grammar to a Python parser that records `_debug` spans.

    `out_dir` must be fresh: the generated module is found by being the only .py in it.
    """
    n_lines = len(ksy_text.splitlines())
    if n_lines > MAX_KSY_LINES:
        return CompileResult(False, f"rejected: {n_lines} lines exceeds {MAX_KSY_LINES}")

    out_dir.mkdir(parents=True, exist_ok=True)
    if any(out_dir.glob("*.py")):
        raise ValueError(f"{out_dir} already contains generated code")
    ksy_path = out_dir / "grammar.ksy"
    ksy_path.write_text(ksy_text, encoding="utf-8")

    try:
        proc = subprocess.run(
            [KSC, "-t", "python", "--debug", "--outdir", str(out_dir), str(ksy_path)],
            capture_output=True, text=True, timeout=KSC_TIMEOUT_S,
        )
    except subprocess.TimeoutExpired:
        return CompileResult(False, f"ksc exceeded {KSC_TIMEOUT_S}s")

    modules = sorted(out_dir.glob("*.py"))
    if proc.returncode != 0 or len(modules) != 1:
        # Repair prompts quote this, so it must not contain a random temporary path.
        message = (proc.stderr or proc.stdout).replace(str(ksy_path), "grammar.ksy").replace(str(out_dir), ".")
        return CompileResult(False, message.strip())
    return CompileResult(True, proc.stderr.strip(), modules[0])
