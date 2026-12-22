import json

import pytest

import retrieval


def make_runner(name, arguments, calls):
    def run_turn(**kwargs):
        calls.append(kwargs)
        kwargs["tool_map"][name](**arguments)
        return ""

    return run_turn


def test_query_submission_validation():
    calls = []
    runner = make_runner("submit_queries", {
        "individual": ["  linear equations ", "linear equations"],
        "combined": ["linear equations", "equations and graphs"],
    }, calls)
    assert retrieval.generate_queries(client=None, run_turn=runner, weaknesses="equations",
                                      reasoning_effort="low") == ["linear equations", "equations and graphs"]
    assert calls[0]["reasoning_effort"] == "low"
    schema = calls[0]["tools"][0]["function"]["parameters"]
    assert schema["required"] == ["individual", "combined"]
    assert schema["additionalProperties"] is False
    for arguments in (
        {"individual": [], "combined": []},
        {"individual": [" "], "combined": []},
        {"individual": [1], "combined": []},
        {"individual": "equations", "combined": []},
    ):
        with pytest.raises(ValueError):
            retrieval.generate_queries(client=None, run_turn=make_runner("submit_queries", arguments, []),
                                       weaknesses="equations")


def test_review_submission_validation():
    batch = [{
        "id": "q1", "question_text": "Solve an equation", "topic_names": ["Algebra"],
        "subtopic_names": ["Equations"], "skills": ["equations"], "solution_steps": ["Solve."],
    }]
    calls = []
    runner = make_runner("submit_relevant_ids", {"accepted_ids": ["q1", " q1 "]}, calls)
    assert retrieval.review_batch(client=None, run_turn=runner, weaknesses="equations", batch=batch,
                                  reasoning_effort="low") == ["q1"]
    assert calls[0]["reasoning_effort"] == "low"
    payload = json.loads(calls[0]["messages"][1]["content"].rsplit("\n", 1)[1])
    assert payload["questions"][0]["skills"] == ["equations"]
    assert retrieval.review_batch(client=None, run_turn=make_runner("submit_relevant_ids", {"accepted_ids": []}, []),
                                  weaknesses="equations", batch=batch) == []
    for ids in (["other"], [""], [1], "q1"):
        with pytest.raises(ValueError):
            retrieval.review_batch(client=None, run_turn=make_runner("submit_relevant_ids", {"accepted_ids": ids}, []),
                                   weaknesses="equations", batch=batch)
