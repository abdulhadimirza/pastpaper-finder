# O-Level Past Paper Question Review

Enter your weaknesses to get a practice pool of relevant questions. The language model reviews every question in the selected papers directly, in parallel batches of up to 20.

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

Choose one or more papers when prompted. Press Enter to review all papers, or pass them directly with `--papers 1 2` (for example, `--papers 1` for Paper 1 only).

Set `--batch-size` to a value from 1 to 20. All batches start concurrently. If a batch fails, the CLI prints matches from successful batches, reports the failed batches to stderr, and exits with status 1. Use `--chat` for the original chat.

## Question data

Edit `data/o_level_maths.jsonl`. Each line is one JSON object. IDs must be unique. Put diagram descriptions inside `question_text` in the order they should appear. Use JSON's `\n` escape for line breaks.

Use `syllabuses/syllabus_4024.json` for official syllabus IDs and names. The `syllabuses` directory can hold files for additional subjects. Each question requires an integer `paper` listed in the syllabus. For 4024, 1 is non-calculator and 2 is calculator. `topics` and `subtopics` contain string IDs, and `topic_names` and `subtopic_names` contain the corresponding names in the same order. Include all parent topics for the selected subtopics. `skills` describes the specific techniques used. `solution_steps` contains the steps needed to solve the question.

```json
{"id":"example-1","year":2024,"paper":1,"question_number":1,"question_text":"Triangle ABC is shown below.\n[Diagram: AB = AC, angle BAC = 40 degrees.]\nFind angle ABC.","topics":["4"],"subtopics":["4.6"],"topic_names":["Geometry"],"subtopic_names":["Angles"],"skills":["isosceles triangles"],"solution_steps":["The base angles are equal.","Divide 140 degrees by 2 to get 70 degrees."]}
```

The loader checks IDs, names and parent relationships against the taxonomy. Each review includes the question text, topic names, skills and solution steps.

Use `--data PATH` for another dataset. Maths is the default syllabus. To review
another Cambridge subject, supply its matching syllabus JSON and question file.
For example, once both files are available

```powershell
uv run python main.py --syllabus syllabuses/syllabus_0625.json --data data/o_level_physics.jsonl
```

Each run uses one syllabus and one dataset. The syllabus must use the existing
`papers`, `topics` and nested `subtopics` structure. The extraction prompt in
`prompts/past_paper_to_jsonl.md` accepts the matching syllabus as an attachment.
The practice pool displays question text and metadata. Solutions remain in the
data and are included in the model review.

## Tests

```powershell
uv run pytest
```
