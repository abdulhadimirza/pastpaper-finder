import json
import sys

import main
import retrieval


def test_prompt_papers_retries_and_defaults(monkeypatch, capsys):
    """Check paper selection retries and the default selection.

    Args:
        monkeypatch: Replaces dependencies for the test.
        capsys: Captures terminal output.
    """
    answers = iter(["3", "bad", "1, 2 2", ""])
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    available = retrieval.load_taxonomy()["papers"]
    assert main.prompt_papers(available) == {1, 2}
    assert main.prompt_papers(available) == {1, 2}
    assert capsys.readouterr().out.count("Enter one or more") == 2


def test_cli_filters_before_api_or_embedding(tmp_path, monkeypatch, capsys):
    """Check paper filtering precedes API and embedding work.

    Args:
        tmp_path: Temporary test directory.
        monkeypatch: Replaces dependencies for the test.
        capsys: Captures terminal output.
    """
    path = tmp_path / "questions.jsonl"
    question = {"id": "one", "year": 2025, "paper": 1, "question_number": 1,
                "question_text": "Solve x = 1.", "topics": ["2"], "subtopics": ["2.5"],
                "topic_names": ["Algebra and graphs"], "subtopic_names": ["Equations"],
                "skills": ["equations"], "solution_steps": ["Read x."]}
    path.write_text(json.dumps(question), encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["main.py", "--data", str(path), "--papers", "2"])
    assert main.retrieval_main() == 0
    assert "No questions found for the selected papers" in capsys.readouterr().out
    monkeypatch.setattr(sys, "argv", ["main.py", "--data", str(path), "--papers", "3"])
    assert main.retrieval_main() == 1
    assert "valid papers" in capsys.readouterr().err
