# Notes Collector

A VS Code Copilot agent that converts lecture PDFs, PPTs, and video transcripts into a structured Obsidian vault for exam preparation.

## Prerequisites

- **Python 3.10+**
- **VS Code** with GitHub Copilot Chat extension
- **Obsidian** (to view the vault and graph)

## Setup

### 1. Install MarkItDown

```bash
pip install "markitdown[all]"
```

Verify it works:

```bash
python -m markitdown --help
```

### 2. Open in VS Code

```bash
cd e:\WorkSpace\notes-collector
code .
```

### 3. Select the Agent

In VS Code Copilot Chat, click the agent picker (dropdown at top of chat) and select **"Notes Collector"**. The agent is defined at `.github/agents/notes-collector.agent.md`.

## Usage

### Quick Start

1. Drop your source files (PDF, PPT, DOCX, `.txt` transcripts) into the `sources/` folder
2. Open Copilot Chat → select **Notes Collector** agent
3. Type: `process the files in sources/`
4. The agent will ask for: **course name**, **trimester number**, **week number**
5. Notes appear in `vault/` — open this folder in Obsidian

### Step-by-Step (What the Agent Does)

```
[STEP 1/8] REGISTER  — Registers source file + metadata in vault-state.json
[STEP 2/8] EXTRACT   — Converts file to markdown via MarkItDown
[STEP 3/8] ANALYZE   — Identifies distinct topics from extracted content
[STEP 4/8] CREATE    — Creates topic .md files in vault/<course>/
[STEP 5/8] COURSE    — Creates/updates course overview page
[STEP 6/8] INDEX     — Updates master index
[STEP 7/8] VALIDATE  — Checks all mandatory fields and links
[STEP 8/8] CLEANUP   — Removes processed source and extracted files
```

### Resume After Interruption

Just reopen the agent and type anything — it reads `vault-state.json` and picks up where it left off. Completed sources are never re-processed.

### Manual Script Usage (Without the Agent)

```bash
# Initialize state
python notes-collector/scripts/manage_state.py init vault-state.json

# Extract a single file
python notes-collector/scripts/extract.py sources/lecture-5.pdf extracted/

# Extract all files at once
python notes-collector/scripts/extract.py --batch sources/ extracted/

# Check current state
python notes-collector/scripts/manage_state.py show vault-state.json

# List unfinished work
python notes-collector/scripts/manage_state.py list-pending vault-state.json

# Register a source
python notes-collector/scripts/manage_state.py add-source vault-state.json "lecture-5.pdf" "data-structures" 5 1

# Mark a source as completed
python notes-collector/scripts/manage_state.py update-status vault-state.json "lecture-5.pdf" "completed"

# Clean up completed source/extracted files + purge state records
python notes-collector/scripts/manage_state.py cleanup vault-state.json sources/ extracted/

# Purge completed records from state only (no file deletion)
python notes-collector/scripts/manage_state.py purge-completed vault-state.json

# Reset state only (clears tracking, keeps vault)
python notes-collector/scripts/manage_state.py reset-state vault-state.json

# Reset vault only (deletes all notes, keeps .obsidian/ config)
python notes-collector/scripts/manage_state.py reset-vault vault-state.json vault/

# Full reset — state + vault + sources + extracted (nuclear option)
python notes-collector/scripts/manage_state.py reset-all vault-state.json vault/ sources/ extracted/
```

All reset commands ask for `y/n` confirmation before deleting anything.

## Project Structure

```
notes-collector/
├── .github/
│   └── agents/
│       └── notes-collector.agent.md  ← The agent definition
├── notes-collector/
│   ├── scripts/
│   │   ├── extract.py               ← MarkItDown wrapper
│   │   ├── manage_state.py          ← State tracking + cleanup
│   │   └── validate.py              ← Quality scoring + model comparison
│   └── references/
│       ├── vault-structure.md        ← Vault layout conventions
│       └── note-template.md          ← Topic note template
├── sources/                          ← Drop source files here
├── extracted/                        ← Intermediate markdown (auto-cleaned)
├── vault/                            ← Obsidian vault root
│   ├── .obsidian/graph.json          ← Pre-configured graph view
│   ├── _Index.md                     ← Master course/topic index
│   ├── _Courses/                     ← Course overview pages
│   └── <course-name>/                ← Topic notes per course
├── vault-state.json                  ← Processing state
├── cli.py                            ← Local mode CLI (no VS Code needed)
└── README.md                         ← You are here
```

## Vault Output Example

After processing, you get:

```
vault/
├── _Index.md                         # Links to all courses
├── _Courses/
│   └── data-structures.md            # Week-by-week topic list
└── data-structures/
    ├── binary-search-tree.md         # Individual topic notes
    ├── hash-tables.md
    └── graph-traversal.md            # With [[wikilinks]] between topics
```

Open `vault/` in Obsidian → toggle graph view to see topic connections.

## Supported File Types

| Format | Extension | Method |
|--------|-----------|--------|
| PDF | `.pdf` | MarkItDown |
| PowerPoint | `.pptx`, `.ppt` | MarkItDown |
| Word | `.docx`, `.doc` | MarkItDown |
| Excel | `.xlsx`, `.xls` | MarkItDown |
| HTML | `.html` | MarkItDown |
| EPub | `.epub` | MarkItDown |
| Transcript | `.txt` | Direct read (no conversion) |
| CSV | `.csv` | MarkItDown |

