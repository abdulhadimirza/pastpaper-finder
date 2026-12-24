import json
import os
import sys
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import cast

from dotenv import load_dotenv
from openai import OpenAI, OpenAIError, omit
from openai.types.chat import ChatCompletionMessageParam, ChatCompletionToolParam

from retrieval import Messages, ReasoningEffort, ToolHandler

ENV_FILE = Path(__file__).with_name(".env")
DEFAULT_API_URL = "https://api.deepseek.com"
DEFAULT_MODEL = "deepseek-flash"


def get_api_url() -> str:
    """Return the configured chat API endpoint."""
    return os.environ.get("LLM_BASE_URL", "").strip() or DEFAULT_API_URL


def get_model() -> str:
    """Return the configured chat model name."""
    model = os.environ.get("LLM_MODEL", "").strip()
    if not model and get_api_url().rstrip("/") != DEFAULT_API_URL:
        raise ValueError("Set LLM_MODEL for the configured API endpoint.")
    return model or DEFAULT_MODEL


def get_date() -> str:
    """Return the local date for the date tool."""
    return date.today().isoformat()


TOOLS: list[ChatCompletionToolParam] = [
    {
        "type": "function",
        "function": {
            "name": "get_date",
            "description": "Get the current local date in YYYY-MM-DD format.",
            "parameters": {"type": "object", "properties": {}},
        },
    }
]
TOOL_MAP: dict[str, ToolHandler] = {"get_date": get_date}


def print_exchange(label: str, value: object) -> None:
    """Display an exchange for debugging.

    Args:
        label: Heading for the payload.
        value: Value to process.
    """
    print(f"\n--- {label} ---", flush=True)
    print(json.dumps(value, indent=2, ensure_ascii=False, default=str), flush=True)


def run_turn(*, client: OpenAI, messages: Messages,
             tools: list[ChatCompletionToolParam] | None = None,
             tool_map: dict[str, Callable[..., object]] | None = None,
             reasoning_effort: ReasoningEffort = "high") -> str:
    """Run a chat turn until the model finishes calling tools.

    Args:
        client: API client for requests.
        messages: Conversation history.
        tools: Tool schemas to expose.
        tool_map: Implementations of the exposed tools.
        reasoning_effort: Requested reasoning effort for this turn.
    """
    tools = TOOLS if tools is None else tools
    tool_map = TOOL_MAP if tool_map is None else tool_map
    use_default_provider = str(client.base_url).rstrip("/") == DEFAULT_API_URL
    reasoning_enabled = os.environ.get("LLM_REASONING_ENABLED", "").strip().lower()
    if reasoning_enabled not in {"", "true", "false"}:
        raise ValueError("LLM_REASONING_ENABLED must be true or false")
    send_reasoning = reasoning_enabled == "true" if reasoning_enabled else use_default_provider
    thinking_options = {"thinking": {"type": "enabled"}} if use_default_provider and send_reasoning else None
    for round_number in range(1, 11):
        print_exchange(f"LLM request {round_number} · messages", messages)
        response = client.chat.completions.create(
            model=get_model(),
            messages=messages,
            tools=tools,
            stream=False,
            reasoning_effort=reasoning_effort if send_reasoning else omit,
            extra_body=thinking_options,
        )
        message = response.choices[0].message
        print_exchange(f"LLM response {round_number}", message.model_dump(exclude_none=True))
        # Preserve provider response fields, including reasoning content for tool calls.
        messages.append(cast(ChatCompletionMessageParam, message.model_dump(exclude_none=True)))
        if not message.tool_calls:
            return message.content or ""

        for call in message.tool_calls:
            if call.type != "function":
                continue
            try:
                function = tool_map[call.function.name]
                arguments = json.loads(call.function.arguments)
                result = function(**arguments)
                content = json.dumps({"result": result})
            except (KeyError, TypeError, ValueError) as error:
                content = json.dumps({"error": str(error)})
            print_exchange(f"Tool result · {call.function.name}", json.loads(content))
            messages.append({"role": "tool", "tool_call_id": call.id, "content": content})

    raise RuntimeError("Too many tool calls.")


def get_api_key() -> str:
    """Load the API key from the environment."""
    load_dotenv(ENV_FILE, override=False)
    key = os.environ.get("LLM_API_KEY", "").strip()
    if not key and get_api_url().rstrip("/") == DEFAULT_API_URL:
        # Support existing installations using the original key variable.
        key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
    return key


