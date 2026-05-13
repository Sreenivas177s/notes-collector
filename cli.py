"""
Notes Collector CLI — Local mode runner.
Connects to any OpenAI-compatible LM server (LM Studio, Ollama, vLLM, etc.)
and runs the full extract → process → structure → link → validate pipeline.

Usage:
  notes-collector process <source_file> --course <name> --week <N> --trimester <N> [options]
  notes-collector batch --course <name> --week <N> --trimester <N> [options]
  notes-collector status
  notes-collector resume [options]
  notes-collector validate
  notes-collector cleanup

Options:
  --base-url URL     LM server URL (default: http://127.0.0.1:8854/v1)
  --model MODEL      Model ID (default: auto-detect from server)
  --api-key KEY      API key (default: lm-studio)
  --course NAME      Course name (required for process/batch)
  --week N           Week number (required for process/batch)
  --trimester N      Trimester number (required for process/batch)
  --code CODE        Course code/reference (optional)

Examples:
  notes-collector process sources/lecture-5.pdf --course "Data Structures" --week 5 --trimester 1
  notes-collector batch --course "Operating Systems" --week 3 --trimester 2
  notes-collector status
  notes-collector resume
  notes-collector validate
  notes-collector cleanup
"""

import sys
import os
import re
import json
import argparse
import subprocess
from pathlib import Path
from datetime import datetime


def _resolve_workspace(override: str | None = None) -> Path:
    """Resolve the workspace root directory.

    Priority:
      1. Explicit --workspace flag (override)
      2. If running directly from source (python cli.py), use __file__ parent
      3. Otherwise (pip-installed entry point), use CWD
    """
    if override:
        return Path(override).resolve()

    file_parent = Path(__file__).parent.resolve()
    # When running from source, vault-state.json or notes-collector/ lives next to cli.py
    if (file_parent / "notes-collector").is_dir():
        return file_parent
    # Installed via pip — resolve from current working directory
    return Path.cwd().resolve()


# --- Paths (set up with defaults, updated in main() when --workspace is parsed) ---
WORKSPACE = _resolve_workspace()
SCRIPTS = WORKSPACE / "notes-collector" / "scripts"
REFERENCES = WORKSPACE / "notes-collector" / "references"
SOURCES_DIR = WORKSPACE / "sources"
EXTRACTED_DIR = WORKSPACE / "extracted"
VAULT_DIR = WORKSPACE / "vault"
STATE_FILE = WORKSPACE / "vault" / "vault-state.json"


def _set_workspace(ws: Path):
    """Update all module-level path globals after parsing --workspace."""
    global WORKSPACE, SCRIPTS, REFERENCES, SOURCES_DIR, EXTRACTED_DIR, VAULT_DIR, STATE_FILE
    WORKSPACE = ws
    SCRIPTS = ws / "notes-collector" / "scripts"
    REFERENCES = ws / "notes-collector" / "references"
    SOURCES_DIR = ws / "sources"
    EXTRACTED_DIR = ws / "extracted"
    VAULT_DIR = ws / "vault"
    STATE_FILE = ws / "vault" / "vault-state.json"

# --- LLM Client ---

def create_client(base_url: str, api_key: str):
    """Create a minimal OpenAI-compatible client using requests."""
    import requests

    class LMClient:
        def __init__(self, base_url, api_key):
            self.base_url = base_url.rstrip("/")
            self.api_key = api_key
            self.session = requests.Session()
            self.session.headers.update({
                "Content-Type": "application/json",
                "Authorization": f"Bearer {api_key}",
            })

        def list_models(self):
            resp = self.session.get(f"{self.base_url}/models")
            resp.raise_for_status()
            data = resp.json()
            return [m["id"] for m in data.get("data", [])]

        def chat(self, model: str, messages: list, temperature: float = 0.3) -> str:
            payload = {
                "model": model,
                "messages": messages,
                "temperature": temperature,
                "max_tokens": 8192,
            }
            resp = self.session.post(f"{self.base_url}/chat/completions", json=payload)
            resp.raise_for_status()
            data = resp.json()
            return data["choices"][0]["message"]["content"]

    return LMClient(base_url, api_key)


