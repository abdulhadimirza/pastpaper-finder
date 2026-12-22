# O-Level Maths Question Retrieval

Enter your weaknesses to get a practice pool of relevant questions. FastEmbed searches locally using cached embeddings, and a language model generates search queries and reviews each candidate batch.

## Run

Install [uv](https://docs.astral.sh/uv/) and put your key in `.env` beside `main.py`.

```dotenv
LLM_API_KEY=your-api-key
```

```powershell
uv sync
uv run python main.py
```

The embedding model downloads on first use. The configured model receives the student's input and candidate questions with their solutions. API usage may incur charges.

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
uv run python main.py --data data/o_level_maths.jsonl --top-k 10 --batch-size 20
```

Choose one or more papers when prompted. Press Enter to search all papers, or pass them directly with `--papers 1 2` (for example, `--papers 1` for Paper 1 only).

Use `--cache PATH` to change the embedding cache location. Use `--chat` for the original chat.

## Question data

Edit `data/o_level_maths.jsonl`. Each line is one JSON object. IDs must be unique. Put diagram descriptions inside `question_text` in the order they should appear. Use JSON's `\n` escape for line breaks.

Use `syllabuses/syllabus_4024.json` for official syllabus IDs and names. The `syllabuses` directory can hold files for additional subjects. Each question requires an integer `paper` listed in the syllabus. For 4024, 1 is non-calculator and 2 is calculator. `topics` and `subtopics` contain string IDs, and `topic_names` and `subtopic_names` contain the corresponding names in the same order. Include all parent topics for the selected subtopics. `skills` describes the specific techniques used. `solution_steps` contains the steps needed to solve the question.

```json
{"id":"example-1","year":2024,"paper":1,"question_number":1,"question_text":"Triangle ABC is shown below.\n[Diagram: AB = AC, angle BAC = 40 degrees.]\nFind angle ABC.","topics":["4"],"subtopics":["4.6"],"topic_names":["Geometry"],"subtopic_names":["Angles"],"skills":["isosceles triangles"],"solution_steps":["The base angles are equal.","Divide 140 degrees by 2 to get 70 degrees."]}
```

The loader checks IDs, names and parent relationships against the taxonomy. Existing JSONL files need the new fields before loading. `retrieval_text()` constructs embedding text at runtime from names, skills and solution steps. The embedding cache is keyed by model and text, so changed text is embedded again.

Use `--data PATH` for another 4024 dataset. The practice pool displays question text and metadata. Solutions remain in the data and are included in the model review.

## Tests

```powershell
uv run pytest
```
