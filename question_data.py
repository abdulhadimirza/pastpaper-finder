"""Question and syllabus schemas, validation and selection."""

import json
import re
from collections.abc import Iterable
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal, NotRequired, TypedDict

DEFAULT_SYLLABUS_PATH = Path(__file__).parent / "syllabuses" / "4024" / "2025-2027.json"

class Coverage(TypedDict):
    status: Literal["included", "partial", "excluded", "uncertain"]
    reason: NotRequired[str]


class Question(TypedDict):
    id: str  # Unique identifier used to retrieve and review this question.
    year: str | int  # Year the past paper was examined.
    paper: int  # Syllabus paper number, used to filter questions.
    variant: int  # Paper variant number, used to filter questions.
    question_number: str | int  # Question number as shown on the paper.
    question_text: str  # Full question prompt, including any diagram description.
    skills: NotRequired[list[str]]  # Specific skills needed to solve the question.
    solution_steps: NotRequired[list[str]]  # Ordered steps for solving the question.
    syllabus_coverage: NotRequired[dict[str, Coverage]] # Syllabus coverage for this question for the selected syllabus (if present)


type Questions = dict[str, Question]

class PaperOptions(TypedDict, total=False):
    topic_numbers: list[int]
    skills: bool
    solution_steps: bool


class Syllabus(TypedDict):
    syllabus: str
    years: str
    papers: dict[int, str]
    topics: list[str]
    paper_options: NotRequired[dict[int, PaperOptions]]


