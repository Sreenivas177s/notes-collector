# Notes Collector — Project Context

> Reference file for LLMs editing this codebase. Read this first before making changes.

## What This Project Does

Converts academic source files (PDF, PPT, DOCX, transcripts) into a structured Obsidian vault of study notes for exam preparation. Uses a local LLM (LM Studio, Ollama, etc.) via OpenAI-compatible API to analyze content and generate notes.

## Architecture

```
cli.py                          ← Single-file CLI entry point (~560 lines)
notes-collector/
├── scripts/
│   ├── extract.py              ← MarkItDown wrapper (file → markdown)
│   ├── manage_state.py         ← State machine (vault-state.json CRUD)
│   └── validate.py             ← Quality scoring (0-100 per topic file)
└── references/
    ├── note-template.md        ← Mandatory note structure (YAML frontmatter + sections)
    └── vault-structure.md      ← Vault directory layout conventions
.github/agents/
└── notes-collector.agent.md    ← VS Code Copilot agent definition
```

### How It Runs

Two modes, same pipeline:

| Mode | How to invoke | LLM source |
|------|--------------|------------|
| **CLI** (standalone) | `notes-collector process ...` | Local LM server (LM Studio default) |
| **Agent** (VS Code) | Copilot Chat → select "Notes Collector" | VS Code Copilot model |

### Pipeline (8 steps, always in order)

```
REGISTER → EXTRACT → ANALYZE → CREATE → COURSE → INDEX → VALIDATE → CLEANUP
```

1. **REGISTER** — Add source to `vault-state.json` with metadata (course, week, trimester)
2. **EXTRACT** — Convert file to markdown via MarkItDown (or direct read for `.txt`)
3. **ANALYZE** — LLM identifies distinct topics → JSON array
4. **CREATE** — LLM generates one `.md` file per topic using the template
5. **COURSE** — Create/update `vault/_Courses/<course>.md` overview page
6. **INDEX** — Update `vault/_Index.md` master index
7. **VALIDATE** — Score quality metrics (frontmatter, template, links, exam markers)
8. **CLEANUP** — Mark completed in state, remove source/extracted files

### State Machine (`vault-state.json`)

Source status flow: `pending → extracting → extracted → processing → completed`

State enables resumability — interrupted runs pick up where they left off.

## Key Design Decisions

- **Single-file CLI** — `cli.py` is the only module. No package imports between files. Scripts in `notes-collector/scripts/` are invoked via `subprocess.run()`, not imported.
- **Template-driven output** — Notes follow `references/note-template.md` exactly. LLMs succeed because structure is explicit, not creative.
- **Workspace-relative paths** — All paths resolve from the workspace root. `_resolve_workspace()` checks: (1) `--workspace` flag, (2) `__file__` parent if `notes-collector/` exists there, (3) CWD.
- **No API keys required** — Default backend is LM Studio at `http://127.0.0.1:8854/v1` with key `lm-studio`.
- **markitdown is optional** — Listed under `[project.optional-dependencies]` in `pyproject.toml` to avoid install conflicts. Core CLI only needs `requests`.

## File Locations & Conventions

| Path | Purpose |
|------|---------|
| `sources/` | Drop source files here (gitignored) |
| `extracted/` | Intermediate markdown from MarkItDown (auto-cleaned) |
| `vault/` | Obsidian vault output root |
| `vault/_Index.md` | Master index |
| `vault/_Courses/<course>.md` | Course overview pages |
| `vault/<course-kebab>/` | Topic note files |
| `vault-state.json` | Processing state (tracked in git) |
| `vault_haiku/`, `vault_gpt-mini/` | Demo vaults from model comparison runs (gitignored) |
| `backup/` | Original source PDFs for reference (gitignored) |

### Naming Conventions

