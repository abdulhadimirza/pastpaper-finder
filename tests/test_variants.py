import json
import sys
from contextlib import nullcontext

import pytest

import main
import retrieval


def make_question(qid, paper, variant):
    return {"id": qid, "year": 2025, "paper": paper, "variant": variant,
            "question_number": 1, "question_text": "Solve x = 1.",
            "skills": ["equations"], "solution_steps": ["Read x."],
            "syllabus_coverage": {"2025-2027": {"status": "included"}}}


@pytest.mark.parametrize("value", ["1 2", "1,2 3", "1,,2", ",1", "1,", "0", "-1", "a", ""])
def test_number_list_rejects_invalid_separators_and_values(value):
    with pytest.raises(ValueError):
        main.parse_number_list(value)


def test_number_prompts_use_commas_and_default_to_all(monkeypatch, capsys):
    answers = iter(["1 2", "1, 2", "1 3", "1,3", ""])
    prompts = []

    def respond(prompt):
        prompts.append(prompt)
        return next(answers)

    monkeypatch.setattr("builtins.input", respond)
    assert main.prompt_papers({1: "One", 2: "Two"}) == {1, 2}
    assert main.prompt_variants({1, 2, 3}) == {1, 3}
    assert main.prompt_variants({1, 2, 3}) == {1, 2, 3}
    assert "1,2" in prompts[0]
    assert "1,3" in prompts[2]
    assert capsys.readouterr().out.count("separated by commas") == 2


@pytest.mark.parametrize("variant", [None, 0, -1, True, "1", 1.0])
def test_invalid_variant_reports_source_line(tmp_path, variant):
    question = make_question("q", 1, variant)
    path = tmp_path / "questions.jsonl"
    path.write_text("\n" + json.dumps(question), encoding="utf-8")
    with pytest.raises(ValueError, match=r"line 2: .*variant"):
        retrieval.load_questions(path=path)


def test_batches_never_mix_papers_and_apply_variants(monkeypatch):
    records = [make_question("a", 1, 1), make_question("b", 2, 3),
               make_question("c", 1, 2), make_question("d", 2, 1),
               make_question("e", 1, 3), make_question("f", 2, 1),
               make_question("g", 1, 1)]
    batches = []

    def review(**kwargs):
        batch = kwargs["batch"]
        batches.append((retrieval.review_batch_number.get(), batch))
        return [q["id"] for q in batch]

    monkeypatch.setattr(retrieval, "review_batch", review)
    result = retrieval.practice_pool(client=None, run_turn=None, questions={q["id"]: q for q in records},
                                     student_difficulties="equations", batch_size=2,
                                     papers=[1, 2], variants=[1, 3])
    assert not result.failures
    assert [q["id"] for q in result.questions] == ["a", "b", "d", "e", "f", "g"]
    assert sorted(number for number, _ in batches) == [1, 2, 3, 4]
    assert all(len(batch) <= 2 and len({q["paper"] for q in batch}) == 1 for _, batch in batches)


def test_cli_comma_separated_filters_and_skips_prompts(tmp_path, monkeypatch):
    records = [make_question("a", 1, 1), make_question("b", 2, 3), make_question("c", 1, 2)]
    path = tmp_path / "questions.jsonl"
    path.write_text("\n".join(map(json.dumps, records)), encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["main.py", "--syllabus", str(retrieval.DEFAULT_SYLLABUS_PATH),
                                      "--data", str(path), "--papers", "1,2", "--variants", "1,3", "--output", "ids"])
    monkeypatch.setattr("builtins.input", lambda prompt: "" if prompt.startswith("Select years")
                        else "equations" if prompt.startswith("Describe")
                        else pytest.fail(f"Unexpected prompt {prompt}"))
    monkeypatch.setattr(main, "get_api_key", lambda: "test")
    monkeypatch.setattr(main, "OpenAI", lambda **kwargs: nullcontext(None))
    seen = []

    def review(**kwargs):
        seen.extend(q["id"] for q in kwargs["batch"])
        return [q["id"] for q in kwargs["batch"]]

    monkeypatch.setattr(retrieval, "review_batch", review)
    assert main.retrieval_main() == 0
    assert sorted(seen) == ["a", "b"]
