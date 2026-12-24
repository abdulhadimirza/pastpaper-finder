# Past Paper Question Review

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

Adjust the defaults as needed.

```powershell
uv run python main.py --data data/o_level_maths.jsonl --batch-size 20
```

When `--syllabus` or `--data` is omitted, the CLI asks for its path. Press Enter to use the displayed default.

Choose one or more papers when prompted. Press Enter to review all papers, or pass them directly with `--papers 1 2` (for example, `--papers 1` for Paper 1 only).

Set `--batch-size` to a value from 1 to 20. All batches start concurrently. If a batch fails, the CLI prints matches from successful batches, reports the failed batches to stderr, and exits with status 1. Use `--chat` for the original chat.

## Question data

Edit `data/o_level_maths.jsonl`. Each line is one JSON object. IDs must be unique. Put diagram descriptions inside `question_text` in the order they should appear. Use JSON's `\n` escape for line breaks.

Use `syllabuses/syllabus_4024.json` for the subject, papers and numbered topics. Each question requires an integer `paper` listed in the syllabus. For 4024, 1 is non-calculator and 2 is calculator. `skills` is a nonempty list of specific techniques or abilities used. `solution_steps` is a nonempty list of steps needed to answer the question.

```json
{"id":"example-1","year":2024,"paper":1,"question_number":1,"question_text":"Triangle ABC is shown below.\n[Diagram: AB = AC, angle BAC = 40 degrees.]\nFind angle ABC.","skills":["isosceles triangles"],"solution_steps":["The base angles are equal.","Divide 140 degrees by 2 to get 70 degrees."]}
```

The loader validates the required fields, checks paper numbers against the syllabus and rejects duplicate IDs. Extra fields in older datasets are accepted. Each review includes the subject, full topic list, student difficulties, question text, skills and solution steps. Review instructions are sent in the system message and batch data in the user message.

Use `--data PATH` for another dataset. Maths is the default syllabus. To review
another Cambridge subject, supply its matching syllabus JSON and question file.
For example, once both files are available

```powershell
uv run python main.py --syllabus syllabuses/syllabus_0625.json --data data/o_level_physics.jsonl
```

Each run uses one syllabus and one dataset. The syllabus must define `syllabus` and `years` as strings, a `papers` array of objects with integer `number` and string `name` fields, and a `topics` array of numbered strings such as `"1 Number"` and `"1.1 Types of number"`. Preserve the official numbering and order. The extraction prompt in
`prompts/past_paper_to_jsonl.md` accepts the matching syllabus as an attachment.
The practice pool displays question text and metadata. Solutions remain in the
data and are included in the model review.

## Tests

```powershell
uv run pytest
```
