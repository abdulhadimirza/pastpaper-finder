Convert the supplied syllabus PDF (cropped to the subject content) into concise JSON for the retrieval app.

## Inputs

- The syllabus PDF
- The syllabus title, years and paper details if they are not visible in the crop
- Any paper settings for `topic_numbers`, `skills` and `solution_steps`

Ask for missing metadata or paper settings when needed. Do not invent them. The field settings describe the extraction workflow and may not be stated in the PDF.

## Output structure

Use this structure, replacing the example values with the supplied syllabus details.

```json
{
  "syllabus": "Full syllabus title and code",
  "years": "2025-2027",
  "papers": [
    {"number": 1, "name": "Paper name"}
  ],
  "topics": ["1 Topic", "1.1 Subtopic"]
}
```

Keep `topics` a flat array of strings. Include every topic and subtopic heading in source order, retaining its numbering and wording. Exclude objectives, notes and examples. Include all papers with their integer numbers and names.

## Paper settings

Each paper may include the following settings.

- `topic_numbers` is a nonempty array of unique top level topic numbers. Include it when a paper uses only part of the syllabus. Keep the full topic list in `topics`; the selected numbers also include their subtopics.
- `skills` is a boolean. Set it to false when question extraction should omit skills.
- `solution_steps` is a boolean. Set it to false when question extraction should omit solutions.

Omitted settings default to all topics, skills enabled and solution steps enabled. Use the supplied settings and omit defaults when they are unnecessary. Every subject retains topics and syllabus coverage classification.

For example, if the supplied paper settings assign topics 1–6 to Paper 1 and 7–10 to Paper 2, the paper definitions can be:

```json
[
  {"number": 1, "name": "Paper 1", "topic_numbers": [1, 2, 3, 4, 5, 6]},
  {"number": 2, "name": "Paper 2", "topic_numbers": [7, 8, 9, 10], "solution_steps": false}
]
```

For a paper that needs question text and syllabus coverage only, use `"skills": false` and `"solution_steps": false` in its definition. Keep its number and name and retain the syllabus topics.

Check that each selected topic number exists in the full topic list. If paper details or topic assignments needed for the requested configuration are unavailable, ask before responding.

Return valid JSON formatted in a code block once you have all the information required to construct it.
