Inputs include the target paper number and, where applicable, its allowed topic numbers. Use only the corresponding sections of the detailed syllabus, including their subtopics, when classifying coverage.

<path/to/syllabus-detailed>
<path/to/files>

Classify the questions in the supplied JSONL file(s) inside the given folder(s) against the attached detailed
syllabus. Use the syllabus version in the Markdown filename (e.g. `2025-2027`).

For each question, add or update `syllabus_coverage` using this structure:

```json
"syllabus_coverage": {
  "2025-2027": {
    "status": "included"
  }
}
```

Use one status per question:

- `included` — all parts are within the syllabus.
- `partial` — some parts are within the syllabus and others are outside it.
- `excluded` — all parts are outside the syllabus.
- `uncertain` — the available syllabus information is insufficient to decide.

Assess the knowledge, skills, methods and depth required by every subpart.
Check the detailed syllabus objectives and restrictions. Omit `reason` for
`included`. For all other statuses, give a brief, specific `reason`, identifying
affected subparts where applicable. Remove any existing `reason` if the target
status becomes `included`.

Preserve all existing fields, question text, solutions, IDs and record order.
Preserve coverage entries for other syllabus versions.

Return valid UTF-8 JSONL with one record per line. Verify that every input
record appears exactly once and has a classification for the target version.
