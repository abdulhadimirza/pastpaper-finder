import json
import os
import sys
from datetime import date
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI, OpenAIError

ENV_FILE = Path(__file__).with_name(".env")


def get_date() -> str:
    return date.today().isoformat()


TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "get_date",
            "description": "Get the current local date in YYYY-MM-DD format.",
            "parameters": {"type": "object", "properties": {}},
        },
    }
]
TOOL_MAP = {"get_date": get_date}


def run_turn(client: OpenAI, messages: list, tools=None, tool_map=None) -> str:
    tools = TOOLS if tools is None else tools
    tool_map = TOOL_MAP if tool_map is None else tool_map
    for _ in range(10):
        response = client.chat.completions.create(
            model="deepseek-flash",
            messages=messages,
            tools=tools,
            stream=False,
            reasoning_effort="high",
            extra_body={"thinking": {"type": "enabled"}},
        )
        message = response.choices[0].message
        # Keep the entire message, including DeepSeek's reasoning_content.
        messages.append(message)
        if not message.tool_calls:
            return message.content or ""

        for call in message.tool_calls:
            try:
                function = tool_map[call.function.name]
                arguments = json.loads(call.function.arguments)
                result = function(**arguments)
                content = json.dumps({"result": result})
            except (KeyError, TypeError, ValueError) as error:
                content = json.dumps({"error": str(error)})
            messages.append({"role": "tool", "tool_call_id": call.id, "content": content})

    raise RuntimeError("Too many tool calls.")


def get_api_key() -> str:
    load_dotenv(ENV_FILE, override=False)
    return os.environ.get("DEEPSEEK_API_KEY", "").strip()


def main() -> int:
    try:
        api_key = get_api_key()
    except OSError as error:
        print(f"Could not read .env: {error}", file=sys.stderr)
        return 1
    if not api_key:
        print("Set DEEPSEEK_API_KEY in .env before starting the chat.", file=sys.stderr)
        return 1

    client = OpenAI(api_key=api_key, base_url="https://api.deepseek.com")
    messages = [{"role": "system", "content": "You are a helpful assistant"}]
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
                answer = run_turn(client, messages)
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


def retrieval_main() -> int:
    import argparse

    import retrieval

    parser = argparse.ArgumentParser(description="Find practice questions for your weaknesses.")
    parser.add_argument("--data", default="data/o_level_maths.jsonl")
    parser.add_argument("--cache", default=".cache/question_embeddings.json")
    parser.add_argument("--top-k", type=int, default=10)
    parser.add_argument("--batch-size", type=int, default=20)
    parser.add_argument("--chat", action="store_true", help="Open the original chat")
    args = parser.parse_args()
    if args.chat:
        return main()
    if args.top_k < 1 or args.batch_size < 1:
        parser.error("--top-k and --batch-size must be positive")
    try:
        questions = retrieval.load_questions(args.data)
        if not questions:
            print("No questions found.")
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
        embed = model.embed
        vectors = retrieval.cached_vectors(questions, args.cache, retrieval.MODEL, embed)
        with OpenAI(api_key=api_key, base_url="https://api.deepseek.com") as client:
            pool = retrieval.practice_pool(client, run_turn, questions, weaknesses, vectors,
                                           embed, args.top_k, args.batch_size)
        if not pool:
            print("No highly relevant questions found.")
        for question in pool:
            print(f"\n{question['id']} | {question['year']} | Question {question['question_number']}")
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
