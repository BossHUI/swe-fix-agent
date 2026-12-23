# SWE-Fix-Agent

> Repo-level autonomous bug-fixing agent powered by **symbol indexing** and an **execution feedback loop**.

SWE-Fix-Agent reads a bug report, understands a real code repository through its
abstract syntax tree and call graph (not generic vector search), samples multiple
candidate fixes, runs the test suite to verify them, and iterates until the bug is
resolved — producing a ready-to-apply unified diff.

The core philosophy follows the 2026 consensus:

```
Agent = Model + Harness
```

The model supplies the reasoning; the **harness** — context pruning, tool
orchestration, verification loops and guards — is what makes that reasoning
reliable. This project is a focused implementation of that harness for software
engineering.

---

## Highlights

- **Structural code understanding** — `tree-sitter` / stdlib `ast` extracts
  functions, classes, signatures and docstrings; a NetworkX call graph captures
  real caller/callee dependencies.
- **Context pruning** — only the relevant call chain is sent to the LLM, cutting
  context tokens dramatically while preserving cross-file dependencies.
- **Best-of-N patch search** — several independent fixes are sampled in parallel.
- **Execution feedback loop** — tests are executed automatically; failures are
  parsed into structured diagnoses (assertion vs exception vs syntax) that drive
  the next repair round.
- **Impact analysis** — the blast radius of a change is predicted and only the
  affected regression tests are selected.
- **Safety guards** — iteration caps, stuck-loop detection via patch similarity,
  and a token circuit breaker prevent runaway cost.
- **Local or Docker-sandboxed execution**, a CLI, a Python API and a benchmark
  harness.

---

## Architecture

```
                         ┌──────────────────────────────┐
                         │        Bug report / issue     │
                         └───────────────┬──────────────┘
                                         ▼
   ┌────────────────────────────────────────────────────────────────┐
   │  Code understanding layer                                       │
   │   AST parser  ──►  Symbol index  ──►  Call graph               │
   └───────────────────────────────┬────────────────────────────────┘
                                   ▼
   ┌────────────────────────────────────────────────────────────────┐
   │  Planning layer            │  Execution feedback layer          │
   │   Bug localizer (prune)    │   Test runner (pytest / docker)    │
   │   Patch generator (N)      │   Failure parser (A/B/C)           │
   └─────────────────────────────┴──────────────────────────────────┘
                                   ▲                   │
                                   └──── iterate ──────┘
   ┌────────────────────────────────────────────────────────────────┐
   │  Safety layer: impact analyzer · loop guard · token budget      │
   └────────────────────────────────────────────────────────────────┘
                                   ▼
                         unified diff (winning patch)
```

---

## Installation

Requires Python 3.9+.

```bash
git clone https://github.com/<your-user>/swe-fix-agent.git
cd swe-fix-agent
pip install -e .
```

Or install dependencies only:

```bash
pip install -r requirements.txt
```

Configure the model via environment variables (any OpenAI-compatible endpoint):

```bash
export LLM_API_KEY="sk-..."
export LLM_MODEL="gpt-4o"                 # or e.g. qwen/qwen3-32b
export LLM_BASE_URL="https://api.openai.com/v1"   # optional
```

---

## Quick start

Point the CLI at a **git** repository and give it a bug report:

```bash
swe-fix --repo /path/to/repo \
        --issue bug_report.txt \
        --hint-file src/calculator.py \
        --hint-symbol growth_rate \
        --save-patch fix.patch
```

Or pass the report inline:

```bash
swe-fix --repo /path/to/repo \
        --issue-text "growth_rate(50,100) returns 50 but should return 100."
```

Use `--no-apply` to leave the working tree untouched and only print the diff.

### Python API

```python
from swe_fix_agent.agent import FixAgent
from swe_fix_agent.utils.config import load_config

agent = FixAgent("/path/to/repo", load_config())
report = agent.fix(
    "growth_rate(50, 100) returns 50 but should return 100.",
    hint_files=["src/calculator.py"],
    hint_symbols=["growth_rate"],
)

print(report.success)
print(report.best_patch.diff)
```

---

## How it works

1. **Index** — the repository is parsed into symbols and a directed call graph.
2. **Localize** — seed symbols are found from traceback frames, explicit hints and
   identifier matching; the call graph expands them to a minimal relevant set.
3. **Generate** — the LLM returns full corrected file contents for N independent
   candidates, which are diffed against the originals.
4. **Verify** — each patch is applied, the impact-selected tests are run, and the
   patch is scored on test pass ratio, diff size and change scope.
5. **Iterate** — if the best patch still fails, its structured failure diagnosis
   is fed back into the next generation until a guard trips or the bug is fixed.
6. **Emit** — the winning unified diff is applied (or saved) and the working tree
   is restored on failure.

### Candidate scoring

```
score = 0.60 · test_pass_ratio
      + 0.25 · similarity_component      (smaller diff scores higher)
      + 0.15 · scope_component           (fewer changed files score higher)
```

Weights and all other behavior are configurable in
[`config/default.yaml`](config/default.yaml).

---

## Project structure

```
swe-fix-agent/
├── config/default.yaml            # all tunables
├── src/swe_fix_agent/
│   ├── agent.py                   # FixAgent orchestration + FixReport
│   ├── cli.py                     # `swe-fix` command
│   ├── indexer/                   # AST parser, symbol index, call graph
│   ├── planner/                   # bug localizer, patch generator
│   ├── runner/                    # test runner, failure parser, sandbox
│   ├── safety/                    # impact analyzer, loop guard
│   ├── llm/                       # OpenAI-compatible client + usage tracking
│   └── utils/                     # logger, config, git helpers
├── tests/
│   ├── fixtures/sample_repo/      # a small repo with a seeded bug
│   ├── test_indexer.py
│   ├── test_call_graph.py
│   ├── test_failure_parser.py
│   └── test_runner_integration.py
├── examples/demo.py
├── eval/benchmark.py
└── pyproject.toml
```

---

## Development

```bash
pip install -e ".[dev]"
pytest                      # run the test suite
black . && ruff check .     # format and lint
```

The deterministic components (indexer, call graph, failure parser) run fully
offline and are covered by tests without any API key.

---

## Roadmap

- [ ] Multi-language support via `tree-sitter` (currently Python-first)
- [ ] Automatic unit-test generation for changed symbols
- [ ] Patch self-review with static analysis (lint/type checks)
- [ ] Parallel multi-agent roles (reproducer / fixer / reviewer)
- [ ] SWE-bench-compatible evaluation adapter

---

## License

[MIT](LICENSE) © 2026 Guanghui Xue
