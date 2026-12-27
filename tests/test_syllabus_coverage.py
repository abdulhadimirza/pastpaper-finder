import json
import sys
from contextlib import nullcontext

import pytest

import main
import retrieval


def make_question(qid, coverage=None):
    question = {"id": qid, "year": 2024, "paper": 1, "variant": 1, "question_number": 1,
                "question_text": "Solve x = 1.", "skills": ["equations"],
                "solution_steps": ["Read x."]}
    if coverage is not None:
        question["syllabus_coverage"] = coverage
    return question


def test_filter_coverage_by_selected_period_and_option():
    questions = {
        "a": make_question("a", {"2025-2027": {"status": "included"}, "2028-2030": {"status": "excluded"}}),
        "b": make_question("b", {"2025-2027": {"status": "partial", "reason": "Part (b) uses matrices."}}),
        "c": make_question("c", {"2028-2030": {"status": "included"}}),
        "d": make_question("d"),
        "e": make_question("e", {"2025-2027": {"status": "excluded"}}),
        "f": make_question("f", {"2025-2027": {"status": "uncertain", "reason": "Scope is unclear."}}),
    }
    syllabus = retrieval.load_syllabus()
    selection = retrieval.filter_syllabus_coverage(questions=questions, syllabus=syllabus)
    assert list(selection.questions) == ["a"]
    assert (selection.partial, selection.missing, selection.excluded) == (1, 2, 1)
    assert selection.uncertain == 1
    selection = retrieval.filter_syllabus_coverage(questions=questions, syllabus=syllabus, include_partial=True)
    assert list(selection.questions) == ["a", "b"]
    assert (selection.partial, selection.missing, selection.excluded) == (0, 2, 1)
    assert selection.uncertain == 1
    assert len(questions) == 6


@pytest.mark.parametrize("coverage", [
    None, [], {"": {"status": "included"}}, {"2025-2027": "included"},
    {"2025-2027": {"status": "unknown"}}, {"2025-2027": {"status": "partial", "reason": 5}},
    {"2025-2027": {"status": "uncertain"}}, {"2025-2027": {"status": "excluded", "reason": " "}},
])
def test_invalid_coverage_reports_line(tmp_path, coverage):
    question = make_question("a")
    question["syllabus_coverage"] = coverage
    path = tmp_path / "questions.jsonl"
    path.write_text("\n" + json.dumps(question), encoding="utf-8")
    with pytest.raises(ValueError, match=r"line 2: .*syllabus_coverage"):
        retrieval.load_questions(path=path)


def test_pool_filters_before_review_and_reports_counts(monkeypatch):
    questions = {
        "a": make_question("a", {"2025-2027": {"status": "included"}}),
        "b": make_question("b", {"2025-2027": {"status": "partial", "reason": "Part (b) is outside."}}),
        "c": make_question("c"),
        "d": make_question("d", {"2025-2027": {"status": "uncertain", "reason": "Scope is unclear."}}),
    }
    seen = []

    def review(**kwargs):
        ids = [q["id"] for q in kwargs["batch"]]
        seen.extend(ids)
        return ids

    monkeypatch.setattr(retrieval, "review_batch", review)
    args = {"client": None, "run_turn": None, "questions": questions, "student_difficulties": "equations",
            "batch_size": 20, "papers": [1]}
    result = retrieval.practice_pool(**args)
    assert seen == ["a"]
    assert (result.excluded_partial, result.missing_coverage) == (1, 1)
    assert result.uncertain_coverage == 1
    seen.clear()
    result = retrieval.practice_pool(**args, include_partial=True)
    assert seen == ["a", "b"]
    assert [q["id"] for q in result.questions] == ["a", "b"]
    assert (result.excluded_partial, result.missing_coverage) == (0, 1)
    assert result.uncertain_coverage == 1


def test_uncertain_is_valid_but_cli_excludes_it(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(main, "prompt_years", lambda: None)
    question = make_question("a", {"2025-2027": {"status": "uncertain", "reason": "Scope is unclear."}})
    path = tmp_path / "questions.jsonl"
    path.write_text(json.dumps(question), encoding="utf-8")
    assert retrieval.load_questions(path=path)["a"] == question
    monkeypatch.setattr(sys, "argv", ["main.py", "--syllabus", str(retrieval.DEFAULT_SYLLABUS_PATH),
                                     "--data", str(path), "--papers", "1", "--variants", "1", "--include-partial"])
    monkeypatch.setattr(main, "get_api_key", lambda: pytest.fail("No API key needed"))
    assert main.retrieval_main() == 0
    assert "Excluded 1 question(s) with uncertain syllabus coverage" in capsys.readouterr().out


def test_partial_reason_sent_to_model():
    question = make_question("b", {"2025-2027": {"status": "partial", "reason": "Part (b) is outside."}})
    calls = []

    def runner(**kwargs):
        calls.append(kwargs)
        kwargs["tool_map"]["submit_relevant_ids"](accepted_ids=["b"])
        return ""

    assert retrieval.review_batch(client=None, run_turn=runner, student_difficulties="equations",
                                  batch=[question], syllabus=retrieval.load_syllabus()) == ["b"]
    payload = json.loads(calls[0]["messages"][1]["content"])
    assert payload["questions"][0]["syllabus_coverage"]["reason"] == "Part (b) is outside."


def test_cli_skips_api_when_coverage_missing(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(main, "prompt_years", lambda: None)
    path = tmp_path / "questions.jsonl"
    path.write_text(json.dumps(make_question("a")), encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["main.py", "--syllabus", str(retrieval.DEFAULT_SYLLABUS_PATH),
                                     "--data", str(path), "--papers", "1", "--variants", "1", "--include-partial"])
    monkeypatch.setattr(main, "get_api_key", lambda: pytest.fail("No API key needed"))
    assert main.retrieval_main() == 0
    assert "Excluded 1 question(s) without coverage" in capsys.readouterr().out


@pytest.mark.parametrize("include_partial", [False, True])
def test_cli_partial_option_and_reason(tmp_path, monkeypatch, capsys, include_partial):
    questions = [
        make_question("a", {"2025-2027": {"status": "included"}}),
        make_question("b", {"2025-2027": {"status": "partial", "reason": "Part (b) uses matrices."}}),
    ]
    path = tmp_path / "questions.jsonl"
    path.write_text("\n".join(map(json.dumps, questions)), encoding="utf-8")
    argv = ["main.py", "--syllabus", str(retrieval.DEFAULT_SYLLABUS_PATH), "--data", str(path), "--papers", "1", "--variants", "1", "--output", "ids"]
    if include_partial:
        argv.append("--include-partial")

    def review(**kwargs):
        assert kwargs["include_partial"] is include_partial
        selection = retrieval.filter_syllabus_coverage(questions=kwargs["questions"], syllabus=kwargs["syllabus"],
                                                       include_partial=kwargs["include_partial"])
        return retrieval.PracticeResult(list(selection.questions.values()), [])

    monkeypatch.setattr(sys, "argv", argv)
    monkeypatch.setattr(main, "get_api_key", lambda: "test")
    monkeypatch.setattr(main, "OpenAI", lambda **kwargs: nullcontext(None))
    monkeypatch.setattr(retrieval, "practice_pool", review)
    monkeypatch.setattr("builtins.input", lambda prompt: "" if prompt.startswith("Select years") else "equations")
    assert main.retrieval_main() == 0
    output = capsys.readouterr().out
    if include_partial:
        assert "b" in output.splitlines()
    else:
        assert "Excluded 1 partial question(s)" in output
        assert "b" not in output.splitlines()
