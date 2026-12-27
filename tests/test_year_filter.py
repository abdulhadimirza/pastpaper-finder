import json
import sys
from contextlib import nullcontext

import pytest

import main
import retrieval


@pytest.mark.parametrize(("value", "expected"), [
    ("23-26", range(2023, 2027)),
    (" 2023 - 2026 ", range(2023, 2027)),
    ("24", range(2024, 2025)),
    ("2024", range(2024, 2025)),
])
def test_parse_year_range(value, expected):
    assert retrieval.parse_year_range(value) == expected


@pytest.mark.parametrize("value", ["", "26-23", "2024-", "23-26-27", "abc", "2", "2100", "1900-2000"])
def test_invalid_year_range(value):
    with pytest.raises(ValueError):
        retrieval.parse_year_range(value)


def test_prompt_years_retries_and_defaults(monkeypatch, capsys):
    answers = iter(["26-23", "bad", "23-26", "", "24"])
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    assert main.prompt_years() == range(2023, 2027)
    assert main.prompt_years() is None
    assert main.prompt_years() == range(2024, 2025)
    assert len(capsys.readouterr().out.splitlines()) == 2


@pytest.mark.parametrize(("answer", "expected"), [
    ("", ["a", "b", "c", "d"]),
    ("23-25", ["b", "c", "d"]),
    ("24", ["c"]),
    ("26", []),
])
def test_cli_filters_before_review(tmp_path, monkeypatch, capsys, answer, expected):
    questions = [
        {"id": qid, "year": year, "paper": 1, "variant": 1, "question_number": 1,
         "question_text": "Solve x.", "skills": ["algebra"], "solution_steps": ["Solve."],
         "syllabus_coverage": {"2025-2027": {"status": "included"}}}
        for qid, year in [("a", 2022), ("b", "2023"), ("c", 2024), ("d", "25")]
    ]
    path = tmp_path / "questions.jsonl"
    path.write_text("\n".join(map(json.dumps, questions)), encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["main.py", "--syllabus", str(retrieval.DEFAULT_SYLLABUS_PATH),
                                     "--data", str(path), "--papers", "1", "--variants", "1", "--output", "ids"])
    monkeypatch.setattr("builtins.input", lambda prompt: answer if prompt.startswith("Select years") else "algebra")
    monkeypatch.setattr(main, "get_api_key", lambda: "test")
    monkeypatch.setattr(main, "OpenAI", lambda **kwargs: nullcontext(None))
    seen = []

    def review(**kwargs):
        seen.extend(kwargs["questions"])
        return retrieval.PracticeResult(list(kwargs["questions"].values()), [])

    monkeypatch.setattr(retrieval, "practice_pool", review)
    assert main.retrieval_main() == 0
    assert seen == expected
    if not expected:
        assert "No questions found for the selected years" in capsys.readouterr().out
