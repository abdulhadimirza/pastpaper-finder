import json
import sys

import pytest

import main
import retrieval


def test_prompt_papers_retries_and_defaults(monkeypatch, capsys):
    """Check paper selection retries and the default selection.

    Args:
        monkeypatch: Replaces dependencies for the test.
        capsys: Captures terminal output.

    Returns:
        None. Verifies the expected behavior.
    """
    answers = iter(["3", "1 2", "1, 2,2", ""])
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    available = retrieval.load_syllabus()["papers"]
    assert main.prompt_papers(available) == {1, 2}
    assert main.prompt_papers(available) == {1, 2}
    assert capsys.readouterr().out.count("Enter one or more") == 2


def test_cli_filters_before_api_or_embedding(tmp_path, monkeypatch, capsys):
    """Check paper filtering precedes API and embedding work.

    Args:
        tmp_path: Temporary test directory.
        monkeypatch: Replaces dependencies for the test.
        capsys: Captures terminal output.

    Returns:
        None. Verifies the expected behavior.
    """
    path = tmp_path / "questions.jsonl"
    question = {"id": "one", "year": 2025, "paper": 1, "variant": 1, "question_number": 1,
                "question_text": "Solve x = 1.",
                "skills": ["equations"], "solution_steps": ["Read x."]}
    path.write_text(json.dumps(question), encoding="utf-8")
    monkeypatch.setattr(main, "prompt_years", lambda: None)
    monkeypatch.setattr(sys, "argv", ["main.py", "--syllabus", str(retrieval.DEFAULT_SYLLABUS_PATH), "--data", str(path), "--papers", "2"])
    assert main.retrieval_main() == 0
    assert "No questions found for the selected papers" in capsys.readouterr().out
    monkeypatch.setattr(sys, "argv", ["main.py", "--syllabus", str(retrieval.DEFAULT_SYLLABUS_PATH), "--data", str(path), "--papers", "3"])
    assert main.retrieval_main() == 1
    assert "valid papers" in capsys.readouterr().err


@pytest.mark.parametrize("size", ["0", "21"])
def test_cli_rejects_invalid_batch_size(monkeypatch, size):
    """Cli rejects invalid batch size.

    Returns:
        None. Verifies the expected behavior.
    """
    monkeypatch.setattr(sys, "argv", ["main.py", "--batch-size", size])
    with pytest.raises(SystemExit) as error:
        main.retrieval_main()
    assert error.value.code == 2


def test_cli_prints_partial_results(tmp_path, monkeypatch, capsys):
    """Cli prints partial results.

    Returns:
        None. Verifies the expected behavior.
    """
    question = {"id": "one", "year": 2025, "paper": 1, "variant": 1, "question_number": 1,
                "question_text": "Solve x = 1.",
                "skills": ["equations"], "solution_steps": ["Read x."],
                "syllabus_coverage": {"2025-2027": {"status": "included"}}}
    path = tmp_path / "questions.jsonl"
    path.write_text(json.dumps(question), encoding="utf-8")

    class Client:
        def __init__(self, **kwargs):
            """Initialize the test client.

            Returns:
                None. Initializes the test client.
            """

        def __enter__(self):
            """Enter the test client context.

            Returns:
                The test client.
            """
            return self

        def __exit__(self, *args):
            """Exit the test client context.

            Returns:
                None. Allows exceptions to propagate.
            """

    def review(**kwargs):
        """Simulate a batch review for the test.

        Returns:
            A practice result containing matches and a failed batch.
        """
        return retrieval.PracticeResult([question], [retrieval.BatchFailure(2, ["two"], "unavailable")])

    monkeypatch.setattr(main, "OpenAI", Client)
    monkeypatch.setattr(main, "get_api_key", lambda: "test")
    monkeypatch.setattr(retrieval, "practice_pool", review)
    def respond(prompt):
        if prompt.startswith("Select years"):
            return ""
        assert prompt == "Describe what the student struggles with.\n> "
        return "equations"

    monkeypatch.setattr("builtins.input", respond)
    monkeypatch.setattr(sys, "argv", ["main.py", "--syllabus", str(retrieval.DEFAULT_SYLLABUS_PATH), "--data", str(path), "--papers", "1", "--variants", "1", "--output", "ids"])
    assert main.retrieval_main() == 1
    output = capsys.readouterr()
    assert question["id"] in output.out
    assert "Batch 2 failed (two): unavailable" in output.err
