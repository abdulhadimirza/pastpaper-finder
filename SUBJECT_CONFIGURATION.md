# Subject configuration reference

All subjects use a dated syllabus JSON, a detailed syllabus Markdown file and
question coverage for the selected syllabus period. Retrieval matches questions
against the student's difficulties using question text and any available skills
and solution steps.

## Required fields

| Subject | Question text | Skills | Solution steps | Syllabus JSON | Detailed Markdown | Coverage |
| --- | --- | --- | --- | --- | --- | --- |
| Mathematics | Yes | Yes | Yes | Yes | Yes | Yes |
| Physics | Yes | Yes | Yes | Yes | Yes | Yes |
| Chemistry | Yes | Yes | Yes | Yes | Yes | Yes |
| Computer Paper 1 | Yes | Yes | Yes | Topics 1–6 | Yes | Yes |
| Computer Paper 2 | Yes | Yes | No | Topics 7–10 | Yes | Yes |
| Pakistan Studies | Yes | No | No | Yes | Yes | Yes |
| Islamiat | Yes | No | No | Yes | Yes | Yes |

Computer uses one full syllabus JSON containing all topics. Each paper selects
its applicable topic numbers and their subtopics.

## Syllabus JSON settings

Store dated files in `syllabuses/<code>/<years>.json` and the corresponding
detailed Markdown in `syllabuses/<code>/<years>-detailed.md`.

Every syllabus JSON requires `syllabus`, `years`, `papers` and `topics`.
Each paper requires an integer `number` and a nonempty `name`.

| Paper setting | Default | Meaning |
| --- | --- | --- |
| `topic_numbers` | All topics | List of top level topic numbers for this paper |
| `skills` | `true` | Require a nonempty skills list in each question |
| `solution_steps` | `true` | Require a nonempty solution steps list in each question |

Example Computer paper definitions

```json
[
  {"number": 1, "name": "Paper 1", "topic_numbers": [1, 2, 3, 4, 5, 6]},
  {"number": 2, "name": "Paper 2", "topic_numbers": [7, 8, 9, 10], "solution_steps": false}
]
```

For each Pakistan Studies or Islamiat paper, set both fields to false.
Use the actual paper numbers and names from the syllabus.

```json
{"number": 1, "name": "Paper 1", "skills": false, "solution_steps": false}
```

## Question JSONL

All records retain `id`, `year`, `paper`, `variant`, `question_number`,
`question_text` and `syllabus_coverage`. Omit disabled fields entirely.

Coverage is keyed by syllabus period, for example

```json
{"syllabus_coverage": {"2026-2028": {"status": "included"}}}
```

Use `partial`, `excluded` or `uncertain` with a specific reason when
appropriate. Retrieval excludes missing coverage and excludes partial coverage
unless explicitly requested.

## Prompt workflow

- `prompts/syllabus_to_json.md` converts the syllabus PDF and supplied paper settings into JSON.
- `prompts/past_paper_to_jsonl.md` extracts questions and classifies coverage using the detailed Markdown. Supply the paper settings.
- `prompts/classify_existing_questions.md` classifies existing JSONL records against a syllabus period while preserving other fields.
- `prompts/subagent_prompt.md` passes the paper settings and detailed syllabus path to the extraction worker.

Runtime retrieval uses the syllabus JSON and stored coverage. The detailed
Markdown is used for classification during data preparation.