def main() -> int:
    """Run the interactive chat and return its exit code."""
    try:
        api_key = get_api_key()
    except OSError as error:
        print(f"Could not read .env: {error}", file=sys.stderr)
        return 1
    if not api_key:
        print("Set LLM_API_KEY in .env before starting the chat.", file=sys.stderr)
        return 1

    client = OpenAI(api_key=api_key, base_url=get_api_url())
    messages: Messages = [{"role": "system", "content": "You are a helpful assistant"}]
    print("Model chat. Type 'exit' or 'quit' to leave.")

    try:
        while True:
            prompt = input("You: ").strip()
            if prompt.lower() in {"exit", "quit"}:
                break
            if not prompt:
                continue

            messages.append({"role": "user", "content": prompt})
            checkpoint = len(messages) - 1
            try:
                answer = run_turn(client=client, messages=messages)
            except (OpenAIError, RuntimeError, ValueError) as error:
                del messages[checkpoint:]
                print(f"Request error: {error}", file=sys.stderr)
                continue

            print(f"Assistant: {answer}")
    except (KeyboardInterrupt, EOFError):
        print()
    finally:
        client.close()

    return 0


def prompt_papers(available: dict[int, str]) -> set[int]:
    """Ask the user which papers to search.

    Args:
        available: Paper numbers and their display names.
    """
    print("Available papers")
    for number, name in sorted(available.items()):
        print(f"  {number} · {name}")
    while True:
        answer = input("Select papers (e.g. 1 2; Enter for all) > ").strip()
        if not answer:
            return set(available)
        try:
            numbers = [int(value) for value in answer.replace(",", " ").split()]
            if not numbers or not set(numbers) <= available.keys():
                raise ValueError
            return set(numbers)
        except ValueError:
            print("Enter one or more listed paper numbers.")


def retrieval_main() -> int:
    """Run the interactive retrieval CLI and return its exit code."""
    import argparse

    import retrieval

    parser = argparse.ArgumentParser(description="Find practice questions for your weaknesses.")
    parser.add_argument("--data", default="data/o_level_maths.jsonl")
    parser.add_argument("--cache", default=".cache/question_embeddings.json")
    parser.add_argument("--top-k", type=int, default=10)
    parser.add_argument("--retrieval-mode", choices=("hybrid", "semantic"), default="hybrid")
    parser.add_argument("--batch-size", type=int, default=20)
    parser.add_argument("--papers", type=int, nargs="+", help="Paper numbers to search")
    parser.add_argument("--chat", action="store_true", help="Open the original chat")
    args = parser.parse_args()
    if args.chat:
        return main()
    if args.top_k < 1 or args.batch_size < 1:
        parser.error("--top-k and --batch-size must be positive")
    try:
        taxonomy = retrieval.load_taxonomy()
        papers = (retrieval.select_papers(papers=args.papers, taxonomy=taxonomy)
                  if args.papers is not None else None)
        questions = retrieval.load_questions(path=args.data)
        if not questions:
            print("No questions found.")
            return 0
        if papers is None:
            papers = prompt_papers(taxonomy["papers"])
        questions = retrieval.filter_papers(questions=questions, papers=papers)
        if not questions:
            print("No questions found for the selected papers.")
            return 0
        weaknesses = input("What topics or skills do you struggle with? ").strip()
        if not weaknesses:
            print("Enter at least one weakness.")
            return 1
        api_key = get_api_key()
        if not api_key:
            print("Set LLM_API_KEY in .env.", file=sys.stderr)
            return 1
        from fastembed import TextEmbedding

        model = TextEmbedding(model_name=retrieval.MODEL, cache_dir=".cache/fastembed")
        def embed(*, documents: list[str]) -> list[list[float]]:
            """Embed text using the local model.

            Args:
                documents: Texts to embed.
            """
            return [[float(value) for value in vector] for vector in model.embed(documents=documents)]
        vectors = retrieval.cached_vectors(questions=questions, cache_path=args.cache, model_name=retrieval.MODEL,
                                           embed=embed)
        with OpenAI(api_key=api_key, base_url=get_api_url()) as client:
            pool = retrieval.practice_pool(client=client, run_turn=run_turn, questions=questions,
                                           weaknesses=weaknesses, vectors=vectors, embed=embed,
                                           top_k=args.top_k, batch_size=args.batch_size, papers=papers,
                                           retrieval_mode=args.retrieval_mode)
        if not pool:
            print("No highly relevant questions found.")
        for question in pool:
            print(f"\n{question['id']} | {question['year']} | Paper {question['paper']} | Question {question['question_number']}")
            print(question["question_text"])
        return 0
    except (OSError, ValueError, RuntimeError, OpenAIError) as error:
        print(f"Retrieval error: {error}", file=sys.stderr)
        return 1
    except (KeyboardInterrupt, EOFError):
        print()
        return 1


if __name__ == "__main__":
    raise SystemExit(retrieval_main())
