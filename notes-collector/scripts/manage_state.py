"""
State management for notes-collector vault.
Tracks processing state so the workflow can be resumed at any point.
Usage:
  python manage_state.py init <state_file>
  python manage_state.py show <state_file>
  python manage_state.py add-source <state_file> <source_name> <course> <week> <trimester>
  python manage_state.py update-status <state_file> <source_name> <status>
  python manage_state.py list-pending <state_file>
  python manage_state.py cleanup <state_file> <sources_dir> <extracted_dir>
  python manage_state.py purge-completed <state_file>
  python manage_state.py reset-state <state_file>
  python manage_state.py reset-vault <state_file> <vault_dir>
  python manage_state.py reset-all <state_file> <vault_dir> <sources_dir> <extracted_dir>
"""

import sys
import json
from pathlib import Path
from datetime import datetime


def get_week_number():
    """Get current ISO week number."""
    return datetime.now().isocalendar()[1]


def init_state(state_file: str) -> dict:
    """Initialize a new state file."""
    state = {
        "version": 1,
        "created_at": datetime.now().isoformat(),
        "last_updated": datetime.now().isoformat(),
        "courses": {},
        "sources": [],
        "processing_log": [],
    }
    save_state(state_file, state)
    return state


def load_state(state_file: str) -> dict:
    """Load state from file. Returns None if not found."""
    path = Path(state_file)
    if not path.exists():
        return None
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_state(state_file: str, state: dict):
    """Save state to file."""
    state["last_updated"] = datetime.now().isoformat()
    path = Path(state_file)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2, ensure_ascii=False)


def add_source(state: dict, source_name: str, course: str, week: int, trimester: int) -> dict:
    """Register a new source file for processing."""
    entry = {
        "name": source_name,
        "course": course,
        "week": week,
        "trimester": trimester,
        "status": "pending",
        "added_at": datetime.now().isoformat(),
        "extracted_at": None,
        "notes_created_at": None,
        "topics": [],
    }

    # Check for duplicates
    for s in state["sources"]:
        if s["name"] == source_name:
            print(f"Source '{source_name}' already exists with status: {s['status']}")
            return state

    state["sources"].append(entry)

    # Ensure course exists
    if course not in state["courses"]:
        state["courses"][course] = {
            "trimester": trimester,
            "topics": [],
            "source_count": 0,
        }
    state["courses"][course]["source_count"] += 1

    return state


def update_status(state: dict, source_name: str, status: str, topics: list = None) -> dict:
    """Update processing status of a source."""
    valid_statuses = ["pending", "extracting", "extracted", "processing", "completed", "error"]
    if status not in valid_statuses:
        print(f"Invalid status. Must be one of: {valid_statuses}")
        return state

    for s in state["sources"]:
        if s["name"] == source_name:
            s["status"] = status
            if status == "extracted":
                s["extracted_at"] = datetime.now().isoformat()
            elif status == "completed":
                s["notes_created_at"] = datetime.now().isoformat()
            if topics:
                s["topics"] = topics
            state["processing_log"].append({
                "source": source_name,
                "status": status,
                "timestamp": datetime.now().isoformat(),
            })
            return state

    print(f"Source '{source_name}' not found.")
    return state


def list_pending(state: dict) -> list:
    """List all sources not yet completed."""
    return [s for s in state["sources"] if s["status"] != "completed"]


def confirm(prompt: str) -> bool:
    """Ask y/n confirmation. Returns True only on explicit 'y'."""
    answer = input(f"{prompt} (y/n): ").strip().lower()
    return answer == "y"


def reset_state(state_file: str):
    """Reset state file to empty (keeps the file, clears all data)."""
    path = Path(state_file)
    if not path.exists():
        print("No state file found.")
        return False
    state = load_state(state_file)
    sources_count = len(state.get("sources", []))
    courses_count = len(state.get("courses", {}))
    print(f"This will reset the state file, clearing:")
    print(f"  - {sources_count} source(s)")
    print(f"  - {courses_count} course(s)")
    print(f"  - All processing logs")
    if not confirm("Are you sure?"):
        print("Cancelled.")
        return False
    init_state(state_file)
    print("State reset to empty.")
    return True


