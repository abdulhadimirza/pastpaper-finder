import json

import pytest

import retrieval


def make_runner(name, arguments, calls):
    """Create a simulated tool submission runner.

    Returns:
        A callable that submits the supplied arguments through the named tool.
    """
    def run_turn(**kwargs):
        """Run turn.

        Returns:
            The assistant's final text, or an empty string after a tool submission.
        """
        calls.append(kwargs)
        kwargs["tool_map"][name](**arguments)
        return ""

    return run_turn


def test_review_submission_validation():
    """Review submission validation.

    Returns:
        None. Verifies the expected behavior.
    """
    batch = [{
        "id": "q1", "question_text": "Solve an equation", "skills": ["equations"], "solution_steps": ["Solve."],
    }]
    syllabus = {"syllabus": "Example Physics", "years": "2025–2027",
                "papers": {1: "Paper 1"}, "topics": ["1 Forces", "1.1 Motion"]}
    calls = []
    runner = make_runner("submit_relevant_ids", {"accepted_ids": ["q1", " q1 "]}, calls)
    assert retrieval.review_batch(client=None, run_turn=runner, student_difficulties="equations", batch=batch,
                                  syllabus=syllabus, reasoning_effort="low") == ["q1"]
    assert calls[0]["reasoning_effort"] == "low"
    payload = json.loads(calls[0]["messages"][1]["content"])
    assert payload["questions"] == batch
    assert payload["syllabus"] == "Example Physics"
    assert payload["topics"] == ["1 Forces", "1.1 Motion"]
    assert payload["student_difficulties"] == "equations"
    assert calls[0]["messages"][0]["role"] == "system"
    assert "Evaluate each question" in calls[0]["messages"][0]["content"]
    assert "Use the submit_relevant_ids tool" in calls[0]["messages"][0]["content"]
    assert calls[0]["messages"][1]["role"] == "user"
    legacy_batch = [{**batch[0], "year": 2024, "paper": 1, "topics": ["2"], "topic_names": ["Algebra"]}]
    legacy_calls = []
    retrieval.review_batch(client=None, run_turn=make_runner("submit_relevant_ids", {"accepted_ids": []}, legacy_calls),
                           student_difficulties="equations", batch=legacy_batch, syllabus=syllabus)
    legacy_payload = json.loads(legacy_calls[0]["messages"][1]["content"])
    assert legacy_payload["questions"] == batch
    assert retrieval.review_batch(client=None, run_turn=make_runner("submit_relevant_ids", {"accepted_ids": []}, []),
                                  student_difficulties="equations", batch=batch, syllabus=syllabus) == []
    for ids in (["other"], [""], [1], "q1"):
        with pytest.raises(ValueError):
            retrieval.review_batch(client=None, run_turn=make_runner("submit_relevant_ids", {"accepted_ids": ids}, []),
                                   student_difficulties="equations", batch=batch, syllabus=syllabus)