def detect_model(client) -> str:
    """Auto-detect the first available model from the server."""
    models = client.list_models()
    if not models:
        print("ERROR: No models loaded on the LM server.")
        sys.exit(1)
    print(f"  Detected model: {models[0]}")
    return models[0]


# --- System Prompt ---

def build_system_prompt() -> str:
    """Assemble the system prompt from references."""
    note_template = (REFERENCES / "note-template.md").read_text(encoding="utf-8")
    vault_structure = (REFERENCES / "vault-structure.md").read_text(encoding="utf-8")

    return f"""You are a structured note-taking assistant. You convert raw extracted academic content into well-organized Obsidian vault notes for exam preparation.

RULES:
- ONLY output what is in the source material. Never hallucinate.
- Follow the templates EXACTLY. Do not improvise structure.
- Use wikilinks [[Topic-Name]] for cross-references.
- Use kebab-case for file names.
- Mark important content with ⭐ and #exam-likely tags.
- Keep each topic focused: 50-200 lines ideal.
- Use markdown tables for definitions, not bullet lists.
- If content is unclear, wrap in: > ⚠️ **Review needed:** <text>

{vault_structure}

{note_template}
"""


# --- Pipeline Steps ---

def run_script(script_name: str, args: list) -> str:
    """Run a Python script from the scripts directory."""
    cmd = [sys.executable, str(SCRIPTS / script_name)] + args
    result = subprocess.run(cmd, capture_output=True, text=True, cwd=str(WORKSPACE))
    if result.returncode != 0:
        print(f"  ❌ Script error: {result.stderr.strip()}")
    if result.stdout:
        print(f"  {result.stdout.strip()}")
    return result.stdout


def step_init():
    """Step 0: Initialize state if needed."""
    VAULT_DIR.mkdir(parents=True, exist_ok=True)
    # Migrate old state file from workspace root if it exists
    old_state = WORKSPACE / "vault-state.json"
    if old_state.exists() and not STATE_FILE.exists():
        import shutil
        shutil.move(str(old_state), str(STATE_FILE))
        print("[STEP 0/8] INIT — Migrated vault-state.json into vault/")
    if not STATE_FILE.exists():
        print("[STEP 0/8] INIT — Creating vault/vault-state.json")
        run_script("manage_state.py", ["init", str(STATE_FILE)])
    else:
        print("[STEP 0/8] INIT — State file exists")
        run_script("manage_state.py", ["show", str(STATE_FILE)])


def step_register(filename: str, course: str, week: int, trimester: int):
    """Step 1: Register source."""
    print(f"[STEP 1/8] REGISTER — {filename} → course: {course}, week: {week}, trimester: {trimester}")
    run_script("manage_state.py", [
        "add-source", str(STATE_FILE), filename, course, str(week), str(trimester)
    ])


def step_extract(filename: str) -> str:
    """Step 2: Extract text using MarkItDown."""
    source_path = SOURCES_DIR / filename
    if not source_path.exists():
        print(f"  ❌ Source file not found: {source_path}")
        return None

    # Skip extraction for .txt files
    if source_path.suffix.lower() == ".txt":
        print(f"[STEP 2/8] EXTRACT — {filename} is plain text, reading directly")
        run_script("manage_state.py", ["update-status", str(STATE_FILE), filename, "extracted"])
        return source_path.read_text(encoding="utf-8", errors="replace")

    print(f"[STEP 2/8] EXTRACT — markitdown {filename} → extracted/{Path(filename).stem}.md")
    run_script("extract.py", [str(source_path), str(EXTRACTED_DIR)])
    run_script("manage_state.py", ["update-status", str(STATE_FILE), filename, "extracted"])

    extracted_file = EXTRACTED_DIR / f"{Path(filename).stem}.md"
    if extracted_file.exists():
        return extracted_file.read_text(encoding="utf-8", errors="replace")
    else:
        print(f"  ❌ Extraction failed — no output file")
        return None


