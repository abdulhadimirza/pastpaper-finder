import sys

import pytest

import main
import retrieval


@pytest.mark.parametrize(
    ("flags", "answers", "syllabus_path", "data_path", "prompt_count"),
    [
        ([], ["", "  "], str(retrieval.DEFAULT_SYLLABUS_PATH), "data/o_level_maths.jsonl", 2),
        ([], ["custom.json", "questions.jsonl"], "custom.json", "questions.jsonl", 2),
        (["--syllabus", "given.json"], ["questions.jsonl"], "given.json", "questions.jsonl", 1),
        (["--data", "given.jsonl"], ["custom.json"], "custom.json", "given.jsonl", 1),
        (["--syllabus", "given.json", "--data", "given.jsonl"], [], "given.json", "given.jsonl", 0),
    ],
)
def test_paths_prompt_only_when_omitted(
    monkeypatch, flags, answers, syllabus_path, data_path, prompt_count
):
    prompts = []
    paths = []
    responses = iter(answers)

    def respond(prompt):
        prompts.append(prompt)
        return next(responses)

    def load_syllabus(path):
        paths.append(path)
        return {"papers": {1: "Paper 1"}}

    def load_questions(*, path, syllabus):
        paths.append(path)
        return {}

    monkeypatch.setattr(sys, "argv", ["main.py", *flags])
    monkeypatch.setattr("builtins.input", respond)
    monkeypatch.setattr(retrieval, "load_syllabus", load_syllabus)
    monkeypatch.setattr(retrieval, "load_questions", load_questions)
    assert main.retrieval_main() == 0
    assert paths == [syllabus_path, data_path]
    assert len(prompts) == prompt_count
    if "--syllabus" not in flags:
        assert str(retrieval.DEFAULT_SYLLABUS_PATH) in prompts[0]
    if "--data" not in flags:
        assert "data/o_level_maths.jsonl" in prompts[-1]