## Using with Local LM Servers

### CLI Mode (No VS Code Required)

The CLI connects directly to any OpenAI-compatible LM server and runs the full pipeline.

#### Setup

```bash
# Create and activate virtual environment
python -m venv .venv

# Windows (PowerShell)
.venv\Scripts\Activate.ps1

# macOS/Linux
source .venv/bin/activate

# Install the CLI
pip install -e .

# (Optional) Install markitdown for PDF/PPT extraction
pip install "markitdown[all]"
```

After install, the `notes-collector` command is available in any terminal with the venv active.

#### Commands

```bash
# Process a single file
notes-collector process sources/lecture-5.pdf --course "Data Structures" --week 5 --trimester 1

# Process all files in sources/
notes-collector batch --course "Operating Systems" --week 3 --trimester 2

# Check current state
notes-collector status

# Resume interrupted work
notes-collector resume

# Score vault quality
notes-collector validate

# Clean up completed sources
notes-collector cleanup
```

#### Server Options

```bash
# Default: LM Studio on port 8854
notes-collector process sources/slides.pdf --course "DSA" --week 1 --trimester 1

# Custom server URL (e.g. Ollama)
notes-collector process sources/slides.pdf --course "DSA" --week 1 --trimester 1 \
  --base-url http://localhost:11434/v1

# Specific model
notes-collector process sources/slides.pdf --course "DSA" --week 1 --trimester 1 \
  --model "google/gemma-4-12b" --base-url http://localhost:1234/v1

# Custom workspace path (if running from a different directory)
notes-collector --workspace /path/to/notes-collector status
```

Works with: **LM Studio**, **Ollama**, **vLLM**, **llama.cpp server**, or any OpenAI-compatible endpoint.

### Manual Mode (Paste into LM Chat)

1. Copy the body of `.github/agents/notes-collector.agent.md` (everything below the `---` frontmatter) as your system prompt
2. Append `notes-collector/references/note-template.md` and `notes-collector/references/vault-structure.md` to the system prompt
3. Run extraction scripts manually, paste extracted text as user messages
4. Let the model generate vault `.md` files as output

Recommended models: Gemma 4 27B, Llama 3.3 70B, Qwen 3 32B

## Comparing Models (Validation Metrics)

Compare extraction quality between a cheap model (Haiku/Gemma) and an expensive one (Opus/Sonnet) using the built-in scoring system.

### Score the Current Vault

```bash
# Human-readable report
python notes-collector/scripts/validate.py score vault/

# Machine-readable JSON
python notes-collector/scripts/validate.py score vault/ --json
```

Outputs a composite score (0-100) per topic file, covering:

| Metric | Weight | What it checks |
|--------|--------|----------------|
| Frontmatter completeness | 20% | All 6 required YAML fields present |
| Template compliance | 25% | Has Overview, Key Concepts, Important Points, Related Topics |
| Link validity | 15% | Wikilinks point to files that exist |
| Exam markers | 10% | ⭐, `#exam-likely`, Exam Tip callouts present |
| Course back-link | 10% | Links back to `_Courses/` page |
| File naming | 5% | Kebab-case convention |
| Content depth | 15% | Word count (capped at 500 words = full marks) |

### Compare Two Models

```bash
# Step 1: Process with cheap model, save snapshot
python notes-collector/scripts/validate.py snapshot vault/ snapshots/haiku-run

# Step 2: Reset vault (keeps state tracking)
python notes-collector/scripts/manage_state.py reset-vault vault-state.json vault/
python notes-collector/scripts/manage_state.py reset-state vault-state.json

# Step 3: Re-process same sources with expensive model
# (drop same files back into sources/, run agent with Opus/Sonnet)
python notes-collector/scripts/validate.py snapshot vault/ snapshots/opus-run

# Step 4: Compare side by side
python notes-collector/scripts/validate.py compare snapshots/

# Step 5: Per-file breakdown
python notes-collector/scripts/validate.py compare snapshots/ --detail
```

Sample comparison output:

```
============================================================
  MODEL COMPARISON
============================================================
Metric                        haiku-run    opus-run
------------------------------------------------------------
Composite Score                    72.3        89.1
Frontmatter %                     83.0       100.0
Template Compliance %             75.0        95.0
Link Validity %                   60.0        85.0
Avg Words/Topic                    180         340
Total Words                       1800        3400
Topic Files                         10          10
------------------------------------------------------------
Composite Delta                              +16.8
============================================================
Best: opus-run (89.1/100)
```

## Features

- **MarkItDown extraction** — PDF, PPT, DOCX → markdown via Microsoft's tool
- **Obsidian wikilinks** — `[[Topic]]` linking for graph view
- **Resumable** — State tracking lets you stop and continue anytime
- **Auto-cleanup** — Source files removed after successful processing
- **Exam markers** — ⭐ and `#exam-likely` tags for important content
- **Multi-course** — Multiple courses organized in one vault
- **Predictable** — Same step-by-step output format on every run
- **Cheap model friendly** — Template-driven, works with Haiku/Gemma 4