def reset_vault(vault_dir: str):
    """Delete all vault content (course folders, index, course pages). Preserves .obsidian/."""
    vault = Path(vault_dir)
    if not vault.exists():
        print(f"Vault directory '{vault_dir}' not found.")
        return False

    # Count what will be deleted
    md_files = list(vault.rglob("*.md"))
    folders = [d for d in vault.iterdir() if d.is_dir() and d.name != ".obsidian"]
    print(f"This will delete from vault/:")
    print(f"  - {len(md_files)} markdown file(s)")
    print(f"  - {len(folders)} folder(s) (preserving .obsidian/)")
    if not confirm("Are you sure?"):
        print("Cancelled.")
        return False

    import shutil
    for f in md_files:
        f.unlink()
    for d in folders:
        shutil.rmtree(d)
    print("Vault cleared (Obsidian config preserved).")
    return True


def reset_all(state_file: str, vault_dir: str, sources_dir: str, extracted_dir: str):
    """Full reset: state + vault + sources + extracted."""
    state = load_state(state_file)
    sources = Path(sources_dir)
    extracted = Path(extracted_dir)
    vault = Path(vault_dir)

    src_files = list(sources.glob("*")) if sources.exists() else []
    ext_files = list(extracted.glob("*")) if extracted.exists() else []
    md_files = list(vault.rglob("*.md")) if vault.exists() else []
    vault_folders = [d for d in vault.iterdir() if d.is_dir() and d.name != ".obsidian"] if vault.exists() else []

    print("=== FULL RESET ===")
    print(f"This will delete EVERYTHING:")
    print(f"  State:     {len(state.get('sources', [])) if state else 0} source(s), {len(state.get('courses', {})) if state else 0} course(s)")
    print(f"  Vault:     {len(md_files)} markdown file(s), {len(vault_folders)} folder(s)")
    print(f"  Sources:   {len(src_files)} file(s) in sources/")
    print(f"  Extracted: {len(ext_files)} file(s) in extracted/")
    print(f"")
    print(f"  .obsidian/ config will be preserved.")
    if not confirm("Are you absolutely sure?"):
        print("Cancelled.")
        return False

    import shutil
    # Clear vault
    for f in md_files:
        f.unlink()
    for d in vault_folders:
        shutil.rmtree(d)
    # Clear sources
    for f in src_files:
        if f.is_file():
            f.unlink()
    # Clear extracted
    for f in ext_files:
        if f.is_file():
            f.unlink()
    # Reset state
    init_state(state_file)

    print("Full reset complete. Ready for fresh start.")
    return True


def cleanup_completed(state: dict, sources_dir: str, extracted_dir: str) -> list:
    """Remove source and extracted files for completed sources, then purge their state records."""
    cleaned = []
    src_path = Path(sources_dir)
    ext_path = Path(extracted_dir)

    completed = [s for s in state["sources"] if s["status"] == "completed"]

    for s in completed:
        source_file = src_path / s["name"]
        extracted_file = ext_path / f"{Path(s['name']).stem}.md"

        removed = []
        if source_file.exists():
            source_file.unlink()
            removed.append(str(source_file))
        if extracted_file.exists():
            extracted_file.unlink()
            removed.append(str(extracted_file))

        cleaned.append({
            "source": s["name"],
            "course": s["course"],
            "topics": s.get("topics", []),
            "removed_files": removed,
        })

    # Purge completed entries from sources list
    state["sources"] = [s for s in state["sources"] if s["status"] != "completed"]

    # Trim processing log — keep only entries for remaining (non-completed) sources
    remaining_names = {s["name"] for s in state["sources"]}
    state["processing_log"] = [
        log for log in state["processing_log"]
        if log.get("source") in remaining_names
    ]

    return cleaned


def purge_completed(state: dict) -> int:
    """Remove completed source records and their log entries from state. No files deleted."""
    completed = [s for s in state["sources"] if s["status"] == "completed"]
    count = len(completed)

    state["sources"] = [s for s in state["sources"] if s["status"] != "completed"]

    remaining_names = {s["name"] for s in state["sources"]}
    state["processing_log"] = [
        log for log in state["processing_log"]
        if log.get("source") in remaining_names
    ]

    return count


