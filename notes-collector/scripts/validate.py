"""
Validation metrics for notes-collector vault output.
Scores extraction quality with objective, programmatic checks — no LLM needed.

Usage:
  python validate.py score <vault_dir>                         # Score current vault
  python validate.py score <vault_dir> --json                  # Machine-readable output
  python validate.py snapshot <vault_dir> <snapshot_name>      # Save a scored snapshot (e.g., "haiku-run")
  python validate.py compare <snapshot_dir>                    # Compare all saved snapshots
  python validate.py compare <snapshot_dir> --detail           # Show per-file breakdown

Workflow for model comparison:
  1. Process sources with Model A → python validate.py snapshot vault/ snapshots/haiku-run
  2. Reset vault → python manage_state.py reset-vault vault-state.json vault/
  3. Process same sources with Model B → python validate.py snapshot vault/ snapshots/opus-run
  4. Compare → python validate.py compare snapshots/
"""

import sys
import os
import re
import json
from pathlib import Path
from datetime import datetime

# --- Required frontmatter fields ---
REQUIRED_FRONTMATTER = {"created", "week", "course", "trimester", "source", "type"}

# --- Required sections in topic notes ---
REQUIRED_SECTIONS = [
    "## Overview",
    "## Key Concepts",
    "## Important Points",
    "## Related Topics",
]

# --- Regex patterns ---
WIKILINK_PATTERN = re.compile(r"\[\[([^\]|]+)(?:\|[^\]]+)?\]\]")
FRONTMATTER_PATTERN = re.compile(r"^---\s*\n(.*?)\n---", re.DOTALL)
HEADING_PATTERN = re.compile(r"^#{1,6}\s+.+", re.MULTILINE)
CODE_BLOCK_PATTERN = re.compile(r"```[\s\S]*?```")
TABLE_PATTERN = re.compile(r"^\|.+\|$", re.MULTILINE)
EXAM_MARKER_PATTERN = re.compile(r"⭐|#exam-likely|Exam Tip")


def parse_frontmatter(content: str) -> dict:
    """Extract YAML frontmatter as a dict (simple key: value parsing)."""
    match = FRONTMATTER_PATTERN.match(content)
    if not match:
        return {}
    fm = {}
    for line in match.group(1).split("\n"):
        line = line.strip()
        if ":" in line and not line.startswith("-") and not line.startswith("#"):
            key, _, value = line.partition(":")
            fm[key.strip()] = value.strip().strip('"').strip("'")
    return fm


def score_file(filepath: Path, vault_dir: Path) -> dict:
    """Score a single topic .md file. Returns a dict of metric scores."""
    content = filepath.read_text(encoding="utf-8", errors="replace")
    fm = parse_frontmatter(content)
    scores = {}

    # 1. Frontmatter completeness (0-100)
    present = set(fm.keys()) & REQUIRED_FRONTMATTER
    scores["frontmatter_completeness"] = round(len(present) / len(REQUIRED_FRONTMATTER) * 100)
    scores["frontmatter_missing"] = sorted(REQUIRED_FRONTMATTER - present)

    # 2. Template compliance — required sections present (0-100)
    sections_found = sum(1 for s in REQUIRED_SECTIONS if s.lower() in content.lower())
    scores["template_compliance"] = round(sections_found / len(REQUIRED_SECTIONS) * 100)
    scores["sections_missing"] = [s for s in REQUIRED_SECTIONS if s.lower() not in content.lower()]

    # 3. Link quality
    wikilinks = WIKILINK_PATTERN.findall(content)
    scores["link_count"] = len(wikilinks)
    # Check if linked files exist
    valid_links = 0
    broken_links = []
    for link in wikilinks:
        link_clean = link.split("#")[0].strip()
        # Check multiple possible paths
        candidates = [
            vault_dir / f"{link_clean}.md",
            vault_dir / f"{link_clean}",
            vault_dir / link_clean / f"{Path(link_clean).name}.md" if "/" not in link_clean else vault_dir / f"{link_clean}.md",
        ]
        if any(c.exists() for c in candidates):
            valid_links += 1
        else:
            broken_links.append(link_clean)
    scores["link_valid_count"] = valid_links
    scores["link_broken"] = broken_links
    scores["link_validity"] = round(valid_links / len(wikilinks) * 100) if wikilinks else 100

    # 4. Content richness
    headings = HEADING_PATTERN.findall(content)
    code_blocks = CODE_BLOCK_PATTERN.findall(content)
    tables = TABLE_PATTERN.findall(content)
    exam_markers = EXAM_MARKER_PATTERN.findall(content)

    scores["heading_count"] = len(headings)
    scores["code_block_count"] = len(code_blocks)
    scores["table_count"] = len(tables)
    scores["exam_marker_count"] = len(exam_markers)

    # Content length (excluding frontmatter)
    body = FRONTMATTER_PATTERN.sub("", content).strip()
    scores["content_length"] = len(body)
    scores["word_count"] = len(body.split())

    # 5. Naming convention — kebab-case check
    stem = filepath.stem
    is_kebab = bool(re.match(r"^[a-z0-9]+(-[a-z0-9]+)*$", stem))
    scores["naming_valid"] = is_kebab

    # 6. Has back-link to course page
    has_course_backlink = bool(re.search(r"\[\[_Courses/", content))
    scores["has_course_backlink"] = has_course_backlink

    # 7. Composite score (weighted)
    composite = (
        scores["frontmatter_completeness"] * 0.20
        + scores["template_compliance"] * 0.25
        + scores["link_validity"] * 0.15
        + min(scores["exam_marker_count"], 3) / 3 * 100 * 0.10
        + (100 if scores["has_course_backlink"] else 0) * 0.10
        + (100 if scores["naming_valid"] else 0) * 0.05
        + min(scores["word_count"], 500) / 500 * 100 * 0.15
    )
    scores["composite_score"] = round(composite, 1)

    return scores


