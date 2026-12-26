import json
import sys
from contextlib import nullcontext

from pypdf import PdfReader, PdfWriter

import main
import retrieval


def write_pdf(path, widths):
    writer = PdfWriter()
    for width in widths:
        writer.add_blank_page(width=width, height=200)
    with path.open("wb") as stream:
        writer.write(stream)


def test_export_preserves_order_and_all_pages_and_skips_bad_files(tmp_path):
    write_pdf(tmp_path / "first.pdf", [101, 102])
    write_pdf(tmp_path / "second.pdf", [103])
    (tmp_path / "broken.pdf").write_bytes(b"invalid PDF")
    destination = tmp_path / "out" / "practice.pdf"
    questions = [{"id": qid} for qid in ["second", "missing", "first", "broken"]]
    result = retrieval.export_question_pdf(
        questions=questions, pdf_dir=str(tmp_path), output_path=str(destination)
    )
    assert result.included == ["second", "first"]
    assert result.skipped == ["missing", "broken"]
    assert [int(page.mediabox.width) for page in PdfReader(destination).pages] == [103, 101, 102]
    second = retrieval.export_question_pdf(questions=questions, pdf_dir=str(tmp_path), output_path=str(destination))
    third = retrieval.export_question_pdf(questions=questions, pdf_dir=str(tmp_path), output_path=str(destination))
    assert second.path == str(destination.with_name("practice (1).pdf"))
    assert third.path == str(destination.with_name("practice (2).pdf"))
    replaced = retrieval.export_question_pdf(
        questions=[{"id": "second"}], pdf_dir=str(tmp_path), output_path=str(destination), overwrite=True
    )
    assert replaced.path == str(destination)
    assert len(PdfReader(destination).pages) == 1


def test_export_creates_nothing_when_all_files_missing(tmp_path):
    destination = tmp_path / "out" / "practice.pdf"
    result = retrieval.export_question_pdf(
        questions=[{"id": "missing"}, {"id": "../outside"}],
        pdf_dir=str(tmp_path), output_path=str(destination)
    )
    assert result.path is None
    assert result.skipped == ["missing", "../outside"]
    assert not destination.exists()


def test_output_menu_retries(monkeypatch):
    answers = iter(["invalid", "2"])
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    assert main.prompt_output() == "pdf"


def test_cli_exports_selected_pdf(tmp_path, monkeypatch, capsys):
    question = {
        "id": "example", "year": 2024, "paper": 1, "variant": 1,
        "question_number": 1, "question_text": "Solve x.",
        "skills": ["equations"], "solution_steps": ["Find x."],
        "syllabus_coverage": {"2025-2027": {"status": "included"}},
    }
    data = tmp_path / "questions.jsonl"
    data.write_text(json.dumps(question), encoding="utf-8")
    write_pdf(tmp_path / "example.pdf", [100, 200])
    destination = tmp_path / "result.pdf"
    monkeypatch.setattr(sys, "argv", [
        "main.py", "--syllabus", str(retrieval.DEFAULT_SYLLABUS_PATH), "--data", str(data),
        "--papers", "1", "--variants", "1", "--output", "pdf",
        "--pdf-dir", str(tmp_path), "--output-path", str(destination),
    ])
    monkeypatch.setattr("builtins.input", lambda _: "equations")
    monkeypatch.setattr(main, "get_api_key", lambda: "test")
    monkeypatch.setattr(main, "OpenAI", lambda **kwargs: nullcontext(None))
    monkeypatch.setattr(retrieval, "practice_pool", lambda **kwargs: retrieval.PracticeResult([question], []))
    assert main.retrieval_main() == 0
    assert len(PdfReader(destination).pages) == 2
    assert "PDF saved" in capsys.readouterr().out