def step_analyze(client, model: str, content: str, course: str, week: int, trimester: int, filename: str) -> list:
    """Step 3: Ask LLM to identify topics."""
    print(f"[STEP 3/8] ANALYZE — Identifying topics...")

    messages = [
        {"role": "system", "content": "You are a topic extraction assistant. Analyze academic content and identify distinct topics."},
        {"role": "user", "content": f"""Analyze this extracted academic content and identify distinct topics.

Source file: {filename}
Course: {course}
Week: {week}
Trimester: {trimester}

For each topic, output a JSON array of objects with:
- "title": Topic name (concise, descriptive)
- "filename": kebab-case filename based on the TOPIC NAME, NOT the source file name. Examples: "principal-component-analysis", "text-preprocessing-pipeline", "discretization-and-binning". NEVER use the week number or source filename (e.g. "week2", "week3") as the filename.
- "key_concepts": array of concept names
- "exam_likely": boolean

IMPORTANT: Each filename MUST be a unique, descriptive, topic-based kebab-case name. Do NOT use generic names like "week1", "week2", etc.

Respond ONLY with the JSON array, no other text.

Content:
{content[:12000]}"""}
    ]

    response = client.chat(model, messages)

    # Extract JSON from response
    try:
        # Try to find JSON array in response
        json_match = re.search(r'\[.*\]', response, re.DOTALL)
        if json_match:
            topics = json.loads(json_match.group())
        else:
            topics = json.loads(response)
        print(f"  Found {len(topics)} topics: {', '.join(t['title'] for t in topics)}")
        return topics
    except json.JSONDecodeError:
        print(f"  ⚠️ Could not parse topic list. Raw response:")
        print(f"  {response[:500]}")
        # Fallback: single topic from filename
        stem = Path(filename).stem
        return [{"title": stem.replace("-", " ").title(), "filename": stem, "key_concepts": [], "exam_likely": False}]


def step_create(client, model: str, system_prompt: str, content: str,
                topics: list, course: str, week: int, trimester: int, filename: str):
    """Step 4: Create topic note files via LLM."""
    course_kebab = course.lower().replace(" ", "-")
    course_dir = VAULT_DIR / course_kebab
    course_dir.mkdir(parents=True, exist_ok=True)

    created_files = []

    for topic in topics:
        topic_file = course_dir / f"{topic['filename']}.md"

        # Skip if already exists
        if topic_file.exists():
            print(f"  ⚠️ {topic_file.name} already exists, skipping")
            continue

        print(f"[STEP 4/8] CREATE — vault/{course_kebab}/{topic['filename']}.md")

        tags_str = "#exam-likely" if topic.get("exam_likely") else ""

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"""Create a structured topic note for the following topic.

Topic: {topic['title']}
Course: {course}
Course (kebab): {course_kebab}
Week: {week}
Trimester: {trimester}
Source file: {filename}
Key concepts: {', '.join(topic.get('key_concepts', []))}
Tags: {tags_str}
Created: {datetime.now().isoformat()[:19]}

Use ONLY the content below to write the note. Follow the template exactly.

Relevant content:
{content[:10000]}

Output the COMPLETE markdown file including YAML frontmatter. Nothing else."""}
        ]

        note_content = client.chat(model, messages)

        # Strip markdown code fences if the LLM wrapped it
        note_content = re.sub(r'^```(?:markdown|md)?\s*\n', '', note_content)
        note_content = re.sub(r'\n```\s*$', '', note_content)

        topic_file.write_text(note_content, encoding="utf-8")
        created_files.append(topic_file.name)

    print(f"  Created {len(created_files)} file(s)")
    return created_files