def score_vault(vault_dir: str) -> dict:
    """Score the entire vault. Returns aggregate metrics."""
    vault = Path(vault_dir)
    if not vault.exists():
        return {"error": f"Vault directory '{vault_dir}' not found."}

    # Find all topic notes (exclude _Index.md, _Courses/, .obsidian/)
    topic_files = []
    for md in vault.rglob("*.md"):
        rel = md.relative_to(vault)
        if rel.parts[0] in ("_Courses", ".obsidian") or rel.name == "_Index.md":
            continue
        topic_files.append(md)

    if not topic_files:
        return {"error": "No topic notes found in vault.", "file_count": 0}

    # Score each file
    file_scores = {}
    for f in sorted(topic_files):
        rel_path = str(f.relative_to(vault))
        file_scores[rel_path] = score_file(f, vault)

    # Aggregate
    composites = [s["composite_score"] for s in file_scores.values()]
    fm_scores = [s["frontmatter_completeness"] for s in file_scores.values()]
    tpl_scores = [s["template_compliance"] for s in file_scores.values()]
    link_scores = [s["link_validity"] for s in file_scores.values()]
    word_counts = [s["word_count"] for s in file_scores.values()]

    # Count course folders
    course_folders = [d for d in vault.iterdir() if d.is_dir() and d.name not in ("_Courses", ".obsidian")]

    aggregate = {
        "timestamp": datetime.now().isoformat(),
        "file_count": len(topic_files),
        "course_count": len(course_folders),
        "avg_composite_score": round(sum(composites) / len(composites), 1),
        "min_composite_score": round(min(composites), 1),
        "max_composite_score": round(max(composites), 1),
        "avg_frontmatter": round(sum(fm_scores) / len(fm_scores), 1),
        "avg_template_compliance": round(sum(tpl_scores) / len(tpl_scores), 1),
        "avg_link_validity": round(sum(link_scores) / len(link_scores), 1),
        "avg_word_count": round(sum(word_counts) / len(word_counts)),
        "total_word_count": sum(word_counts),
        "files_with_broken_links": sum(1 for s in file_scores.values() if s["link_broken"]),
        "files_with_exam_markers": sum(1 for s in file_scores.values() if s["exam_marker_count"] > 0),
        "files_with_naming_issues": sum(1 for s in file_scores.values() if not s["naming_valid"]),
    }

    return {"aggregate": aggregate, "files": file_scores}


def print_score_report(result: dict):
    """Print a human-readable score report."""
    if "error" in result:
        print(f"Error: {result['error']}")
        return

    agg = result["aggregate"]
    print("=" * 60)
    print("  VAULT QUALITY REPORT")
    print("=" * 60)
    print(f"  Timestamp:        {agg['timestamp'][:19]}")
    print(f"  Topic files:      {agg['file_count']}")
    print(f"  Courses:          {agg['course_count']}")
    print("-" * 60)
    print(f"  COMPOSITE SCORE:  {agg['avg_composite_score']}/100  (min: {agg['min_composite_score']}, max: {agg['max_composite_score']})")
    print("-" * 60)
    print(f"  Frontmatter:      {agg['avg_frontmatter']}%")
    print(f"  Template:         {agg['avg_template_compliance']}%")
    print(f"  Link validity:    {agg['avg_link_validity']}%")
    print(f"  Avg words/topic:  {agg['avg_word_count']}")
    print(f"  Total words:      {agg['total_word_count']}")
    print(f"  Broken links:     {agg['files_with_broken_links']} file(s)")
    print(f"  Exam markers:     {agg['files_with_exam_markers']}/{agg['file_count']} files")
    print(f"  Naming issues:    {agg['files_with_naming_issues']} file(s)")
    print("=" * 60)


