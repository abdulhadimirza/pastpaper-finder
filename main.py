import argparse
import json
import os
import sys
from collections.abc import Callable
from datetime import date
from functools import partial
from pathlib import Path
from threading import Lock
from typing import Literal, cast

from dotenv import load_dotenv
from openai import OpenAI, OpenAIError, omit
from openai.types.chat import (
    ChatCompletionMessage,
    ChatCompletionMessageParam,
    ChatCompletionToolParam,
)

import retrieval
import subject_data
from retrieval import Messages, ReasoningEffort, ToolHandler, review_batch_number

ENV_FILE = Path(__file__).with_name(".env")
DEFAULT_API_URL = "https://api.deepseek.com"
DEFAULT_MODEL = "deepseek-flash"
DEBUG_MODE: Literal["off", "summary", "full"] = "off"
_DEBUG_LOCK = Lock()
_PREVIEW_LENGTH = 160


def get_api_url() -> str:
    """Return the configured chat API endpoint.

    Returns:
        The configured API base URL, or the default endpoint.
    """
    return os.environ.get("LLM_BASE_URL", "").strip() or DEFAULT_API_URL


def get_model() -> str:
    """Return the configured chat model name.

    Returns:
        The configured model name, or the default model name.
    """
    model = os.environ.get("LLM_MODEL", "").strip()
    if not model and get_api_url().rstrip("/") != DEFAULT_API_URL:
        raise ValueError("Set LLM_MODEL for the configured API endpoint.")
    return model or DEFAULT_MODEL


def get_date() -> str:
    """Return the local date for the date tool.

    Returns:
        Today's local date in YYYY-MM-DD format.
    """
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


def debug_preview(value: object) -> str:
    """Return a short single-line preview for debug summaries."""
    text = " ".join(str(value).split()) if value is not None else ""
    return text if len(text) <= _PREVIEW_LENGTH else text[:_PREVIEW_LENGTH] + "…"


def summarize_response(message: ChatCompletionMessage) -> dict[str, object]:
    """Summarize a response without including provider reasoning."""
    return {
        "preview": debug_preview(message.content),
        "tool_names": [call.function.name for call in (message.tool_calls or []) if call.type == "function"],
    }


def summarize_tool_result(content: str) -> dict[str, str]:
    """Summarize a tool result for debug output."""
    return {"preview": debug_preview(content)}


def print_exchange(label: str, value: object, *, summary: Callable[[], object]) -> None:
    """Display an exchange for debugging.

    Args:
        label: Heading for the payload.
        value: Value to process.
        summary: Builds a summary only when summary mode is enabled.

    Returns:
        None. Prints the label and value to the console.
    """
    if DEBUG_MODE == "off":
        return
    if DEBUG_MODE not in {"summary", "full"}:
        raise ValueError("DEBUG_MODE must be 'off', 'summary', or 'full'.")
    payload = summary() if DEBUG_MODE == "summary" else value
    try:
        formatted = json.dumps(payload, indent=2, ensure_ascii=False, default=str)
    except (TypeError, ValueError, RecursionError):
        formatted = repr(payload)
    batch = review_batch_number.get()
    prefix = f"Batch {batch} · " if batch is not None else ""
    with _DEBUG_LOCK:
        print(f"\n--- {prefix}{label} ---\n{formatted}", file=sys.stderr, flush=True)


def execute_tool_call(call, tool_map: dict[str, Callable[..., object]]) -> tuple[str, bool]:
    """Execute a function call and serialize its result for the conversation."""
    try:
        handler = tool_map[call.function.name]
        arguments = json.loads(call.function.arguments)
        result = handler(**arguments)
        return json.dumps({"result": result}), True
    except (KeyError, TypeError, ValueError) as error:
        return json.dumps({"error": str(error)}), False