def step_course_page(client, model: str, course: str, week: int, trimester: int, topics: list):
    """Step 5: Create/update course overview page."""
    course_kebab = course.lower().replace(" ", "-")
    courses_dir = VAULT_DIR / "_Courses"
    courses_dir.mkdir(parents=True, exist_ok=True)
    course_file = courses_dir / f"{course_kebab}.md"

    print(f"[STEP 5/8] COURSE — vault/_Courses/{course_kebab}.md")

    topic_links = "\n".join(
        f"- [[{course_kebab}/{t['filename']}|{t['title']}]]"
        + (" ⭐" if t.get("exam_likely") else "")
        for t in topics
    )

    if course_file.exists():
        # Append new week section
        existing = course_file.read_text(encoding="utf-8")
        if f"### Week {week}" not in existing:
            existing += f"\n\n### Week {week}\n{topic_links}\n"
            course_file.write_text(existing, encoding="utf-8")
    else:
        content = f"""---
created: {datetime.now().isoformat()[:19]}
type: course
course: {course}
trimester: {trimester}
---

# {course}

## Topics by Week

### Week {week}
{topic_links}

## Related Courses

## Key Concepts
"""
        course_file.write_text(content, encoding="utf-8")


def step_index(course: str, trimester: int, topics: list):
    """Step 6: Update master index."""
    print(f"[STEP 6/8] INDEX — vault/_Index.md")
    course_kebab = course.lower().replace(" ", "-")
    index_file = VAULT_DIR / "_Index.md"

    if not index_file.exists():
        content = f"""---
created: {datetime.now().isoformat()[:19]}
type: index
---

# 📚 Notes Vault Index

## Courses

| Course | Trimester | Topics | Last Updated |
|--------|-----------|--------|--------------|
| [[_Courses/{course_kebab}|{course}]] | T{trimester} | {len(topics)} | {datetime.now().strftime('%Y-%m-%d')} |

## Recent Additions
"""
        for t in topics:
            content += f"- [[{course_kebab}/{t['filename']}|{t['title']}]] — Week {t.get('week', '?')}\n"
        index_file.write_text(content, encoding="utf-8")
    else:
        existing = index_file.read_text(encoding="utf-8")

        # Add course row if not present
        if course_kebab not in existing:
            existing = existing.replace(
                "## Recent Additions",
                f"| [[_Courses/{course_kebab}|{course}]] | T{trimester} | {len(topics)} | {datetime.now().strftime('%Y-%m-%d')} |\n\n## Recent Additions"
            )

        # Add recent topics
        recent_lines = "\n".join(
            f"- [[{course_kebab}/{t['filename']}|{t['title']}]] — Week {t.get('week', '?')}"
            for t in topics
        )
        existing = existing.replace("## Recent Additions", f"## Recent Additions\n{recent_lines}")
        index_file.write_text(existing, encoding="utf-8")


def step_validate():
    """Step 7: Run validation."""
    print(f"[STEP 7/8] VALIDATE")
    run_script("validate.py", ["score", str(VAULT_DIR)])


def step_cleanup(filename: str):
    """Step 8: Mark completed + cleanup files."""
    print(f"[STEP 8/8] CLEANUP — {filename}")
    run_script("manage_state.py", ["update-status", str(STATE_FILE), filename, "completed"])
    run_script("manage_state.py", ["cleanup", str(STATE_FILE), str(SOURCES_DIR), str(EXTRACTED_DIR)])


# --- Helpers ---

def _extract_week(filename: str) -> int | None:
    """Extract week number from filename like 'week1.pdf', 'Week-3.pptx', 'w5_slides.pdf'."""
    m = re.search(r'(?:week|wk|w)[\-_]?(\d+)', filename, re.IGNORECASE)
    return int(m.group(1)) if m else None


# --- Main Pipeline ---

