import json
import os
import sys
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import cast

from dotenv import load_dotenv
from openai import OpenAI, OpenAIError
from openai.types.chat import ChatCompletionMessageParam, ChatCompletionToolParam

from retrieval import Messages, ToolHandler

ENV_FILE = Path(__file__).with_name(".env")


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
             tool_map: dict[str, Callable[..., object]] | None = None) -> str:
    """Run a chat turn until the model finishes calling tools.

    Args:
        client: API client for requests.
        messages: Conversation history.
        tools: Tool schemas to expose.
        tool_map: Implementations of the exposed tools.
    """
    tools = TOOLS if tools is None else tools
    tool_map = TOOL_MAP if tool_map is None else tool_map
    for round_number in range(1, 11):
        print_exchange(f"LLM request {round_number} · messages", messages)
        response = client.chat.completions.create(
            model="deepseek-flash",
            messages=messages,
            tools=tools,
            stream=False,
            reasoning_effort="high",
            extra_body={"thinking": {"type": "enabled"}},
        )
        message = response.choices[0].message
        print_exchange(f"LLM response {round_number}", message.model_dump(exclude_none=True))
        # Keep the entire message, including DeepSeek's reasoning_content.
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
    """Load the DeepSeek API key from the environment."""
    load_dotenv(ENV_FILE, override=False)
    return os.environ.get("DEEPSEEK_API_KEY", "").strip()


def main() -> int:
    """Run the interactive chat and return its exit code."""
    try:
        api_key = get_api_key()
    except OSError as error:
        print(f"Could not read .env: {error}", file=sys.stderr)
        return 1
    if not api_key:
        print("Set DEEPSEEK_API_KEY in .env before starting the chat.", file=sys.stderr)
        return 1

    client = OpenAI(api_key=api_key, base_url="https://api.deepseek.com")
    messages: Messages = [{"role": "system", "content": "You are a helpful assistant"}]
    print("DeepSeek chat. Type 'exit' or 'quit' to leave.")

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
            except (OpenAIError, RuntimeError) as error:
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
            print("Set DEEPSEEK_API_KEY in .env.", file=sys.stderr)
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
        with OpenAI(api_key=api_key, base_url="https://api.deepseek.com") as client:
            pool = retrieval.practice_pool(client=client, run_turn=run_turn, questions=questions,
                                           weaknesses=weaknesses, vectors=vectors, embed=embed,
                                             top_k=args.top_k, batch_size=args.batch_size, papers=papers)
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
