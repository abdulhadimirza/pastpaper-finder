# O-Level Maths Question Retrieval

Enter your weaknesses to get a practice pool of relevant questions. FastEmbed searches locally using cached embeddings, and DeepSeek generates search queries and reviews each candidate batch.

## Run

Install [uv](https://docs.astral.sh/uv/) and put your key in `.env` beside `main.py`.

```dotenv
DEEPSEEK_API_KEY=your-api-key
```

```powershell
uv sync
uv run python main.py
```

The embedding model downloads on first use. DeepSeek receives the student's input and candidate questions with their solutions. API usage may incur charges.

Adjust the defaults as needed.

```powershell
uv run python main.py --data data/o_level_maths.jsonl --top-k 10 --batch-size 20
```

Use `--cache PATH` to change the embedding cache location. Use `--chat` for the original chat.

## Question data

Edit `data/o_level_maths.jsonl`. Each line is one JSON object with `id`, `year`, `question_number`, `question_text`, `skills` and `solution_steps`. IDs must be unique. Put diagram descriptions inside `question_text` in the order they should appear. Use JSON's `\n` escape for line breaks.

```json
{"id":"example-1","year":2024,"question_number":1,"question_text":"Triangle ABC is shown below.\n[Diagram: AB = AC, angle BAC = 40 degrees.]\nFind angle ABC.","skills":["isosceles triangles"],"solution_steps":["The base angles are equal.","Divide 140 degrees by 2 to get 70 degrees."]}
```

Use a different dataset path for another subject. The practice pool displays question text and metadata. Solutions remain in the data and are included in the DeepSeek review.

## Tests

```powershell
uv run pytest
```
