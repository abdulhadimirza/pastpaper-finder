import json

import pytest

import retrieval


def test_computer_paper_options(tmp_path):
    path = tmp_path / "syllabus.json"
    path.write_text(json.dumps({
        "syllabus": "Computer", "years": "2026-2028",
        "topics": ["1 Data", "1.1 Bits", "7 Programming", "7.1 Loops", "10 Databases"],
        "papers": [
            {"number": 1, "name": "Theory", "topic_numbers": [1]},
            {"number": 2, "name": "Problem solving", "topic_numbers": [7, 10],
             "solution_steps": False},
        ],
    }), encoding="utf-8")
    syllabus = retrieval.load_syllabus(path)
    q = {"id": "q", "year": 2026, "paper": 2, "variant": 1,
         "question_number": 1, "question_text": "Write a loop", "skills": ["iteration"]}
    questions = tmp_path / "q.jsonl"
    questions.write_text(json.dumps(q), encoding="utf-8")
    assert retrieval.load_questions(path=questions, syllabus=syllabus) == {"q": q}
    questions.write_text(json.dumps({**q, "solution_steps": ["Solve"]}), encoding="utf-8")
    with pytest.raises(ValueError, match="solution_steps must be omitted"):
        retrieval.load_questions(path=questions, syllabus=syllabus)


def test_text_subject_with_coverage(tmp_path):
    config = tmp_path / "2026-2028.json"
    config.write_text(json.dumps({
        "syllabus": "Pakistan Studies", "years": "2026-2028", "topics": ["1 History"],
        "papers": [{"number": 1, "name": "Paper 1", "skills": False, "solution_steps": False}],
    }), encoding="utf-8")
    syllabus = retrieval.load_syllabus(config)
    q = {"id": "q", "year": 2026, "paper": 1, "variant": 1,
         "question_number": 1, "question_text": "Explain the event.",
         "syllabus_coverage": {"2026-2028": {"status": "included"}}}
    path = tmp_path / "q.jsonl"
    path.write_text(json.dumps(q), encoding="utf-8")
    questions = retrieval.load_questions(path=path, syllabus=syllabus)
    assert retrieval.filter_syllabus_coverage(questions=questions, syllabus=syllabus).questions == questions
    del q["syllabus_coverage"]
    path.write_text(json.dumps(q), encoding="utf-8")
    questions = retrieval.load_questions(path=path, syllabus=syllabus)
    assert retrieval.filter_syllabus_coverage(questions=questions, syllabus=syllabus).missing == 1


def test_invalid_topic_numbers(tmp_path):
    path = tmp_path / "syllabus.json"
    path.write_text(json.dumps({"syllabus": "Computer", "years": "2026-2028",
                               "topics": ["1 Data"],
                               "papers": [{"number": 1, "name": "Theory", "topic_numbers": [7]}]}),
                    encoding="utf-8")
    with pytest.raises(ValueError, match="topic_numbers"):
        retrieval.load_syllabus(path)

def test_review_uses_paper_topics_and_available_fields(monkeypatch):
    syllabus = {
        "syllabus": "Computer", "years": "2026-2028",
        "papers": {1: "Theory", 2: "Problem solving"},
        "topics": ["1 Data", "1.1 Bits", "7 Programming", "7.1 Loops", "10 Databases"],
        "paper_options": {2: {"topic_numbers": [7, 10], "solution_steps": False}},
    }
    captured = {}

    def submit_stub(**kwargs):
        captured.update(json.loads(kwargs["prompt"]))
        return ["q"]

    monkeypatch.setattr(retrieval, "submit", submit_stub)
    batch = [{"id": "q", "paper": 2, "question_text": "Write a loop", "skills": ["iteration"]}]
    assert retrieval.review_batch(client=None, run_turn=None, student_difficulties="loops",
                                  batch=batch, syllabus=syllabus) == ["q"]
    assert captured["topics"] == ["7 Programming", "7.1 Loops", "10 Databases"]
    assert "solution_steps" not in captured["questions"][0]