def run_turn(*, client: OpenAI, messages: Messages,
             tools: list[ChatCompletionToolParam] | None = None,
             tool_map: dict[str, Callable[..., object]] | None = None,
             reasoning_effort: ReasoningEffort = "high", stop_after_tool: bool = False) -> str:
    """Run a chat turn until the model finishes calling tools.

    Args:
        client: API client for requests.
        messages: Conversation history.
        tools: Tool schemas to expose.
        tool_map: Implementations of the exposed tools.
        reasoning_effort: Requested reasoning effort for this turn.
        stop_after_tool: Return after a successful tool submission.

    Returns:
        The assistant's final text, or an empty string after a tool submission.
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
        print_exchange(f"LLM request {round_number} · messages", messages, summary=lambda: {
            "message_count": len(messages),
            "last_role": messages[-1].get("role") if messages else None,
            "preview": debug_preview(messages[-1].get("content")) if messages else "",
        })
        response = client.chat.completions.create(
            model=get_model(),
            messages=messages,
            tools=tools,
            stream=False,
            reasoning_effort=reasoning_effort if send_reasoning else omit,
            extra_body=thinking_options,
        )
        message = response.choices[0].message
        # Preserve provider response fields, including reasoning content for tool calls.
        message_data = message.model_dump(exclude_none=True)
        print_exchange(f"LLM response {round_number}", message_data, summary=partial(summarize_response, message))
        messages.append(cast(ChatCompletionMessageParam, message_data))
        if not message.tool_calls:
            return message.content or ""

        handled = False
        for call in message.tool_calls:
            if call.type != "function":
                continue
            content, succeeded = execute_tool_call(call, tool_map)
            handled = handled or succeeded
            print_exchange(f"Tool result · {call.function.name}", json.loads(content) if DEBUG_MODE == "full" else None,
                           summary=partial(summarize_tool_result, content))
            messages.append({"role": "tool", "tool_call_id": call.id, "content": content})
        if stop_after_tool and handled:
            return message.content or ""

    raise RuntimeError("Too many tool calls.")


def get_api_key() -> str:
    """Load the API key from the environment.

    Returns:
        The API key, or an empty string if none is configured.
    """
    load_dotenv(ENV_FILE, override=False)
    key = os.environ.get("LLM_API_KEY", "").strip()
    if not key and get_api_url().rstrip("/") == DEFAULT_API_URL:
        # Support existing installations using the original key variable.
        key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
    return key


def main() -> int:
    """Run the interactive chat and return its exit code.

    Returns:
        The chat exit code, with 0 indicating success.
    """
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


def prompt_path(label: str, default: str | Path) -> str:
    """Ask for a path, using the default when the response is blank."""
    return input(f"{label} [{default}] > ").strip() or str(default)


def prompt_subject(available: dict[str, str]) -> str:
    """Ask the user to select a discovered subject."""
    if not available:
        raise ValueError("No subjects found in the syllabuses folder")
    codes = list(available)
    print("Select subject")
    for number, code in enumerate(codes, 1):
        print(f"  {number} · {available[code]} ({code})")
    while True:
        answer = input("Select subject > ").strip()
        if answer.isascii() and answer.isdigit() and 1 <= int(answer) <= len(codes):
            return codes[int(answer) - 1]
        print("Enter one of the listed subject numbers.")


def parse_number_list(value: str) -> list[int]:
    """Parse comma-separated positive integers, allowing spaces around commas."""
    parts = [part.strip() for part in value.split(",")]
    if any(not part.isascii() or not part.isdigit() or int(part) < 1 for part in parts):
        raise ValueError("Enter positive numbers separated by commas")
    return list(map(int, parts))


def prompt_numbers(*, label: str, available: set[int], example: str) -> set[int]:
    """Ask for listed numbers, selecting all when the response is blank."""
    while True:
        answer = input(f"Select {label} (e.g. {example}; Enter for all) > ").strip()
        if not answer:
            return set(available)
        try:
            numbers = set(parse_number_list(answer))
            if not numbers <= available:
                raise ValueError
            return numbers
        except ValueError:
            print(f"Enter one or more listed {label} numbers separated by commas.")


def prompt_papers(available: dict[int, str]) -> set[int]:
    """Ask the user which papers to review.

    Args:
        available: Paper numbers and their display names.

    Returns:
        The selected paper numbers.
    """
    print("Available papers")
    for number, name in sorted(available.items()):
        print(f"  {number} · {name}")
    return prompt_numbers(label="papers", available=set(available), example="1,2")


def prompt_years() -> range | None:
    """Ask for an exam year or inclusive range, with Enter selecting all years."""
    import retrieval

    while True:
        answer = input("Select years (e.g. 23-26 or 24; Enter for all) > ").strip()
        if not answer:
            return None
        try:
            return retrieval.parse_year_range(answer)
        except ValueError as error:
            print(error)


def prompt_variants(available: set[int]) -> set[int]:
    """Ask which variants of the selected papers to review."""
    print("Available variants")
    print("  " + ", ".join(str(number) for number in sorted(available)))
    return prompt_numbers(label="variants", available=available, example="1,3")


def prompt_output() -> str:
    """Choose how to display the selected questions."""
    print("Select output:\n  1. Question IDs\n  2. Generate PDF with reference index")
    while True:
        answer = input("Select output > ").strip()
        if answer in {"1", "2"}:
            return "ids" if answer == "1" else "pdf"
        print("Enter 1 or 2.")


def parse_review_arguments():
    """Define and parse the review CLI options."""
    parser = argparse.ArgumentParser(description="Find practice questions for a student's difficulties.")
    parser.add_argument("--subject", help="Subject code, e.g. 4024")
    parser.add_argument("--syllabus-version", help="Syllabus period, e.g. 2025-2027")
    parser.add_argument("--data", help="Path to the question data JSONL file")
    parser.add_argument("--syllabus", help="Path to the syllabus JSON file")
    parser.add_argument("--batch-size", type=int, default=20)
    parser.add_argument("--papers", type=parse_number_list, help="Comma-separated paper numbers to review, e.g. 1,2")
    parser.add_argument("--variants", type=parse_number_list, help="Comma-separated variants to review, e.g. 1,3")
    parser.add_argument("--include-partial", action="store_true",
                        help="Allow questions with some parts outside the selected syllabus")
    parser.add_argument("--output", choices=("ids", "pdf"), help="Output format; prompts if omitted")
    parser.add_argument("--pdf-dir", type=Path, help="Directory containing question PDFs")
    parser.add_argument("--output-path", type=Path, help="Destination PDF file")
    parser.add_argument("--overwrite", action="store_true", help="Replace an existing output PDF")
    parser.add_argument("--chat", action="store_true", help="Open the original chat")
    return parser, parser.parse_args()

def report_coverage(coverage: retrieval.CoverageSelection, syllabus: retrieval.Syllabus) -> None:
    """Report questions excluded by syllabus coverage."""
    if coverage.missing:
        print(f"Excluded {coverage.missing} question(s) without coverage for {syllabus['years']}.")
    if coverage.partial:
        print(f"Excluded {coverage.partial} partial question(s). Use --include-partial to allow them.")
    if coverage.excluded:
        print(f"Excluded {coverage.excluded} question(s) outside the selected syllabus.")
    if coverage.uncertain:
        print(f"Excluded {coverage.uncertain} question(s) with uncertain syllabus coverage.")


def display_results(pool: list[retrieval.Question], args: argparse.Namespace, code: str | None) -> bool:
    """Display selected IDs or export a worksheet."""
    output = args.output or prompt_output()
    if output == "ids":
        for question in pool:
            print(question["id"])
    else:
        pdf_dir = args.pdf_dir
        if pdf_dir is None:
            if code is None:
                raise ValueError("Use --pdf-dir for custom datasets without a subject code.")
            pdf_dir = subject_data.DATA / code / "question_pdfs"
        default_path = Path("output") / f"practice_{code or 'questions'}.pdf"
        output_path = args.output_path or (
            Path(prompt_path("Save PDF to", default_path)) if args.output is None else default_path
        )
        exported = retrieval.export_question_pdf(
            questions=pool, pdf_dir=str(pdf_dir), output_path=str(output_path), overwrite=args.overwrite
        )
        for question_id in exported.skipped:
            print(f"Skipped missing or unreadable PDF: {question_id}", file=sys.stderr)
        if exported.path:
            print(f"PDF saved to {exported.path}")
            print(f"Questions included: {len(exported.included)}; skipped: {len(exported.skipped)}")
        else:
            print("No PDFs available. No file generated.")
            return False
    return True


def retrieval_main() -> int:
    """Run the interactive batch review CLI and return its exit code.

    Returns:
        The CLI exit code, with 1 indicating an error or incomplete review.
    """
    parser, args = parse_review_arguments()
    if args.chat:
        return main()
    if not 1 <= args.batch_size <= retrieval.MAX_BATCH_SIZE:
        parser.error(f"--batch-size must be between 1 and {retrieval.MAX_BATCH_SIZE}")
    if args.syllabus and args.syllabus_version:
        parser.error("Use either --syllabus or --syllabus-version")
    try:
        # Explicit file pairs also support custom datasets outside the catalogue.
        code = args.subject
        if code is None and not (args.syllabus and args.data and not args.syllabus_version):
            code = prompt_subject(subject_data.available_subjects())
        if args.syllabus:
            syllabus_path = args.syllabus
        else:
            assert code is not None  # A subject is required when no syllabus is supplied.
            syllabus_path = subject_data.select_syllabus(code, args.syllabus_version)
        syllabus = retrieval.load_syllabus(syllabus_path)
        if args.data:
            data_path = args.data
        else:
            assert code is not None  # A subject is required when no data file is supplied.
            data_path, _ = subject_data.build_questions(code, syllabus)
        papers = (retrieval.select_papers(papers=args.papers, syllabus=syllabus)
                  if args.papers is not None else None)
        questions = retrieval.load_questions(path=data_path, syllabus=syllabus)
        if not questions:
            print("No questions found.")
            return 0
        questions = retrieval.filter_years(questions=questions, years=prompt_years())
        if not questions:
            print("No questions found for the selected years.")
            return 0
        if papers is None:
            papers = prompt_papers(syllabus["papers"])
        questions = retrieval.filter_papers(questions=questions, papers=papers, syllabus=syllabus)
        if not questions:
            print("No questions found for the selected papers.")
            return 0
        available_variants = {question["variant"] for question in questions.values()}
        variants = (retrieval.select_variants(variants=args.variants, available=available_variants)
                    if args.variants is not None else prompt_variants(available_variants))
        questions = retrieval.filter_variants(questions=questions, variants=variants)
        coverage = retrieval.filter_syllabus_coverage(questions=questions, syllabus=syllabus,
                                                      include_partial=args.include_partial)
        report_coverage(coverage, syllabus)
        if not coverage.questions:
            print("No questions eligible for the selected syllabus.")
            return 0
        student_difficulties = input("Describe what the student struggles with.\n> ").strip()
        if not student_difficulties:
            print("Enter at least one student difficulty.")
            return 1
        api_key = get_api_key()
        if not api_key:
            print("Set LLM_API_KEY in .env.", file=sys.stderr)
            return 1
        with OpenAI(api_key=api_key, base_url=get_api_url()) as client:
            result = retrieval.practice_pool(client=client, run_turn=partial(run_turn, stop_after_tool=True),
                                             questions=questions,
                                             student_difficulties=student_difficulties, batch_size=args.batch_size, papers=papers,
                                             variants=variants,
                                             syllabus=syllabus, include_partial=args.include_partial)
        pool = result.questions
        for failure in result.failures:
            print(f"Batch {failure.number} failed ({', '.join(failure.question_ids)}): {failure.error}",
                  file=sys.stderr)
        if not pool:
            print("No highly relevant questions found in successful batches." if result.failures
                  else "No highly relevant questions found.")
        if pool and not display_results(pool, args, code):
            return 1
        return 1 if result.failures else 0
    except (OSError, ValueError, RuntimeError, OpenAIError) as error:
        print(f"Review error: {error}", file=sys.stderr)
        return 1
    except (KeyboardInterrupt, EOFError):
        print()
        return 1


if __name__ == "__main__":
    raise SystemExit(retrieval_main())
