import pytest

import retrieval
from hybrid_retrieval import find_hybrid_candidates, fuse_scores


def question(qid, tag, text):
    return {"id": qid, "subtopics": [tag], "question_text": text,
            "skills": [], "solution_steps": []}


def test_fuse_scores_accumulates_fractional_evidence():
    scores = fuse_scores(semantic=[["a", "b"], ["b", "a"]],
                         lex_order=["a"], tagged=["a", "c"], lexical={"a": 1})
    assert scores["a"] == pytest.approx(2 / 21 + 0.65 / 21)
    assert scores["b"] == pytest.approx(1 / 21)
    assert scores["c"] == pytest.approx(0.65 / 21)


def test_hybrid_recovers_tags_and_phrases_and_deduplicates():
    questions = {
        "a": question("a", "4.4", "A direct match"),
        "b": question("b", "4.7", "Use corresponding angles"),
        "c": question("c", "4.8", "An unrelated question"),
    }
    diagnostics = {}
    result = find_hybrid_candidates(
        questions=questions, vectors={"a": [1, 0], "b": [0, 1], "c": [0, 1]},
        plan={"queries": ["query"], "subtopic_ids": ["4.4"], "phrases": ["corresponding angles"]},
        embed=lambda **kw: [[1, 0]], top_k=1, diagnostics=diagnostics,
    )
    assert [q["id"] for q in result] == ["a", "b"]
    assert diagnostics["lexical"] == ["b"]


def test_search_plan_validates_syllabus_ids():
    def runner(**kwargs):
        kwargs["tool_map"]["submit_search_plan"](
            queries=["similar triangles"], subtopic_ids=["invalid"], phrases=[])
    with pytest.raises(ValueError):
        retrieval.generate_search_plan(client=None, run_turn=runner, weaknesses="similarity")


def test_hybrid_has_no_global_limit_and_ignores_generic_single_words():
    questions = {str(i): question(str(i), "x", "energy") for i in range(4)}
    result = find_hybrid_candidates(
        questions=questions, vectors={i: [1, 0] for i in questions},
        plan={"queries": ["energy"], "subtopic_ids": [], "phrases": ["energy"]},
        embed=lambda **kw: [[1, 0]], top_k=4,
    )
    assert [q["id"] for q in result] == ["0", "1", "2", "3"]
