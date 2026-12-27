Convert the supplied syllabus PDF (cropped to the subject content) into concise JSON. Use any supplied syllabus title, years and paper details if they are not visible in the crop. Do not invent missing details.

Use this structure:

```json
{
  "syllabus": "Full syllabus title and code",
  "years": "2025-2027",
  "papers": [{"number": 1, "name": "Paper name"}],
  "topics": ["1 Topic", "1.1 Subtopic"]
}
```

Keep `topics` a flat array of strings. Include each topic and subtopic heading in source order, retaining its numbering and wording. Exclude objectives, notes and examples. Include all papers with their numbers and names. Ask for any required metadata absent from the supplied material.

If papers details are not available in PDF, ask me before responding.

Return valid JSON formatted in a code block once you have all the information required to construct it.
