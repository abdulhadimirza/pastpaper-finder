import json
from threading import Barrier

import pytest

import retrieval


@pytest.fixture
def question_file(tmp_path):
    """Create a JSONL file of sample questions.

    Args:
        tmp_path: Temporary test directory.

    Returns:
        The path to the sample JSONL file.
    """
    records = [
        {"id": "example-1", "year": 2024, "paper": 1, "question_number": 1,
         "question_text": "Solve 3x + 7 = 22.", "topics": ["2"], "subtopics": ["2.5"],
         "topic_names": ["Algebra and graphs"], "subtopic_names": ["Equations"],
         "skills": ["linear equations"], "solution_steps": ["Subtract 7.", "Divide by 3."]},
        {"id": "example-2", "year": 2024, "paper": 2, "question_number": 2,
         "question_text": "Find angle ABC in an isosceles triangle.",
         "topics": ["4"], "subtopics": ["4.6"], "topic_names": ["Geometry"],
         "subtopic_names": ["Angles"], "skills": ["isosceles triangles"],
         "solution_steps": ["Find the equal base angles."]},
    ]
    path = tmp_path / "questions.jsonl"
    path.write_text("\n".join(json.dumps(record) for record in records), encoding="utf-8")
    return path


def test_taxonomy_and_multi_topic_labels(tmp_path):
    """Check taxonomy and multi-topic labels survive loading.

    Args:
        tmp_path: Temporary test directory.

    Returns:
        None. Verifies the expected behavior.
    """
    taxonomy = retrieval.load_taxonomy()
    assert len(taxonomy["topics"]) == 9
    assert len(taxonomy["subtopics"]) == 68
    assert taxonomy["subtopics"]["1.10"] == ("1", "Limits of accuracy")
    question = {
        "id": "multi", "year": 2026, "paper": 1, "question_number": 3,
        "question_text": "Find the shaded area.",
        "topics": ["4", "5"], "subtopics": ["4.4", "4.7", "5.5"],
        "topic_names": ["Geometry", "Mensuration"],
        "subtopic_names": ["Similarity", "Circle theorems I", "Compound shapes and parts of shapes"],
        "skills": ["similar triangles"], "solution_steps": ["Find the area."],
    }
    path = tmp_path / "questions.jsonl"
    path.write_text(json.dumps(question) + "\n", encoding="utf-8")
    assert retrieval.load_questions(path=path)["multi"] == question


@pytest.mark.parametrize(("field", "value", "error"), [
    ("topics", ["99"], "Unknown topic"),
    ("subtopics", ["2.99"], "Unknown subtopic"),
    ("topics", ["4"], "parents"),
    ("topic_names", ["Geometry"], "topic_names must match"),
    ("subtopic_names", ["Inequalities"], "subtopic_names must match"),
    ("subtopics", ["2.5", "2.5"], "duplicates"),
    ("topics", [2], "nonempty list of strings"),
])
def test_invalid_labels_report_line(tmp_path, question_file, field, value, error):
    """Check invalid labels report the source line.

    Args:
        tmp_path: Temporary test directory.
        question_file: Sample question file.
        field: Label field to change.
        value: Value to process.
        error: Expected error text.

    Returns:
        None. Verifies the expected behavior.
    """
    question = retrieval.load_questions(path=question_file)["example-1"]
    question[field] = value
    path = tmp_path / "invalid.jsonl"
    path.write_text("\n" + json.dumps(question), encoding="utf-8")
    with pytest.raises(ValueError, match=rf"line 2: .*{error}"):
        retrieval.load_questions(path=path)


@pytest.mark.parametrize("paper", [None, 0, 3, "1", True, 1.0])
def test_invalid_paper_reports_line(tmp_path, question_file, paper):
    """Check invalid paper values report the source line.

    Args:
        tmp_path: Temporary test directory.
        question_file: Sample question file.
        paper: Invalid paper value.

    Returns:
        None. Verifies the expected behavior.
    """
    question = retrieval.load_questions(path=question_file)["example-1"]
    if paper is None:
        del question["paper"]
    else:
        question["paper"] = paper
    path = tmp_path / "invalid.jsonl"
    path.write_text("\n" + json.dumps(question), encoding="utf-8")
    with pytest.raises(ValueError, match=r"line 2: .*paper"):
        retrieval.load_questions(path=path)


def test_direct_review_runs_all_batches_in_parallel(monkeypatch):
    """Direct review runs all batches in parallel.

    Returns:
        None. Verifies the expected behavior.
    """
    questions = {str(i): {"id": str(i), "paper": 1} for i in range(45)}
    questions["other"] = {"id": "other", "paper": 2}
    barrier = Barrier(3, timeout=5)
    batches = []

    def review(**kwargs):
        """Simulate a batch review for the test.

        Returns:
            The practice result or accepted IDs for the simulated review, as applicable.
        """
        ids = [q["id"] for q in kwargs["batch"]]
        batches.append(ids)
        barrier.wait()
        return list(reversed(ids))

    monkeypatch.setattr(retrieval, "review_batch", review)
    result = retrieval.practice_pool(client=None, run_turn=None, questions=questions,
                                     weaknesses="equations", batch_size=20, papers=[1])
    assert sorted(map(len, batches)) == [5, 20, 20]
    assert [q["id"] for q in result.questions] == [str(i) for i in range(45)]
    assert result.failures == []


def test_direct_review_returns_partial_results(monkeypatch):
    """Direct review returns partial results.

    Returns:
        None. Verifies the expected behavior.
    """
    questions = {str(i): {"id": str(i), "paper": 1} for i in range(5)}

    def review(**kwargs):
        """Simulate a batch review for the test.

        Returns:
            The practice result or accepted IDs for the simulated review, as applicable.
        """
        ids = [q["id"] for q in kwargs["batch"]]
        if ids[0] == "2":
            raise RuntimeError("service unavailable")
        return ids

    monkeypatch.setattr(retrieval, "review_batch", review)
    result = retrieval.practice_pool(client=None, run_turn=None, questions=questions,
                                     weaknesses="equations", batch_size=2, papers=[1])
    assert [q["id"] for q in result.questions] == ["0", "1", "4"]
    assert result.failures == [retrieval.BatchFailure(2, ["2", "3"], "RuntimeError: service unavailable")]


@pytest.mark.parametrize("batch_size", [0, -1, 21, True, 1.5])
def test_batch_size_is_limited(batch_size):
    """Batch size is limited.

    Returns:
        None. Verifies the expected behavior.
    """
    with pytest.raises(ValueError, match="batch_size"):
        retrieval.practice_pool(client=None, run_turn=None, questions={}, weaknesses="test",
                                batch_size=batch_size, papers=[1])


def test_empty_selection_does_not_review(monkeypatch):
    """Empty selection does not review.

    Returns:
        None. Verifies the expected behavior.
    """
    def unexpected_review(**kwargs):
        """Fail if an empty selection triggers a review.

        Returns:
            Never returns normally. Fails the test if called.
        """
        pytest.fail("No batch should be submitted")

    monkeypatch.setattr(retrieval, "review_batch", unexpected_review)
    result = retrieval.practice_pool(client=None, run_turn=None, questions={}, weaknesses="test",
                                     batch_size=20, papers=[1])
    assert result == retrieval.PracticeResult([], [])