- **Topic files**: kebab-case, e.g. `binary-search-tree.md`
- **Course dirs**: kebab-case of course name, e.g. `data-structures/`
- **Wikilinks**: `[[course-name/topic-name|Display Name]]`
- **Exam markers**: `⭐` emoji and `#exam-likely` tag

## Dependencies

```
Python >= 3.10
requests >= 2.28        (required — HTTP client for LLM API)
markitdown[all] >= 0.1  (optional — PDF/PPT/DOCX extraction)
```

Installed via: `pip install -e .` (editable install, venv at `.venv/`)

Package config: `pyproject.toml` with entry point `notes-collector = "cli:main"`

## CLI Commands

```bash
notes-collector process <file> --course <name> --week <N> --trimester <N>  # Single file
notes-collector batch --course <name> --week <N> --trimester <N>           # All in sources/
notes-collector status                                                      # Show state
notes-collector resume                                                      # Resume pending
notes-collector validate                                                    # Score vault
notes-collector cleanup                                                     # Clean completed
```

Global flags: `--workspace <path>`, `--base-url <url>`, `--model <id>`, `--api-key <key>`

## LLM Integration Details

### Client (`LMClient` class in `cli.py`)

Minimal OpenAI-compatible client using `requests.Session`. Methods:
- `list_models()` → auto-detect loaded model
- `chat(model, messages, temperature)` → returns content string

### System Prompt

Built from `references/note-template.md` + `references/vault-structure.md` in `build_system_prompt()`.

### LLM Calls

| Step | Temperature | Max tokens | Purpose |
|------|------------|------------|---------|
| ANALYZE | 0.3 | 8192 | Extract topic list as JSON array |
| CREATE | 0.3 | 8192 | Generate full topic `.md` file with YAML frontmatter |

Content is truncated to 12,000 chars for ANALYZE and 10,000 chars for CREATE to fit context windows.

## Validation Metrics (7 weighted dimensions)

| Metric | Weight | What |
|--------|--------|------|
| Frontmatter completeness | 20% | 6 required YAML fields |
| Template compliance | 25% | Required sections present |
| Link validity | 15% | Wikilinks resolve to existing files |
| Exam markers | 10% | ⭐ and `#exam-likely` present |
| Course back-link | 10% | Links to `_Courses/` page |
| File naming | 5% | Kebab-case |
| Content depth | 15% | Word count 50-500 lines |

## Common Edit Scenarios

### Adding a new CLI command
1. Add subparser in `main()` (around line 480)
2. Add handler function
3. Wire it in the dispatch block at the end of `main()`

### Changing note template
1. Edit `notes-collector/references/note-template.md`
2. Update scoring weights in `notes-collector/scripts/validate.py` if new sections added

### Adding a new file type for extraction
1. Add handler in `notes-collector/scripts/extract.py`
2. No CLI changes needed — extraction is format-agnostic at the CLI level

### Changing default LLM server
1. Update `--base-url` default in `main()` (line ~515)
2. Update `--api-key` default if needed

### Adding a new pipeline step
1. Add `step_<name>()` function in `cli.py`
2. Call it in `process_file()` in the correct order
3. Update step numbering in print statements

## Gotchas

- **Path resolution**: `WORKSPACE` is a module-level global updated by `_set_workspace()` after arg parsing. All path globals (`SCRIPTS`, `REFERENCES`, etc.) must be updated together.
- **Scripts are subprocesses**: `run_script()` calls `subprocess.run()`. Scripts don't share Python state with `cli.py`.
- **JSON extraction from LLM**: `step_analyze()` uses regex `re.search(r'\[.*\]', response, re.DOTALL)` to find JSON in LLM responses. Falls back to single-topic from filename if parsing fails.
- **Code fence stripping**: `step_create()` strips ` ```markdown ` / ` ``` ` wrappers from LLM output before writing files.
- **No vault/ dir in git**: The output vault is created at runtime. Demo vaults are `vault_haiku/` and `vault_gpt-mini/`.