def save_snapshot(vault_dir: str, snapshot_name: str):
    """Score vault and save as a named snapshot for comparison."""
    result = score_vault(vault_dir)
    if "error" in result:
        print(f"Error: {result['error']}")
        return

    snap_dir = Path(snapshot_name)
    snap_dir.mkdir(parents=True, exist_ok=True)
    snap_file = snap_dir / "scores.json"

    result["snapshot_name"] = snap_dir.name
    result["vault_dir"] = vault_dir

    with open(snap_file, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2, ensure_ascii=False)

    print_score_report(result)
    print(f"\nSnapshot saved to: {snap_file}")


def compare_snapshots(snapshot_dir: str, detail: bool = False):
    """Compare all snapshots in a directory."""
    snap_root = Path(snapshot_dir)
    if not snap_root.exists():
        print(f"Snapshot directory '{snapshot_dir}' not found.")
        return

    snapshots = []
    for d in sorted(snap_root.iterdir()):
        score_file = d / "scores.json" if d.is_dir() else None
        if score_file and score_file.exists():
            with open(score_file, "r", encoding="utf-8") as f:
                snapshots.append(json.load(f))

    if len(snapshots) < 2:
        print(f"Need at least 2 snapshots to compare. Found {len(snapshots)}.")
        return

    # Header
    names = [s.get("snapshot_name", "?") for s in snapshots]
    col_width = max(len(n) for n in names) + 2

    print("=" * (30 + col_width * len(names)))
    print("  MODEL COMPARISON")
    print("=" * (30 + col_width * len(names)))

    header = f"{'Metric':<28}" + "".join(f"{n:>{col_width}}" for n in names)
    print(header)
    print("-" * len(header))

    metrics = [
        ("Composite Score", "avg_composite_score"),
        ("Frontmatter %", "avg_frontmatter"),
        ("Template Compliance %", "avg_template_compliance"),
        ("Link Validity %", "avg_link_validity"),
        ("Avg Words/Topic", "avg_word_count"),
        ("Total Words", "total_word_count"),
        ("Topic Files", "file_count"),
        ("Broken Links (files)", "files_with_broken_links"),
        ("Has Exam Markers", "files_with_exam_markers"),
        ("Naming Issues", "files_with_naming_issues"),
    ]

    for label, key in metrics:
        values = [s["aggregate"].get(key, "—") for s in snapshots]
        row = f"{label:<28}" + "".join(f"{v:>{col_width}}" for v in values)
        print(row)

    # Delta row (last vs first)
    print("-" * len(header))
    a = snapshots[0]["aggregate"]
    b = snapshots[-1]["aggregate"]
    delta = b["avg_composite_score"] - a["avg_composite_score"]
    sign = "+" if delta >= 0 else ""
    print(f"{'Composite Delta':<28}" + " " * col_width + f"{sign}{delta:>{col_width - 1}.1f}")
    print("=" * len(header))

    # Winner
    best_idx = max(range(len(snapshots)), key=lambda i: snapshots[i]["aggregate"]["avg_composite_score"])
    print(f"\nBest: {names[best_idx]} ({snapshots[best_idx]['aggregate']['avg_composite_score']}/100)")

    if detail:
        print("\n--- Per-File Breakdown ---")
        # Collect all file paths across snapshots
        all_files = set()
        for s in snapshots:
            all_files.update(s.get("files", {}).keys())

        for fpath in sorted(all_files):
            print(f"\n  {fpath}:")
            for s in snapshots:
                name = s.get("snapshot_name", "?")
                fs = s.get("files", {}).get(fpath)
                if fs:
                    print(f"    {name}: composite={fs['composite_score']}, words={fs['word_count']}, links={fs['link_count']}, sections_missing={fs['sections_missing']}")
                else:
                    print(f"    {name}: (not found)")


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)

    cmd = sys.argv[1]

    if cmd == "score":
        vault_dir = sys.argv[2]
        result = score_vault(vault_dir)
        if "--json" in sys.argv:
            print(json.dumps(result, indent=2))
        else:
            print_score_report(result)

    elif cmd == "snapshot":
        if len(sys.argv) < 4:
            print("Usage: python validate.py snapshot <vault_dir> <snapshot_name>")
            sys.exit(1)
        save_snapshot(sys.argv[2], sys.argv[3])

    elif cmd == "compare":
        if len(sys.argv) < 3:
            print("Usage: python validate.py compare <snapshot_dir> [--detail]")
            sys.exit(1)
        compare_snapshots(sys.argv[2], "--detail" in sys.argv)

    else:
        print(f"Unknown command: {cmd}")
        print(__doc__)
        sys.exit(1)


if __name__ == "__main__":
    main()
