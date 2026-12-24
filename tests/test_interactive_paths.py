import sys

import main
import retrieval
import subject_data


def test_subject_menu_retries_and_selects():
    """Choose a listed subject after invalid input."""
    from unittest.mock import patch

    with patch("builtins.input", side_effect=["", "99", "2"]):
        assert main.prompt_subject({"4024": "Mathematics", "5054": "Physics"}) == "5054"


def test_cli_resolves_subject_and_current_syllabus(monkeypatch, tmp_path):
    """The selected subject drives both paths before review begins."""
    calls = []
    syllabus_path = tmp_path / "syllabus.json"
    data_path = tmp_path / "questions.jsonl"
    monkeypatch.setattr(sys, "argv", ["main.py"])
    monkeypatch.setattr(subject_data, "available_subjects", lambda: {"4024": "Maths", "5054": "Physics"})
    monkeypatch.setattr("builtins.input", lambda _: "2")

    def select(code, version):
        calls.append(("syllabus", code, version))
        return syllabus_path

    def build(code, syllabus):
        calls.append(("data", code, syllabus))
        return data_path, 0

    monkeypatch.setattr(subject_data, "select_syllabus", select)
    monkeypatch.setattr(subject_data, "build_questions", build)
    monkeypatch.setattr(retrieval, "load_syllabus", lambda path: {"papers": {1: "Paper 1"}})
    monkeypatch.setattr(retrieval, "load_questions", lambda **kwargs: {})
    assert main.retrieval_main() == 0
    assert calls == [("syllabus", "5054", None), ("data", "5054", {"papers": {1: "Paper 1"}})]


def test_explicit_file_pair_skips_menu(monkeypatch):
    """Custom datasets can still supply both paths directly."""
    monkeypatch.setattr(sys, "argv", ["main.py", "--syllabus", "custom.json", "--data", "custom.jsonl"])
    monkeypatch.setattr("builtins.input", lambda _: (_ for _ in ()).throw(AssertionError("Unexpected prompt")))
    monkeypatch.setattr(retrieval, "load_syllabus", lambda path: {"papers": {1: "Paper 1"}})
    monkeypatch.setattr(retrieval, "load_questions", lambda **kwargs: {})
    assert main.retrieval_main() == 0
