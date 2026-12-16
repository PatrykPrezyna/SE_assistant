# Validating a model

## Quick check

Validate without starting the server:

```
system-explorer <folder> --check
```

This prints every validation warning (see *Validation* in
[FEATURES.md](../FEATURES.md)) and exits nonzero if there are any, so it works as
a pre-commit or CI gate. A name that breaks a naming rule and a spelling the
official parser rejects are warnings too. It also prints each statement no
view shows (`not shown: …`), which does not change the exit code. `--print`
dumps the parsed model as JSON.

## Setting up the validation parsers

`system-explorer --check` is a fast, dependency-free sanity check built on this
tool's own pragmatic parser. It is good for CI gates, but it is **not** a
grammar. For real validation, use one (ideally both) of the two validators
that ship with the package.

### Official SysML v2 parser (preferred, spec-grade)

The OMG **pilot implementation** is the reference parser for the SysML v2
textual notation, with the full grammar, semantic checks, and standard-library
resolution. It is Java/Xtext-based and distributed as a Jupyter kernel
(`jupyter-sysml-kernel` on conda-forge). `system_explorer.official_check`
drives that kernel headlessly, so you get a one-command file check instead of
an interactive notebook.

One-time setup (needs conda; Java is bundled by the package):

```
conda create -n sysml -c conda-forge jupyter-sysml-kernel jupyter_client
%USERPROFILE%\miniconda3\envs\sysml\python.exe -m pip install "git+https://github.com/PatrykPrezyna/SE_assistant.git"
```

If conda fails with `CERTIFICATE_VERIFY_FAILED` (typical behind antivirus
HTTPS inspection, the same AVG family as the loopback issue in
[troubleshooting.md](troubleshooting.md)), tell conda to trust the Windows certificate store instead
of its bundled CA file: prefix the command with `CONDA_SSL_VERIFY=truststore`.

Then check a model folder. The folder semantics match `system-explorer`: every
`.sysml` file directly inside it, sent as one unit so references between
files resolve in any order. **Invoke the env's python directly**:

```
%USERPROFILE%\miniconda3\envs\sysml\python.exe -u -m system_explorer.official_check <folder>
```

The module imports nothing else from the package, so it also runs by file
path (`src/system_explorer/official_check.py`) without installing the package
into the env. To find the env's python on any machine, a *short-lived* probe
is fine: `conda run -n sysml python -c "import sys; print(sys.executable)"`.

**Do not run the check itself through `conda run`.** `conda run` never drains
the kernel JVM's console output, so the pipe fills and the whole run
deadlocks (observed as repeated 30-minute hangs). It also buffers all output
until the end even when it does work.

If `python.exe` is missing from the environment (an antivirus can remove
it), use `pythonw.exe` and send the output to a file:
`pythonw.exe -u -m system_explorer.official_check <folder> > check.txt 2>&1`.

**The explorer runs this check too.** Once the `sysml` environment exists,
**Set baseline** and **Save version** start it in the background, and the
result is in the header (see *Validation* in [FEATURES.md](../FEATURES.md)).
Set `SYSTEM_EXPLORER_SYSML_PYTHON` to the python of an environment with
another name or place, or to `off`.

Every `ERROR:`/`WARNING:` line the reference parser reports is printed with
its file name (and line/column), and the check exits nonzero if there were
any. Notes:

- **The first run is slow.** Kernel startup loads the ~200-file standard
  library, which can take 10+ minutes cold (antivirus scanning each file).
  Once the OS and antivirus caches are warm it drops to seconds. `--timeout`
  (default 900 s) covers both startup and each file's evaluation.
- A syntax error stops the parser before it checks references. Fix it and
  run the check again.
- The explorer accepts a few non-standard constructs that the official parser
  rejects. See "Dialect notes" in [FEATURES.md](../FEATURES.md).

### Fallback: JamieD sysml-v2-support parser (fast, community grammar)

When the conda env isn't available, or for a quick check after every edit
(this one is fast), use the parser bundled with the free VS Code / Cursor
extension **JamieD.sysml-v2-support** (`sysml-v2-lsp`, ANTLR-based: a
community grammar, not the reference one). It needs the extension installed
(VS Code or Cursor) and Node.js on PATH.

```
python -m system_explorer.jamied_check <folder-or-file>
```

Exit code 0 means clean; diagnostics are printed with file and line. The
module locates the extension's bundled MCP server automatically; override
that with the `SYSML_V2_LSP_MCP` environment variable. To give an AI agent the
same parser as an MCP tool, point its MCP config at
`node <extension>/node_modules/sysml-v2-lsp/dist/server/mcpServer.js` and
call the `validate` tool with `{ "code": "<file contents>" }`.

## Using an LLM coding agent as a modeling assistant

To make an agent (Cursor, Claude Code, …) a reliable SysML modeling
assistant, put a scoped rules or instructions file (`AGENTS.md`, a Cursor
rule, `CLAUDE.md`) in the **model** repo. A good one states:

1. **One model, many files.** Every `*.sysml` file directly in the folder is
   one combined model; cross-file `import`, `satisfy`, typing, and
   specialization must resolve across packages.
2. **Dialect.** Spec-compliant SysML v2 textual notation, with the official
   parser as the arbiter. In particular: requirement short names
   (`requirement <'REQ-123'> Name : Base`), and **quoted** satisfy
   references (`satisfy 'REQ-123';`). The explorer still reads an unquoted
   hyphenated reference, `actor def` and some other spellings the official
   grammar rejects, and warns on each one with the standard spelling (specs
   0102 and 0120; the list is in FEATURES.md, *Dialect notes*).
3. **How to validate, in order of preference.** First the official parser
   (`python -m system_explorer.official_check`, run once after a batch of
   edits; tell the agent it is slow by design and must not be killed or
   given a short timeout). Then the JamieD parser
   (`python -m system_explorer.jamied_check`) as a fast check after every
   edit. Never substitute `system-explorer --check` for either: it's a sanity
   check, not a grammar. The exit code must be 0 before finishing.
4. **Rules of thumb.** Prefer additive edits, update all cross-references
   when renaming, and summarize files touched and remaining diagnostics.

Also point the agent at [FEATURES.md](../FEATURES.md), so it knows exactly which
constructs the explorer parses and renders (and which warnings it emits)
when it edits models meant to be viewed here.
