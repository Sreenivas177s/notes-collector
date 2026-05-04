"""
Extract text from source files (PDF, PPT, DOCX, etc.) using Microsoft's MarkItDown.
Usage: python extract.py <source_file> <output_dir>
       python extract.py --batch <sources_dir> <output_dir>
"""

import sys
import os
import json
import subprocess
from pathlib import Path
from datetime import datetime

SUPPORTED_EXTENSIONS = {".pdf", ".pptx", ".ppt", ".docx", ".doc", ".xlsx", ".xls", ".html", ".txt", ".csv", ".epub"}


def extract_single(source_path: str, output_dir: str) -> dict:
    """Extract a single file using markitdown CLI and return metadata."""
    source = Path(source_path)
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    if source.suffix.lower() not in SUPPORTED_EXTENSIONS:
        return {"status": "skipped", "file": str(source), "reason": f"Unsupported extension: {source.suffix}"}

    output_file = out_dir / f"{source.stem}.md"

    try:
        result = subprocess.run(
            [sys.executable, "-m", "markitdown", str(source), "-o", str(output_file)],
            capture_output=True,
            text=True,
            timeout=120,
        )
        if result.returncode != 0:
            return {
                "status": "error",
                "file": str(source),
                "error": result.stderr.strip(),
            }
        return {
            "status": "success",
            "file": str(source),
            "output": str(output_file),
            "size_bytes": output_file.stat().st_size if output_file.exists() else 0,
            "extracted_at": datetime.now().isoformat(),
        }
    except FileNotFoundError:
        return {
            "status": "error",
            "file": str(source),
            "error": "markitdown not installed. Run: pip install 'markitdown[all]'  (use 'python -m markitdown' to invoke)",
        }
    except subprocess.TimeoutExpired:
        return {"status": "error", "file": str(source), "error": "Extraction timed out (>120s)"}


def extract_batch(sources_dir: str, output_dir: str) -> list:
    """Extract all supported files from a directory."""
    sources = Path(sources_dir)
    results = []

    if not sources.exists():
        print(f"Error: Sources directory '{sources_dir}' does not exist.")
        sys.exit(1)

    for f in sorted(sources.iterdir()):
        if f.is_file() and f.suffix.lower() in SUPPORTED_EXTENSIONS:
            print(f"Extracting: {f.name}...")
            result = extract_single(str(f), output_dir)
            results.append(result)
            status = result["status"]
            print(f"  -> {status}")

    return results


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)

    if sys.argv[1] == "--batch":
        if len(sys.argv) < 4:
            print("Usage: python extract.py --batch <sources_dir> <output_dir>")
            sys.exit(1)
        results = extract_batch(sys.argv[2], sys.argv[3])
    else:
        results = [extract_single(sys.argv[1], sys.argv[2])]

    # Print summary
    print(json.dumps(results, indent=2))
    success = sum(1 for r in results if r["status"] == "success")
    print(f"\n{success}/{len(results)} files extracted successfully.")


if __name__ == "__main__":
    main()
