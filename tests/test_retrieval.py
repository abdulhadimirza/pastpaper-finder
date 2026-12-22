import json

import pytest

import retrieval


@pytest.fixture
def question_file(tmp_path):
    records = [
        {"id": "example-1", "year": 2024, "question_number": 1,
         "question_text": "Solve 3x + 7 = 22.", "topics": ["2"], "subtopics": ["2.5"],
         "topic_names": ["Algebra and graphs"], "subtopic_names": ["Equations"],
         "skills": ["linear equations"], "solution_steps": ["Subtract 7.", "Divide by 3."]},
        {"id": "example-2", "year": 2024, "question_number": 2,
         "question_text": "Find angle ABC in an isosceles triangle.",
         "topics": ["4"], "subtopics": ["4.6"], "topic_names": ["Geometry"],
         "subtopic_names": ["Angles"], "skills": ["isosceles triangles"],
         "solution_steps": ["Find the equal base angles."]},
    ]
    path = tmp_path / "questions.jsonl"
    path.write_text("\n".join(json.dumps(record) for record in records), encoding="utf-8")
    return path


def test_taxonomy_and_multi_topic_labels(tmp_path):
    taxonomy = retrieval.load_taxonomy()
    assert len(taxonomy["topics"]) == 9
    assert len(taxonomy["subtopics"]) == 68
    assert taxonomy["subtopics"]["1.10"] == ("1", "Limits of accuracy")
    question = {
        "id": "multi", "year": 2026, "question_number": 3,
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
    question = retrieval.load_questions(path=question_file)["example-1"]
    question[field] = value
    path = tmp_path / "invalid.jsonl"
    path.write_text("\n" + json.dumps(question), encoding="utf-8")
    with pytest.raises(ValueError, match=rf"line 2: .*{error}"):
        retrieval.load_questions(path=path)


def test_cache_invalidates_when_retrieval_text_changes(tmp_path, question_file):
    questions = retrieval.load_questions(path=question_file)
    question = questions["example-1"]
    calls = []

    def embed(*, documents):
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
    questions = retrieval.load_questions(path=question_file)
    calls = []

    def embed(*, documents: list[str]) -> list[list[float]]:
        calls.extend(documents)
        return [[1.0, 0.0] for _ in documents]

    cache = tmp_path / "vectors.json"
    vectors = retrieval.cached_vectors(questions=questions, cache_path=cache, model_name="test", embed=embed)
    retrieval.cached_vectors(questions=questions, cache_path=cache, model_name="test", embed=embed)
    assert len(calls) == 2

    def run_turn(*, client: object, messages: retrieval.Messages,
                 tools: list[dict[str, object]], tool_map: dict[str, retrieval.ToolHandler]) -> str:
        name = tools[0]["function"]["name"]
        if name == "submit_queries":
            tool_map[name](individual=["equations"], combined=["triangles"])
        else:
            payload = json.loads(messages[1]["content"].split("\n", 1)[1])
            ids = [q["id"] for q in payload["questions"]]
            tool_map[name](accepted_ids=ids if "example-1" in ids else [])
        return ""

    pool = retrieval.practice_pool(client=None, run_turn=run_turn, questions=questions,
                                   weaknesses="equations and triangles", vectors=vectors,
                                   embed=embed, top_k=2, batch_size=1)
    assert [q["id"] for q in pool] == ["example-1"]
