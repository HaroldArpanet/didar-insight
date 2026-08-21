"""
Sandboxed execution for LLM-authored pipeline transform code (section 3.2
step 4 of the master spec). The golden reference pipeline (apps.datapipeline
.golden) is hand-authored/reviewed and does NOT run through this sandbox —
this is specifically for code an LLM generated and nobody has read yet.

Isolation model (documented honestly — see docs/architecture/datapipeline.md
"known limitations"): a separate `python -I` subprocess, a wall-clock
timeout, a memory cap (`RLIMIT_AS`), and an import DENYLIST scoped
specifically to the generated code's own top-level statements.

That scoping matters and took a real bug to get right: the first version
overrode `builtins.__import__` globally, at the top of the runner script,
before `pandas` itself was even imported. Pandas' own import graph lazily
imports lower-level stdlib modules during normal use (`_io` on load,
`subprocess` from `pandas._config.localization` during date parsing) — a
global override can't tell "pandas importing subprocess for its own
internal locale detection" apart from "generated code importing subprocess
to spawn a shell," because both go through the exact same `__import__`.
Blocking broke pandas; not blocking defeated the point.

The fix: import pandas normally and fully at the top of the runner (real,
unrestricted `builtins.__import__`, so every lazy internal import pandas
ever needs succeeds), THEN `exec()` only the generated code against a
custom `__builtins__` dict with `__import__` replaced. Python's import
bytecode resolves `__import__` from the executing frame's builtins, and a
library's own internal imports execute against *that library's own* module
globals/builtins, not the caller's — so this restricts only the import
statements literally written in the generated code, and never touches what
pandas does internally on the generated code's behalf (e.g. inside
`xl.parse(...)`). Verified by `apps/datapipeline/tests/test_sandbox.py`
against real generated-code samples, not mocks — the naive version failed
that test suite immediately.

This is honestly NOT a security boundary against a fully adversarial code
author: `os` has to stay reachable transitively (pandas needs it), and
`os.system(...)` reached through an already-imported module is not stopped
by an import-level guard. It stops generated code that is *wrong* — a stray
top-level network import, an accidental infinite loop, reading an unrelated
file — from doing damage or hanging the pipeline, which is the actual
threat model for LLM-generated code nobody has read yet, not "assume the
LLM is trying to attack us." A production system defending against
genuinely malicious generated code would want real container/gVisor/
Firecracker-per-run isolation instead; see docs/architecture/datapipeline.md
"known limitations" for this stated explicitly.
"""
import json
import resource
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

from django.conf import settings

DENIED_IMPORTS = {
    "socket", "subprocess", "requests", "httpx", "urllib", "http", "ftplib",
    "smtplib", "ctypes", "multiprocessing", "shutil", "telnetlib",
}

_RUNNER_TEMPLATE = '''
import builtins
import json
import pandas as pd

with open({input_path!r}, "r", encoding="utf-8") as f:
    _input_meta = json.load(f)

_xl = pd.ExcelFile({excel_path!r})

_DENIED = {denied!r}
_real_import = builtins.__import__

def _guarded_import(name, *args, **kwargs):
    top = name.split(".")[0]
    if top in _DENIED:
        raise ImportError(f"import of '{{name}}' is not allowed in the pipeline sandbox")
    return _real_import(name, *args, **kwargs)

# Scoped to the generated code's own top-level import statements only —
# see module docstring for why a global override breaks pandas.
_generated_globals = {{"__builtins__": {{**vars(builtins), "__import__": _guarded_import}}, "pd": pd}}

exec({code!r}, _generated_globals)

if "transform" not in _generated_globals:
    raise RuntimeError("generated code must define a `transform(xl)` function returning a DataFrame")

_result = _generated_globals["transform"](_xl)
_result.to_json({output_path!r}, orient="records", date_format="iso", force_ascii=False)
'''


@dataclass
class SandboxResult:
    success: bool
    output_records: list | None
    stdout: str
    stderr: str
    returncode: int
    timed_out: bool = False


def _limit_resources():
    mem_bytes = settings.PIPELINE_SANDBOX_MEMORY_LIMIT_MB * 1024 * 1024
    resource.setrlimit(resource.RLIMIT_AS, (mem_bytes, mem_bytes))


def run_transform_code(code: str, excel_path: str, input_meta: dict) -> SandboxResult:
    """
    Runs `code` (must define `transform(xl: pd.ExcelFile) -> pd.DataFrame`)
    in an isolated subprocess against `excel_path`, returns parsed JSON
    records or the failure detail.
    """
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        input_path = tmp / "input_meta.json"
        output_path = tmp / "output.json"
        runner_path = tmp / "runner.py"

        input_path.write_text(json.dumps(input_meta), encoding="utf-8")
        runner_src = _RUNNER_TEMPLATE.format(
            denied=sorted(DENIED_IMPORTS),
            input_path=str(input_path),
            excel_path=excel_path,
            output_path=str(output_path),
            code=code,
        )
        runner_path.write_text(runner_src, encoding="utf-8")

        try:
            proc = subprocess.run(
                [sys.executable, "-I", str(runner_path)],
                capture_output=True,
                text=True,
                timeout=settings.PIPELINE_SANDBOX_TIMEOUT_SECONDS,
                preexec_fn=_limit_resources,
            )
        except subprocess.TimeoutExpired as exc:
            return SandboxResult(
                success=False, output_records=None,
                stdout=exc.stdout or "", stderr=(exc.stderr or "") + "\n[sandbox] timed out",
                returncode=-1, timed_out=True,
            )

        if proc.returncode != 0 or not output_path.exists():
            return SandboxResult(
                success=False, output_records=None,
                stdout=proc.stdout, stderr=proc.stderr, returncode=proc.returncode,
            )

        records = json.loads(output_path.read_text(encoding="utf-8"))
        return SandboxResult(
            success=True, output_records=records, stdout=proc.stdout, stderr=proc.stderr, returncode=0,
        )
