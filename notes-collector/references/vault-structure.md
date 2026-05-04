# Vault Structure Reference

## Directory Layout

```
vault/
├── .obsidian/                   # Obsidian settings
│   └── graph.json               # Graph view config
├── _Index.md                    # Master index — all courses and topics
├── _Courses/                    # Course overview pages
│   ├── Course-Name-1.md         # One per course
│   └── Course-Name-2.md
├── Course-Name-1/               # Topic notes folder per course
│   ├── Topic-A.md
│   ├── Topic-B.md
│   └── Topic-C.md
└── Course-Name-2/
    ├── Topic-X.md
    └── Topic-Y.md
```

## File Naming Rules

- Use **kebab-case** for folder and file names: `data-structures`, `binary-search-tree.md`
- No spaces in file names — use hyphens
- Course folders match course name exactly (kebab-case)
- Topic files: `Topic-Name.md` (title case in content, kebab-case filename)

## _Index.md Format

```markdown
---
created: 2026-05-04T10:00:00
type: index
---

# 📚 Notes Vault Index

## Courses

| Course | Trimester | Topics | Last Updated |
|--------|-----------|--------|--------------|
| [[_Courses/Course-Name]] | T1 | 12 | 2026-05-04 |

## Recent Additions
- [[Course-Name/Topic-A]] — Week 3
- [[Course-Name/Topic-B]] — Week 3
```

## Course Page Format (_Courses/Course-Name.md)

```markdown
---
created: 2026-05-04T10:00:00
type: course
course: Course Name
trimester: 1
---

# Course Name

## Topics by Week

### Week 1
- [[Course-Name/Topic-A|Topic A]] ⭐
- [[Course-Name/Topic-B|Topic B]]

### Week 2
- [[Course-Name/Topic-C|Topic C]] ⭐

## Related Courses
- [[_Courses/Related-Course]]

## Key Concepts
- Concept 1 → see [[Course-Name/Topic-A]]
- Concept 2 → see [[Course-Name/Topic-B]]
```

## Linking Conventions

1. **Topic → Topic** (same course): `[[Topic-B]]` or `[[Topic-B|display text]]`
2. **Topic → Topic** (cross-course): `[[Other-Course/Topic-X|Topic X (Other Course)]]`
3. **Topic → Course**: `[[_Courses/Course-Name|Course Name]]`
4. **Course → Topic**: `[[Course-Name/Topic-A|Topic A]]`
5. **Index → Course**: `[[_Courses/Course-Name]]`

## Graph View Optimization

- Every topic MUST link back to its course page
- Every topic SHOULD link to at least one related topic
- Use tags for cross-cutting concerns: `#important`, `#exam-likely`, `#formula`
- The graph will show: Index → Courses → Topics (with cross-links between related topics)
