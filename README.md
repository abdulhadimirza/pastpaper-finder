# Past Paper Question Review

## Download past papers

Run the standalone downloader from this folder.

```powershell
uv run python download_papers.py
```

Enter a four digit subject code such as `4024` and an inclusive year range such
as `18-26` or `2018-2026`. The script downloads available summer and winter
question papers and mark schemes from PapaCambridge into
`data/<subject>/papers/<year>/`, retaining their original filenames.

The script uses Python's standard library. It skips existing files with a PDF
header and end marker, retries temporary failures, and writes new downloads
through temporary files. If the CAIE index is unavailable or has no matching
entries, it checks possible filenames directly. This fallback can make many
requests. Missing files are counted in the final summary. A nonzero exit status
means no files were found or at least one download failed.

An internet connection and access to PapaCambridge are required. The script
does not create question JSONL files or update the syllabus.

Describe what the student struggles with to get a practice pool of relevant questions. The language model reviews every question in the selected papers directly, in parallel batches of up to 20.

## Run

Install [uv](https://docs.astral.sh/uv/) and put your key in `.env` beside `main.py`.

```dotenv
LLM_API_KEY=your-api-key
```

```powershell
uv sync
uv run python main.py
```

The configured model receives the student's input and each batch of questions with their solutions. API usage may incur charges.

## Model configuration

The default endpoint and model use the existing provider integration. To use another OpenAI-compatible chat API, set these values in `.env`.

```dotenv
LLM_BASE_URL=https://your-provider.example/v1
LLM_MODEL=your-model-name
LLM_API_KEY=your-api-key
```

Reasoning settings are sent by default for the original endpoint. For another endpoint that supports `reasoning_effort`, set `LLM_REASONING_ENABLED=true`. Otherwise leave it unset or set it to `false`. Provider-specific thinking options are only sent to the original endpoint. Existing installations can continue using `DEEPSEEK_API_KEY` with that endpoint.

Choose a subject from the menu or pass its code directly.

```powershell
uv run python main.py --subject 4024 --papers 1,2 --variants 1,3 --batch-size 20
```

The CLI selects the syllabus whose filename covers the current year. Use
`--syllabus-version 2025-2027` to select an older version. If no version or
multiple versions cover the current year, select a version explicitly.
Custom datasets can supply both `--syllabus PATH` and `--data PATH` to skip
the subject menu. Either path can also override the corresponding subject default.

Choose papers and variants using comma-separated numbers when prompted. Press Enter to select all. Pass `--papers 1,2` and `--variants 1,3` to select them directly. Variant numbers apply across the selected papers.

Set `--batch-size` to a value from 1 to 20. Each batch contains questions from one paper number. All batches start concurrently. If a batch fails, the CLI prints matches from successful batches, reports the failed batches to stderr, and exits with status 1. Use `--chat` for the original chat.

## Question data

The repository tracks subject definitions under `syllabuses/<code>/<start>-<end>.json`.
Add local materials under the matching subject code.

```text
syllabuses/4024/2025-2027.json
data/4024/papers/2025/4024_s25_qp_22.pdf
data/4024/papers/2025/4024_s25_ms_22.pdf
data/4024/questions/4024_s25_qp_22.jsonl
data/4024/derived/questions.jsonl
```

Edit the component files in `questions/`. Each line is one JSON object.
Keep IDs stable and unique across components. Put diagram descriptions inside
`question_text` in the order they should appear. Use JSON's `\n` escape for line breaks.
The CLI validates and rebuilds the derived file from the component files.
To validate or rebuild separately, run

```powershell
uv run python -m subject_data --subject 4024 --check
uv run python -m subject_data --subject 4024
```

The syllabus defines the subject, papers and numbered topics. Each question
requires an integer `paper` listed in the selected syllabus and a positive integer `variant`. `skills` and
`solution_steps` are nonempty lists. Preserve the full component code in
the filename and ID, including the session and variant. The builder checks that
each ID begins with the component filename stem followed by an underscore.

```json
{"id":"example-1","year":2024,"paper":1,"variant":1,"question_number":1,"question_text":"Triangle ABC is shown below.\n[Diagram: AB = AC, angle BAC = 40 degrees.]\nFind angle ABC.","skills":["isosceles triangles"],"solution_steps":["The base angles are equal.","Divide 140 degrees by 2 to get 70 degrees."]}
```

The loader validates the required fields, checks paper numbers against the syllabus and rejects duplicate IDs. Extra fields in older datasets are accepted. Each review includes the subject, full topic list, student difficulties, question text, skills and solution steps. Review instructions are sent in the system message and batch data in the user message.

Each syllabus must define `syllabus` and `years` as strings, a `papers`
array of objects with integer `number` and string `name` fields, and a
`topics` array of numbered strings. Preserve the official numbering and order.
The extraction prompt in
`prompts/past_paper_to_jsonl.md` accepts the matching syllabus as an attachment.
The practice pool displays question text and metadata. Solutions remain in the
data and are included in the model review.

Real PDFs, extracted questions and derived files stay in the ignored `data/`
folder. The repository includes original synthetic fixtures in `tests/fixtures/`
for testing. Review rights before sharing exam material or syllabus text.

## Tests

```powershell
uv run pytest
```

### Paper settings

Dated syllabus JSON files can optionally set `topic_numbers`, `skills` and
`solution_steps` on each paper. Omitted settings mean all topics and both
fields are required. Topic numbers refer to the first number in each topic
heading, including its subtopics.

For Computer, put the full syllabus in `syllabuses/<code>/<years>.json` and
configure its papers like this

```json
"papers": [
  {"number": 1, "name": "Theory", "topic_numbers": [1, 2, 3, 4, 5, 6]},
  {"number": 2, "name": "Problem Solving", "topic_numbers": [7, 8, 9, 10], "solution_steps": false}
]
```

Use the actual paper names and topic numbering from your syllabus.
Pakistan Studies and Islamiyat use the same dated syllabus JSON and detailed
Markdown as other subjects. Set `skills` and `solution_steps` to false on
each paper. Their JSONL records retain identifiers, `question_text` and
`syllabus_coverage`. Put component files in `data/<code>/questions/`.

When using the extraction prompt, supply the paper number, enabled fields
and applicable topic numbers. Always provide the detailed syllabus for coverage classification. Review the generated records with
`python subject_data.py --subject <code> --check`.
