# Note Template Reference

## Topic Note Template

Every topic `.md` file MUST follow this structure:

```markdown
---
created: YYYY-MM-DDTHH:MM:SS
week: <number>
course: <course-name>
trimester: <number>
source: <original-filename>
tags:
  - <tag1>
  - <tag2>
type: topic
---

# Topic Title

> **Course**: [[_Courses/Course-Name|Course Name]] | **Week**: N | **Trimester**: N

## Overview
Brief 2-3 sentence summary of this topic. What it is, why it matters.

## Key Concepts

### Concept 1
Detailed explanation with examples.

**Example:**
> Concrete example demonstrating the concept.

### Concept 2
Explanation...

## Definitions
| Term | Definition |
|------|-----------|
| Term 1 | Definition... |
| Term 2 | Definition... |

## Formulas / Key Equations
> If applicable. Use LaTeX: $E = mc^2$

## Important Points ⭐
- Point likely to appear in exam
- Critical concept to remember
- Common pitfall to avoid

## Related Topics
- [[Topic-B]] — how this connects
- [[Other-Course/Topic-X|Topic X]] — cross-reference

## Source Reference
- Source file: `original-filename.pdf`
- Pages/Slides: N-M (if applicable)
```

## Mandatory Fields Checklist

Before creating any note, verify these are present:

1. ✅ `created` — ISO timestamp of creation
2. ✅ `week` — Week number (ask user if not known)
3. ✅ `course` — Course identifier
4. ✅ `trimester` — Trimester number (ask user if not known)
5. ✅ `source` — Original file name
6. ✅ Back-link to course page: `[[_Courses/Course-Name]]`
7. ✅ At least one `## Important Points ⭐` entry

## Important/Exam-Likely Markers

Use these consistently:
- ⭐ after a topic link in course index = important topic
- `#exam-likely` tag in frontmatter = likely exam content
- `#formula` tag = contains formulas/equations
- `> ⚠️ **Exam Tip:** ...` callout inside notes = specific exam advice
- Bold key terms on first use in any section

## Content Extraction Guidelines

When converting raw extracted text into structured notes:

1. **Identify distinct topics** — Each slide deck section header, PDF chapter, or transcript segment break = potential new topic file
2. **Merge small related topics** — If a topic has fewer than 3 bullet points, merge with parent or sibling
3. **Split large topics** — If a topic exceeds ~300 lines, split into sub-topics
4. **Preserve examples** — Always keep code examples, diagrams (described), worked problems
5. **Mark uncertain content** — If extraction is garbled or unclear, add `> ⚠️ **Review needed:** extracted text unclear here`
