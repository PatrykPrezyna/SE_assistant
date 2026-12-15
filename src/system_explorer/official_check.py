"""Validate a folder of .sysml files with the OFFICIAL SysML v2 parser.

Drives the OMG pilot implementation (the reference Xtext parser, with the
full standard library) through its Jupyter kernel, `jupyter-sysml-kernel`.
Complementary to `system-explorer --check`: that one is a fast, dependency-
free sanity check; this one gives spec-grade syntax and semantic
diagnostics, but needs Java 21+ and the kernel installed (see the
"Setting up the validation parsers" section of docs/validation.md).

Every .sysml file directly inside <folder> (not recursive, name-sorted —
the same set system-explorer serves) is sent to the kernel as one unit, so
a reference resolves whatever file it points to, also when two files refer to
each other. Line numbers are given in the file they belong to. Exits nonzero
if the parser reports any ERROR/WARNING lines. A syntax error stops the
parser before it checks references: fix it and run the check again.

Ships with the system_explorer package but imports nothing from it, and
imports jupyter_client only when run, so the explorer itself stays
stdlib-only. It must run under a python that HAS jupyter_client (the conda
env with the kernel), so invoke that env's python DIRECTLY — as a module
once this package is installed into that env, or by file path:

    %USERPROFILE%\\miniconda3\\envs\\sysml\\python.exe -u -m system_explorer.official_check <folder>

Do not run it through `conda run`: that never drains the kernel JVM's
console output, the pipe fills, and the run deadlocks (short probe
one-liners like `conda run -n sysml python -c "import sys; ..."` are fine).
"""

import argparse
import bisect
import json
import re
import sys
from pathlib import Path


_POSITION = re.compile(r"\s*\([^()]*line : (\d+) column : (\d+)\)\s*$")


def combine(sources):
    """`(text, starts)`: the sources as one text, and the line each starts on."""
    parts, starts, line = [], [], 1
    for source in sources:
        source = source.lstrip("\ufeff").rstrip("\r\n") + "\n"
        starts.append(line)
        parts.append(source)
        line += source.count("\n")
    return "".join(parts), starts


def diagnostics(output, names, starts):
    """`(file name or "", message)` for each ERROR/WARNING line of the kernel."""
    found = []
    for line in output.splitlines():
        if "ERROR" not in line and "WARNING" not in line:
            continue
        line = line.strip()
        match = _POSITION.search(line)
        if not match:
            found.append(("", line))
            continue
        number = int(match.group(1))
        index = max(bisect.bisect_right(starts, number) - 1, 0)
        found.append((names[index], f"{line[:match.start()]} "
                      f"(line {number - starts[index] + 1}, column {match.group(2)})"))
    return found


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("folder", help="folder containing .sysml files")
    ap.add_argument("--kernel", default="sysml", help="Jupyter kernel name")
    ap.add_argument(
        "--timeout", type=int, default=900,
        help="seconds to allow for kernel startup and for the check. "
             "Startup includes loading the ~200-file standard library, "
             "which can take >10 minutes cold (antivirus scanning) but "
             "runs in a couple of minutes once the OS file cache is warm",
    )
    ap.add_argument(
        "--json", metavar="FILE",
        help="also write the result to FILE, as {\"files\": [name], "
             "\"problems\": [{\"file\", \"message\"}]}. The file is written "
             "only when the check finished",
    )
    args = ap.parse_args()

    try:
        from jupyter_client.manager import start_new_kernel
    except ImportError:
        sys.exit(
            "jupyter_client is not installed in this python.\n"
            "Invoke the conda env's python directly (NOT via `conda run`,\n"
            "which deadlocks on the kernel's console output), e.g.:\n"
            f"  %USERPROFILE%\\miniconda3\\envs\\sysml\\python.exe -u "
            f"-m system_explorer.official_check {args.folder}"
        )

    folder = Path(args.folder).resolve()
    if not folder.is_dir():
        sys.exit(f"not a folder: {folder}")
    files = sorted(folder.glob("*.sysml"), key=lambda p: p.name)
    if not files:
        sys.exit(f"no .sysml files found directly in {folder}")

    print(f"Starting kernel '{args.kernel}' (JVM startup takes a moment)...")
    km, kc = start_new_kernel(
        kernel_name=args.kernel, startup_timeout=args.timeout
    )
    chunks = []

    def collect(msg):
        mtype = msg["msg_type"]
        content = msg["content"]
        if mtype == "stream":
            chunks.append(content["text"])
        elif mtype == "execute_result":
            chunks.append(content["data"].get("text/plain", ""))
        elif mtype == "error":
            chunks.append("\n".join(content.get("traceback", [])))

    names = [p.name for p in files]
    text, starts = combine([p.read_text(encoding="utf-8") for p in files])
    try:
        kc.execute_interactive(
            text, output_hook=collect, allow_stdin=False, timeout=args.timeout,
        )
    finally:
        kc.stop_channels()
        km.shutdown_kernel(now=True)

    found = diagnostics("".join(chunks), names, starts)
    if args.json:
        Path(args.json).write_text(json.dumps({
            "files": names,
            "problems": [{"file": where, "message": message}
                         for where, message in found],
        }), encoding="utf-8")
    for name in names:
        bad = [message for where, message in found if where == name]
        for message in bad:
            print(f"{name}: {message}")
        if not bad:
            print(f"{name}: OK")
    for where, message in found:
        if not where:
            print(message)

    if found:
        sys.exit(f"{len(found)} problem(s) reported by the official parser")
    print(f"OK - official parser reports no problems in {len(files)} file(s)")


if __name__ == "__main__":
    main()