@lru_cache
def load_syllabus(path: str | Path = DEFAULT_SYLLABUS_PATH) -> Syllabus:
    """Load and cache the subject, papers and numbered topics from a syllabus."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    for field in ("syllabus", "years"):
        if not isinstance(data.get(field), str) or not data[field].strip():
            raise ValueError(f"Syllabus {field} must be a nonempty string")
    topics = data.get("topics")
    if not isinstance(topics, list) or not topics or not all(
        isinstance(topic, str) and topic.strip() for topic in topics
    ):
        raise ValueError("Syllabus topics must be a nonempty list of strings")
    papers: dict[int, str] = {}
    for paper in data["papers"]:
        number, name = paper["number"], paper["name"]
        if type(number) is not int or number < 1 or number in papers or not isinstance(name, str) or not name.strip():
            raise ValueError(f"Invalid paper definition {paper}")
        papers[number] = name
    if not papers:
        raise ValueError("Syllabus must define at least one paper")
    options: dict[int, PaperOptions] = {}
    for paper in data["papers"]:
        paper_options: PaperOptions = {}
        for field in ("skills", "solution_steps"):
            if field in paper:
                if type(paper[field]) is not bool:
                    raise ValueError(f"{field} must be a boolean")
                if field == "skills":
                    paper_options["skills"] = paper[field]
                else:
                    paper_options["solution_steps"] = paper[field]
        if "topic_numbers" in paper:
            numbers = paper["topic_numbers"]
            available = {int(m[1]) for topic in topics if (m := re.match(r"^(\d+)(?:\.|\s|$)", topic))}
            if (not isinstance(numbers, list) or not numbers
                    or any(type(number) is not int or number not in available for number in numbers)
                    or len(set(numbers)) != len(numbers)):
                raise ValueError("topic_numbers must contain unique existing topic numbers")
            paper_options["topic_numbers"] = numbers
        if paper_options:
            options[paper["number"]] = paper_options
    result: Syllabus = {"syllabus": data["syllabus"], "years": data["years"],
                        "papers": papers, "topics": topics}
    if options:
        result["paper_options"] = options
    return result

def validate_coverage(question: dict[str, Any]) -> None:
    """Validate optional coverage entries."""
    if "syllabus_coverage" in question:
        coverage = question["syllabus_coverage"]
        if not isinstance(coverage, dict):
            raise ValueError("syllabus_coverage must be an object")
        for period, entry in coverage.items():
            if not isinstance(period, str) or not period.strip() or not isinstance(entry, dict):
                raise ValueError("syllabus_coverage must map periods to objects")
            if entry.get("status") not in ("included", "partial", "excluded", "uncertain"):
                raise ValueError(f"syllabus_coverage {period}: invalid status")
            if "reason" in entry and (not isinstance(entry["reason"], str) or not entry["reason"].strip()):
                raise ValueError(f"syllabus_coverage {period}: reason must be a nonempty string")
            if entry["status"] != "included" and "reason" not in entry:
                raise ValueError(f"syllabus_coverage {period}: reason is required for {entry['status']}")


def validate_question(question: dict[str, Any], syllabus: Syllabus) -> None:
    """Validate question fields against the syllabus."""
    for field in ("id", "question_text"):
        if not isinstance(question[field], str) or not question[field].strip():
            raise ValueError(f"{field} must be a nonempty string")
    for field in ("year", "question_number"):
        if not isinstance(question[field], (str, int)):
            raise TypeError(f"{field} must be a string or number")
    if type(question["paper"]) is not int or question["paper"] not in syllabus["papers"]:
        raise ValueError("paper must be an integer listed in the syllabus")
    if type(question["variant"]) is not int or question["variant"] < 1:
        raise ValueError("variant must be a positive integer")
    options = syllabus.get("paper_options", {}).get(question["paper"], {})
    for field in ("skills", "solution_steps"):
        if not options.get(field, True):
            if field in question:
                raise ValueError(f"{field} must be omitted for this paper")
            continue
        if not isinstance(question[field], list) or not question[field] or not all(
            isinstance(item, str) and item.strip() for item in question[field]
        ):
            raise ValueError(f"{field} must be a nonempty list of strings")
    validate_coverage(question)


def load_questions(*, path: str | Path, syllabus: Syllabus | None = None) -> Questions:
    """Read and validate questions from a JSONL file.

    Args:
        path: Path to the question file.
        syllabus: Syllabus paper definitions, or the default maths syllabus.

    Returns:
        Validated questions indexed by ID in file order.
    """
    questions: Questions = {}
    syllabus = load_syllabus() if syllabus is None else syllabus
    with Path(path).open(encoding="utf-8") as source:
        for line_number, line in enumerate(source, 1):
            if not line.strip():
                continue
            try:
                question = json.loads(line)
                validate_question(question, syllabus)
                if question["id"] in questions:
                    raise ValueError(f"duplicate ID {question['id']}")
                questions[question["id"]] = question
            except (KeyError, TypeError, ValueError) as error:
                raise ValueError(f"{path}, line {line_number}: {error}") from error
    return questions


def _year_number(value: str | int) -> int:
    """Normalize a two or four digit exam year to a full year."""
    if type(value) not in (str, int):
        raise ValueError("Year must contain two or four digits.")
    digits = str(value).strip()
    if not re.fullmatch(r"[0-9]{2}|[0-9]{4}", digits):
        raise ValueError("Year must contain two or four digits.")
    year = int(digits) + (2000 if len(digits) == 2 else 0)
    if not 1900 <= year <= 2099:
        raise ValueError("Year must be between 1900 and 2099.")
    return year


def parse_year_range(value: str) -> range:
    """Parse a single year or an inclusive range, such as 24 or 23-26."""
    parts = value.strip().split("-")
    if len(parts) not in (1, 2):
        raise ValueError("Enter a year or range such as 24 or 23-26.")
    start, end = _year_number(parts[0]), _year_number(parts[-1])
    if start > end or end - start >= 100:
        raise ValueError("Enter an ascending year range shorter than 100 years.")
    return range(start, end + 1)


def filter_years(*, questions: Questions, years: range | None) -> Questions:
    """Keep questions in the selected years, preserving their order."""
    if years is None:
        return questions
    return {question_id: question for question_id, question in questions.items()
            if _year_number(question["year"]) in years}


def select_papers(*, papers: Iterable[int], syllabus: Syllabus) -> set[int]:
    """Validate a nonempty paper selection against the syllabus.

    Args:
        papers: Requested paper numbers.
        syllabus: Valid syllabus paper numbers and names.

    Returns:
        The validated set of paper numbers.
    """
    values = list(papers)
    if not values or any(type(number) is not int or number not in syllabus["papers"] for number in values):
        available = ", ".join(str(number) for number in sorted(syllabus["papers"]))
        raise ValueError(f"Select one or more valid papers ({available})")
    return set(values)


def filter_papers(*, questions: Questions, papers: Iterable[int], syllabus: Syllabus | None = None) -> Questions:
    """Keep questions from the selected papers.

    Args:
        questions: Questions indexed by ID.
        papers: Requested paper numbers.
        syllabus: Syllabus paper definitions, or the default maths syllabus.

    Returns:
        Questions from the selected papers, indexed by ID.
    """
    selected = select_papers(papers=papers, syllabus=load_syllabus() if syllabus is None else syllabus)
    return {question_id: question for question_id, question in questions.items() if question["paper"] in selected}


def select_variants(*, variants: Iterable[int], available: Iterable[int]) -> set[int]:
    """Validate variant numbers against the available questions."""
    values = list(variants)
    valid = set(available)
    if not values or any(type(number) is not int or number not in valid for number in values):
        choices = ", ".join(str(number) for number in sorted(valid))
        raise ValueError(f"Select one or more valid variants ({choices})")
    return set(values)


def filter_variants(*, questions: Questions, variants: Iterable[int]) -> Questions:
    """Keep questions from the selected variants."""
    selected = select_variants(variants=variants, available=(question["variant"] for question in questions.values()))
    return {question_id: question for question_id, question in questions.items() if question["variant"] in selected}


@dataclass
class CoverageSelection:
    questions: Questions
    missing: int = 0
    partial: int = 0
    excluded: int = 0
    uncertain: int = 0


def filter_syllabus_coverage(*, questions: Questions, syllabus: Syllabus,
                             include_partial: bool = False) -> CoverageSelection:
    """Select questions covered by the chosen syllabus period and count omissions."""
    result = CoverageSelection(questions={})
    for question_id, question in questions.items():
        entry = question.get("syllabus_coverage", {}).get(syllabus["years"])
        if entry is None:
            result.missing += 1
        elif entry["status"] not in ("included", "partial", "excluded", "uncertain"):
            raise ValueError(f"Invalid syllabus coverage status for question {question_id}")
        elif entry["status"] == "uncertain":
            result.uncertain += 1
        elif entry["status"] == "excluded":
            result.excluded += 1
        elif entry["status"] == "partial" and not include_partial:
            result.partial += 1
        else:
            result.questions[question_id] = question
    return result