def process_file(args, client, model, system_prompt):
    """Run the full pipeline for a single file."""
    filename = Path(args.source_file).name

    # Ensure file is in sources/
    source_in_dir = SOURCES_DIR / filename
    source_from_arg = Path(args.source_file)
    if not source_in_dir.exists() and source_from_arg.exists():
        import shutil
        SOURCES_DIR.mkdir(parents=True, exist_ok=True)
        shutil.copy2(str(source_from_arg), str(source_in_dir))
        print(f"  Copied {filename} to sources/")

    step_register(filename, args.course, args.week, args.trimester)
    content = step_extract(filename)
    if content is None:
        run_script("manage_state.py", ["update-status", str(STATE_FILE), filename, "error"])
        return

    run_script("manage_state.py", ["update-status", str(STATE_FILE), filename, "processing"])
    topics = step_analyze(client, model, content, args.course, args.week, args.trimester, filename)

    # Attach week to topics for index
    for t in topics:
        t["week"] = args.week

    step_create(client, model, system_prompt, content, topics, args.course, args.week, args.trimester, filename)
    step_course_page(client, model, args.course, args.week, args.trimester, topics)
    step_index(args.course, args.trimester, topics)
    step_validate()
    step_cleanup(filename)

    print(f"\n✅ Done! Processed {filename} → {len(topics)} topic(s)")


def process_batch(args, client, model, system_prompt):
    """Process all files in sources/."""
    SOURCES_DIR.mkdir(parents=True, exist_ok=True)
    files = [f for f in SOURCES_DIR.iterdir() if f.is_file()]

    if not files:
        print("No files found in sources/. Drop files there first.")
        return

    print(f"Found {len(files)} file(s) in sources/:")
    for f in files:
        print(f"  - {f.name}")
    print()

    for f in files:
        args.source_file = str(f)
        print(f"\n{'='*60}")
        print(f"Processing: {f.name}")
        print(f"{'='*60}")
        process_file(args, client, model, system_prompt)


def process_start(args, client, model, system_prompt):
    """Interactive mode: scan sources/ and process with auto-detected week numbers."""
    SOURCES_DIR.mkdir(parents=True, exist_ok=True)
    files = sorted([f for f in SOURCES_DIR.iterdir() if f.is_file()], key=lambda f: f.name)

    if not files:
        print("No files found in sources/. Drop files there first.")
        return

    # Detect weeks from filenames
    file_weeks = []
    for f in files:
        week = _extract_week(f.name)
        file_weeks.append((f, week))

    print(f"\nFound {len(files)} file(s) in sources/:")
    for i, (f, week) in enumerate(file_weeks, 1):
        week_str = f"week {week}" if week else "week ?"
        print(f"  {i}. {f.name} ({week_str})")
    print()

    # Prompt for course + trimester only
    try:
        course = args.course or input("Course name: ").strip()
        if not course:
            print("ERROR: Course name is required.")
            return

        trimester = args.trimester or int(input("Trimester number: ").strip())
    except (ValueError, EOFError):
        print("ERROR: Invalid input.")
        return

    # Check if any files have unknown weeks
    unknown_week_files = [f for f, w in file_weeks if w is None]
    fallback_week = None
    if unknown_week_files:
        try:
            fallback_week = int(input(
                f"Could not detect week from: {', '.join(f.name for f in unknown_week_files)}\n"
                f"Week number for these files: "
            ).strip())
        except (ValueError, EOFError):
            print("ERROR: Invalid input.")
            return

    print(f"\n→ Course: {course} | Trimester: {trimester}")
    print(f"→ Processing {len(files)} file(s)...\n")

    args.course = course
    args.trimester = trimester

    for f, week in file_weeks:
        w = week or fallback_week or 1
        args.week = w
        args.source_file = str(f)
        print(f"\n{'='*60}")
        print(f"Processing: {f.name} (week {w})")
        print(f"{'='*60}")
        process_file(args, client, model, system_prompt)


