import json
from threading import Barrier

import pytest

import retrieval


@pytest.fixture
def question_file(tmp_path):
    """Create a JSONL file of sample questions.

    Args:
        tmp_path: Temporary test directory.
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
    text = json.loads(retrieval.retrieval_text(question=question))
    assert text["topics"] == question["topic_names"]
    assert text["subtopics"] == question["subtopic_names"]
    assert text["skills"] == question["skills"]
    assert text["solution_steps"] == question["solution_steps"]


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
    """
    question = retrieval.load_questions(path=question_file)["example-1"]
    question[field] = value
    path = tmp_path / "invalid.jsonl"
    path.write_text("\n" + json.dumps(question), encoding="utf-8")
    with pytest.raises(ValueError, match=rf"line 2: .*{error}"):
        retrieval.load_questions(path=path)


def test_cache_invalidates_when_retrieval_text_changes(tmp_path, question_file):
    """Check changed retrieval text invalidates cached vectors.

    Args:
        tmp_path: Temporary test directory.
        question_file: Sample question file.
    """
    questions = retrieval.load_questions(path=question_file)
    question = questions["example-1"]
    calls = []

    def embed(*, documents):
        """Track embedding calls and supply a fixed vector.

        Args:
            documents: Texts to record and embed.
        """
        calls.extend(documents)
        return [[1.0, 0.0] for _ in documents]

    kwargs = {"questions": {"example-1": question}, "cache_path": tmp_path / "cache.json",
              "model_name": "test", "embed": embed}
    retrieval.cached_vectors(**kwargs)
    retrieval.cached_vectors(**kwargs)
    assert len(calls) == 1
    question["skills"].append("solving linear equations")
    retrieval.cached_vectors(**kwargs)
    assert len(calls) == 2


def test_practice_pool(tmp_path, question_file):
    """Check the pool includes only reviewed matches.

    Args:
        tmp_path: Temporary test directory.
        question_file: Sample question file.
    """
    questions = retrieval.load_questions(path=question_file)
    calls = []
    efforts = []

    def embed(*, documents: list[str]) -> list[list[float]]:
        """Supply deterministic embeddings for pool selection.

        Args:
            documents: Texts to embed.
        """
        calls.extend(documents)
        return [[1.0, 0.0] for _ in documents]

    cache = tmp_path / "vectors.json"
    vectors = retrieval.cached_vectors(questions=questions, cache_path=cache, model_name="test", embed=embed)
    retrieval.cached_vectors(questions=questions, cache_path=cache, model_name="test", embed=embed)
    assert len(calls) == 2

    def run_turn(*, client: object, messages: retrieval.Messages,
                 tools: list[dict[str, object]], tool_map: dict[str, retrieval.ToolHandler],
                 reasoning_effort="high") -> str:
        """Simulate query generation and question review.

        Args:
            client: API client for requests.
            messages: Conversation history.
            tools: Tool schemas to expose.
            tool_map: Implementations of the exposed tools.
            reasoning_effort: Thinking effort for this task.
        """
        efforts.append(reasoning_effort)
        name = tools[0]["function"]["name"]
        if name == "submit_queries":
            tool_map[name](individual=["equations"], combined=["triangles"])
        else:
            payload = json.loads(messages[1]["content"].rsplit("\n", 1)[1])
            ids = [q["id"] for q in payload["questions"]]
            tool_map[name](accepted_ids=ids if "example-1" in ids else [])
        return ""

    pool = retrieval.practice_pool(client=None, run_turn=run_turn, questions=questions,
                                   weaknesses="equations and triangles", vectors=vectors,
                                   embed=embed, top_k=2, batch_size=1, papers=[1, 2],
                                   query_reasoning_effort="low", review_reasoning_effort="high")
    assert [q["id"] for q in pool] == ["example-1"]
    assert efforts == ["low", "high", "high"]


def test_practice_pool_reviews_batches_concurrently(monkeypatch, question_file):
    """Check concurrent reviews preserve batch sizes and candidate order.

    Args:
        monkeypatch: Replaces retrieval dependencies.
        question_file: Sample question file.
    """
    questions = retrieval.load_questions(path=question_file)
    candidates = [{"id": str(i)} for i in range(5)]
    barrier = Barrier(3, timeout=5)
    batches = []

    def review(**kwargs):
        """Wait for all three reviews and return IDs in reverse order.

        Args:
            kwargs: Review arguments.
        """
        ids = [q["id"] for q in kwargs["batch"]]
        batches.append(ids)
        barrier.wait()
        return list(reversed(ids))

    monkeypatch.setattr(retrieval, "generate_queries", lambda **kwargs: ["query"])
    monkeypatch.setattr(retrieval, "find_candidates", lambda **kwargs: candidates)
    monkeypatch.setattr(retrieval, "review_batch", review)
    pool = retrieval.practice_pool(client=None, run_turn=None, questions=questions,
                                   weaknesses="test", vectors={}, embed=lambda **kwargs: [],
                                   top_k=5, batch_size=2, papers=[1, 2])
    assert sorted(batches) == [["0", "1"], ["2", "3"], ["4"]]
    assert pool == candidates


@pytest.mark.parametrize("paper", [None, 0, 3, "1", True, 1.0])
def test_invalid_paper_reports_line(tmp_path, question_file, paper):
    """Check invalid paper values report the source line.

    Args:
        tmp_path: Temporary test directory.
        question_file: Sample question file.
        paper: Invalid paper value.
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


def test_paper_selection_and_ranking(question_file, monkeypatch):
    """Check paper filtering occurs before ranking.

    Args:
        question_file: Sample question file.
        monkeypatch: Replaces dependencies for the test.
    """
    questions = retrieval.load_questions(path=question_file)
    assert retrieval.load_taxonomy()["papers"] == {1: "Non-calculator", 2: "Calculator"}
    assert set(retrieval.filter_papers(questions=questions, papers=[1, 2, 2])) == set(questions)
    for papers in ([], [3], [True]):
        with pytest.raises(ValueError, match="valid papers"):
            retrieval.filter_papers(questions=questions, papers=papers)

    monkeypatch.setattr(retrieval, "generate_queries", lambda **kwargs: ["query"])
    reviewed = []

    def review(**kwargs):
        """Record the IDs sent for review.

        Args:
            kwargs: Arguments supplied for processing.
        """
        ids = [q["id"] for q in kwargs["batch"]]
        reviewed.extend(ids)
        return ids

    monkeypatch.setattr(retrieval, "review_batch", review)
    # Paper 2 is the best vector match, but Paper 1 must still be returned.
    pool = retrieval.practice_pool(client=None, run_turn=None, questions=questions,
                                   weaknesses="test", vectors={"example-1": [0, 1], "example-2": [1, 0]},
                                   embed=lambda **kwargs: [[1, 0]], top_k=1, batch_size=2, papers=[1])
    assert [q["id"] for q in pool] == reviewed == ["example-1"]
    assert retrieval.practice_pool(client=None, run_turn=None, questions={}, weaknesses="test", vectors={},
                                   embed=lambda **kwargs: [], top_k=1, batch_size=2, papers=[1]) == []
