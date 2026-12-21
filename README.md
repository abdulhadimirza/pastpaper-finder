# pastpaper-finder

A simple interactive terminal chat using the DeepSeek API through the OpenAI Python SDK.

## Setup

Install dependencies with `uv sync`, then put your API key in a `.env` file beside `main.py`.
Copy `.env.example` to `.env` if needed and edit it to contain:

```dotenv
DEEPSEEK_API_KEY=your-api-key
```

```powershell
uv sync
uv run python main.py
```

The `.env` file is ignored by Git. An existing `DEEPSEEK_API_KEY` environment variable takes precedence.
You can also run `pip install openai python-dotenv` and then `python main.py`.

Type `exit` or `quit` to end the chat. Conversation history is kept in memory until the program exits.