def main():
    parser = argparse.ArgumentParser(
        description="Notes Collector CLI — Local LM mode",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("--workspace", default=None,
                        help="Path to workspace root (default: auto-detect)")
    sub = parser.add_subparsers(dest="command", help="Command to run")

    # process
    p_process = sub.add_parser("process", help="Process a single source file")
    p_process.add_argument("source_file", help="Path to source file")
    p_process.add_argument("--course", required=True, help="Course name")
    p_process.add_argument("--week", type=int, required=True, help="Week number")
    p_process.add_argument("--trimester", type=int, required=True, help="Trimester number")
    p_process.add_argument("--code", default="", help="Course code (optional)")

    # batch
    p_batch = sub.add_parser("batch", help="Process all files in sources/")
    p_batch.add_argument("--course", required=True, help="Course name")
    p_batch.add_argument("--week", type=int, required=True, help="Week number")
    p_batch.add_argument("--trimester", type=int, required=True, help="Trimester number")
    p_batch.add_argument("--code", default="", help="Course code (optional)")

    # start (interactive)
    p_start = sub.add_parser("start", help="Scan sources/ and process interactively")
    p_start.add_argument("--course", default="", help="Course name (prompted if omitted)")
    p_start.add_argument("--trimester", type=int, default=0, help="Trimester number (prompted if omitted)")

    # status
    sub.add_parser("status", help="Show vault state")

    # resume
    p_resume = sub.add_parser("resume", help="Resume pending sources")
    p_resume.add_argument("--course", help="Course name (uses last known if omitted)")
    p_resume.add_argument("--week", type=int, help="Week number")
    p_resume.add_argument("--trimester", type=int, help="Trimester number")

    # validate
    sub.add_parser("validate", help="Score vault quality")

    # cleanup
    sub.add_parser("cleanup", help="Clean up completed sources")

    # Global options
    for p in [p_process, p_batch, p_start, p_resume]:
        p.add_argument("--base-url", default="http://127.0.0.1:8854/v1", help="LM server URL")
        p.add_argument("--model", default="", help="Model ID (auto-detect if empty)")
        p.add_argument("--api-key", default="lm-studio", help="API key")

    args = parser.parse_args()

    # Resolve workspace paths
    _set_workspace(_resolve_workspace(args.workspace))

    if not args.command:
        parser.print_help()
        sys.exit(1)

    # Commands that don't need LLM
    if args.command == "status":
        step_init()
        return
    elif args.command == "validate":
        step_validate()
        return
    elif args.command == "cleanup":
        run_script("manage_state.py", ["cleanup", str(STATE_FILE), str(SOURCES_DIR), str(EXTRACTED_DIR)])
        return

    # Commands that need LLM
    try:
        import requests
    except ImportError:
        print("ERROR: 'requests' package required. Install with: pip install requests")
        sys.exit(1)

    client = create_client(args.base_url, args.api_key)

    # Test connection
    print(f"Connecting to LM server: {args.base_url}")
    try:
        model = args.model or detect_model(client)
    except Exception as e:
        print(f"ERROR: Cannot connect to LM server at {args.base_url}")
        print(f"  {e}")
        print(f"  Make sure your LM server is running.")
        sys.exit(1)

    system_prompt = build_system_prompt()
    step_init()
    print()

    if args.command == "process":
        process_file(args, client, model, system_prompt)
    elif args.command == "batch":
        process_batch(args, client, model, system_prompt)
    elif args.command == "start":
        process_start(args, client, model, system_prompt)
    elif args.command == "resume":
        # Load pending from state
        state_data = json.loads(STATE_FILE.read_text(encoding="utf-8")) if STATE_FILE.exists() else None
        if not state_data or not state_data.get("sources"):
            print("No pending sources to resume.")
            return
        pending = [s for s in state_data["sources"] if s["status"] != "completed"]
        if not pending:
            print("All sources completed. Nothing to resume.")
            return
        print(f"Found {len(pending)} pending source(s)")
        for s in pending:
            print(f"  Resuming: {s['name']} (status: {s['status']}, course: {s['course']})")
            args.source_file = str(SOURCES_DIR / s["name"])
            args.course = args.course or s["course"]
            args.week = args.week or s["week"]
            args.trimester = args.trimester or s["trimester"]
            process_file(args, client, model, system_prompt)


if __name__ == "__main__":
    main()