def show_state(state: dict):
    """Print a summary of the current state."""
    print(f"Vault State (last updated: {state['last_updated']})")
    print(f"  Courses: {len(state['courses'])}")
    print(f"  Total sources: {len(state['sources'])}")

    by_status = {}
    for s in state["sources"]:
        by_status.setdefault(s["status"], []).append(s["name"])

    for status, names in by_status.items():
        print(f"  [{status}]: {len(names)}")
        for n in names:
            print(f"    - {n}")


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)

    cmd = sys.argv[1]
    state_file = sys.argv[2]

    if cmd == "init":
        init_state(state_file)
        print(f"Initialized state at {state_file}")
    elif cmd == "show":
        state = load_state(state_file)
        if state is None:
            print("No state file found. Run 'init' first.")
        else:
            show_state(state)
    elif cmd == "add-source":
        if len(sys.argv) < 7:
            print("Usage: python manage_state.py add-source <state_file> <source> <course> <week> <trimester>")
            sys.exit(1)
        state = load_state(state_file) or init_state(state_file)
        state = add_source(state, sys.argv[3], sys.argv[4], int(sys.argv[5]), int(sys.argv[6]))
        save_state(state_file, state)
        print(f"Added source: {sys.argv[3]}")
    elif cmd == "update-status":
        if len(sys.argv) < 5:
            print("Usage: python manage_state.py update-status <state_file> <source> <status>")
            sys.exit(1)
        state = load_state(state_file)
        if state is None:
            print("No state file found.")
            sys.exit(1)
        state = update_status(state, sys.argv[3], sys.argv[4])
        save_state(state_file, state)
    elif cmd == "list-pending":
        state = load_state(state_file)
        if state is None:
            print("No state file found.")
            sys.exit(1)
        pending = list_pending(state)
        if not pending:
            print("No pending sources.")
        else:
            for p in pending:
                print(f"  [{p['status']}] {p['name']} (course: {p['course']}, week: {p['week']})")
    elif cmd == "cleanup":
        if len(sys.argv) < 5:
            print("Usage: python manage_state.py cleanup <state_file> <sources_dir> <extracted_dir>")
            sys.exit(1)
        state = load_state(state_file)
        if state is None:
            print("No state file found.")
            sys.exit(1)
        cleaned = cleanup_completed(state, sys.argv[3], sys.argv[4])
        save_state(state_file, state)
        if not cleaned:
            print("Nothing to clean up.")
        else:
            for c in cleaned:
                print(f"  Cleaned: {c['source']} (course: {c['course']})")
                for r in c["removed_files"]:
                    print(f"    removed file: {r}")
                if c["topics"]:
                    print(f"    topics created: {', '.join(c['topics'])}")
            print(f"\n{len(cleaned)} source(s) cleaned + purged from state.")
    elif cmd == "purge-completed":
        state = load_state(state_file)
        if state is None:
            print("No state file found.")
            sys.exit(1)
        count = purge_completed(state)
        save_state(state_file, state)
        if count == 0:
            print("No completed sources to purge.")
        else:
            print(f"Purged {count} completed source record(s) from state.")
            print(f"Remaining sources: {len(state['sources'])}")
            print(f"Log entries remaining: {len(state['processing_log'])}")
    elif cmd == "reset-state":
        reset_state(state_file)
    elif cmd == "reset-vault":
        if len(sys.argv) < 4:
            print("Usage: python manage_state.py reset-vault <state_file> <vault_dir>")
            sys.exit(1)
        reset_vault(sys.argv[3])
    elif cmd == "reset-all":
        if len(sys.argv) < 6:
            print("Usage: python manage_state.py reset-all <state_file> <vault_dir> <sources_dir> <extracted_dir>")
            sys.exit(1)
        reset_all(state_file, sys.argv[3], sys.argv[4], sys.argv[5])
    else:
        print(f"Unknown command: {cmd}")
        print(__doc__)
        sys.exit(1)


if __name__ == "__main__":
    main()
