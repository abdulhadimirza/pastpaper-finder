import json
from datetime import date
from pathlib import Path

import pytest

import retrieval
import subject_data

FIXTURES = Path(__file__).parent / "fixtures"


def test_discover_and_select_syllabus(tmp_path):
    root = tmp_path / "syllabuses"
    folder = root / "5054"
    folder.mkdir(parents=True)
    template = (FIXTURES / "syllabuses/5054/2025-2027.json").read_text(encoding="utf-8")
    for period in ("2022-2024", "2025-2027", "2028-2030"):
        (folder / f"{period}.json").write_text(template, encoding="utf-8")
    assert list(subject_data.available_subjects(root)) == ["5054"]
    assert subject_data.select_syllabus("5054", root=root, today=date(2026, 1, 1)).stem == "2025-2027"
    assert subject_data.select_syllabus("5054", "2022-2024", root=root).stem == "2022-2024"
    with pytest.raises(ValueError, match="0 syllabuses"):
        subject_data.select_syllabus("5054", root=root, today=date(2031, 1, 1))
    (folder / "2026-2028.json").write_text(template, encoding="utf-8")
    with pytest.raises(ValueError, match="2 syllabuses"):
        subject_data.select_syllabus("5054", root=root, today=date(2026, 1, 1))
    with pytest.raises(ValueError, match="Invalid subject"):
        subject_data.syllabus_versions("../5054", root)


def test_build_questions_is_deterministic_and_validates(tmp_path):
    syllabus = retrieval.load_syllabus(FIXTURES / "syllabuses/5054/2025-2027.json")
    questions = tmp_path / "5054/questions"
    questions.mkdir(parents=True)
    source = FIXTURES / "data/5054/questions/5054_s25_qp_11.jsonl"
    (questions / source.name).write_bytes(source.read_bytes())
    output, count = subject_data.build_questions("5054", syllabus, root=tmp_path)
    assert count == 1
    first = output.read_bytes()
    subject_data.build_questions("5054", syllabus, root=tmp_path)
    assert output.read_bytes() == first
    (questions / "5054_s25_qp_12.jsonl").write_bytes(source.read_bytes())
    with pytest.raises(ValueError, match="Duplicate question ID"):
        subject_data.build_questions("5054", syllabus, root=tmp_path)
    assert output.read_bytes() == first


def test_build_checks_subject_and_missing_sources(tmp_path):
    syllabus = retrieval.load_syllabus(FIXTURES / "syllabuses/5054/2025-2027.json")
    with pytest.raises(ValueError, match="No component"):
        subject_data.build_questions("5054", syllabus, root=tmp_path)
    folder = tmp_path / "5054/questions"
    folder.mkdir(parents=True)
    (folder / "4024_s25_qp_11.jsonl").write_text(json.dumps({}), encoding="utf-8")
    with pytest.raises(ValueError, match="Unexpected subject"):
        subject_data.build_questions("5054", syllabus, root=tmp_path, write=False)
    (folder / "4024_s25_qp_11.jsonl").unlink()
    source = FIXTURES / "data/5054/questions/5054_s25_qp_11.jsonl"
    record = json.loads(source.read_text(encoding="utf-8"))
    record["id"] = "4024_s25_qp_11_Q1"
    (folder / source.name).write_text(json.dumps(record), encoding="utf-8")
    with pytest.raises(ValueError, match="does not match component"):
        subject_data.build_questions("5054", syllabus, root=tmp_path, write=False)
