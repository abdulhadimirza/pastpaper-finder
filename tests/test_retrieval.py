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
        {"id": "example-1", "year": 2024, "paper": 1, "variant": 1, "question_number": 1,
         "question_text": "Solve 3x + 7 = 22.",
         "skills": ["linear equations"], "solution_steps": ["Subtract 7.", "Divide by 3."]},
        {"id": "example-2", "year": 2024, "paper": 2, "variant": 2, "question_number": 2,
         "question_text": "Find angle ABC in an isosceles triangle.",
         "skills": ["isosceles triangles"],
         "solution_steps": ["Find the equal base angles."]},
    ]
    path = tmp_path / "questions.jsonl"
    path.write_text("\n".join(json.dumps(record) for record in records), encoding="utf-8")
    return path


def test_load_syllabus_and_questions(tmp_path, question_file):
    """Load a subject with numbered topics and paper definitions."""
    path = tmp_path / "syllabus.json"
    path.write_text(json.dumps({"syllabus": "Example Physics", "years": "2025-2027",
                                "topics": ["1 Forces", "1.1 Motion"],
                                "papers": [{"number": 1, "name": "Paper 1"},
                                           {"number": 2, "name": "Paper 2"}]}), encoding="utf-8")
    syllabus = retrieval.load_syllabus(path)
    assert syllabus == {"syllabus": "Example Physics", "years": "2025-2027",
                        "topics": ["1 Forces", "1.1 Motion"], "papers": {1: "Paper 1", 2: "Paper 2"}}
    questions = retrieval.load_questions(path=question_file, syllabus=syllabus)
    assert list(questions) == ["example-1", "example-2"]
    assert not {"topics", "subtopics", "topic_names", "subtopic_names"} & questions["example-1"].keys()


@pytest.mark.parametrize("topics", [None, [], "1 Forces", [""], [1]])
def test_invalid_syllabus_topics(tmp_path, topics):
    path = tmp_path / "syllabus.json"
    path.write_text(json.dumps({"syllabus": "Physics", "years": "2025-2027",
                                "papers": [{"number": 1, "name": "Multiple choice"}],
                                "topics": topics}), encoding="utf-8")
    with pytest.raises(ValueError, match="topics"):
        retrieval.load_syllabus(path)


@pytest.mark.parametrize(("field", "value"), [
    ("id", ""), ("question_text", " "), ("year", []), ("question_number", []),
    ("skills", []), ("skills", [1]), ("solution_steps", [" "]),
])
def test_invalid_question_fields_report_line(tmp_path, question_file, field, value):
    question = retrieval.load_questions(path=question_file)["example-1"]
    question[field] = value
    path = tmp_path / "invalid.jsonl"
    path.write_text("\n" + json.dumps(question), encoding="utf-8")
    with pytest.raises(ValueError, match=rf"line 2: .*{field}"):
        retrieval.load_questions(path=path)


def test_duplicate_ids_and_extra_fields(tmp_path, question_file):
    question = retrieval.load_questions(path=question_file)["example-1"]
    question["extra"] = {"source": "legacy"}
    path = tmp_path / "extra.jsonl"
    path.write_text(json.dumps(question), encoding="utf-8")
    assert retrieval.load_questions(path=path)["example-1"] == question
    path.write_text((json.dumps(question) + "\n") * 2, encoding="utf-8")
    with pytest.raises(ValueError, match=r"line 2: .*duplicate ID"):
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
    questions = {str(i): {"id": str(i), "paper": 1,
                          "syllabus_coverage": {"2025-2027": {"status": "included"}}} for i in range(45)}
    questions["other"] = {"id": "other", "paper": 2}
    barrier = Barrier(3, timeout=5)
    batches = []

    def review(**kwargs):
        """Simulate a batch review for the test.

        Returns:
            The practice result or accepted IDs for the simulated review, as applicable.
        """
        ids = [q["id"] for q in kwargs["batch"]]
        assert kwargs["syllabus"]["topics"] == retrieval.load_syllabus()["topics"]
        batches.append(ids)
        barrier.wait()
        return list(reversed(ids))

    monkeypatch.setattr(retrieval, "review_batch", review)
    result = retrieval.practice_pool(client=None, run_turn=None, questions=questions,
                                     student_difficulties="equations", batch_size=20, papers=[1])
    assert sorted(map(len, batches)) == [5, 20, 20]
    assert [q["id"] for q in result.questions] == [str(i) for i in range(45)]
    assert result.failures == []


def test_direct_review_returns_partial_results(monkeypatch):
    """Direct review returns partial results.

    Returns:
        None. Verifies the expected behavior.
    """
    questions = {str(i): {"id": str(i), "paper": 1,
                          "syllabus_coverage": {"2025-2027": {"status": "included"}}} for i in range(5)}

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
                                     student_difficulties="equations", batch_size=2, papers=[1])
    assert [q["id"] for q in result.questions] == ["0", "1", "4"]
    assert result.failures == [retrieval.BatchFailure(2, ["2", "3"], "RuntimeError: service unavailable")]


@pytest.mark.parametrize("batch_size", [0, -1, 21, True, 1.5])
def test_batch_size_is_limited(batch_size):
    """Batch size is limited.

    Returns:
        None. Verifies the expected behavior.
    """
    with pytest.raises(ValueError, match="batch_size"):
        retrieval.practice_pool(client=None, run_turn=None, questions={}, student_difficulties="test",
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
    result = retrieval.practice_pool(client=None, run_turn=None, questions={}, student_difficulties="test",
                                     batch_size=20, papers=[1])
    assert result == retrieval.PracticeResult([], [])
