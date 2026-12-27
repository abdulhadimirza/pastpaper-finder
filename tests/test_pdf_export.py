import hashlib
import json
import sys
from contextlib import nullcontext

from pypdf import PdfReader, PdfWriter
from pypdf.generic import DecodedStreamObject, NameObject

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
    pages = PdfReader(destination).pages
    assert [int(page.mediabox.width) for page in pages[1:]] == [103, 101, 102]
    assert "Question 1 | second | Page 2" in pages[0].extract_text()
    assert "Question 2 | first | Pages 3–4" in pages[0].extract_text()
    second = retrieval.export_question_pdf(questions=questions, pdf_dir=str(tmp_path), output_path=str(destination))
    third = retrieval.export_question_pdf(questions=questions, pdf_dir=str(tmp_path), output_path=str(destination))
    assert second.path == str(destination.with_name("practice (1).pdf"))
    assert third.path == str(destination.with_name("practice (2).pdf"))
    replaced = retrieval.export_question_pdf(
        questions=[{"id": "second"}], pdf_dir=str(tmp_path), output_path=str(destination), overwrite=True
    )
    assert replaced.path == str(destination)
    assert len(PdfReader(destination).pages) == 2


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
    monkeypatch.setattr("builtins.input", lambda prompt: "" if prompt.startswith("Select years") else "equations")
    monkeypatch.setattr(main, "get_api_key", lambda: "test")
    monkeypatch.setattr(main, "OpenAI", lambda **kwargs: nullcontext(None))
    monkeypatch.setattr(retrieval, "practice_pool", lambda **kwargs: retrieval.PracticeResult([question], []))
    assert main.retrieval_main() == 0
    assert len(PdfReader(destination).pages) == 3
    assert "PDF saved" in capsys.readouterr().out


def test_multiple_index_pages_and_unchanged_sources(tmp_path):
    folder = tmp_path / "sources"
    folder.mkdir()
    ids = [f"4024_s18_qp_11_Q{i}" for i in range(1, 39)]
    for qid in ids:
        write_pdf(folder / f"{qid}.pdf", [100, 200] if qid == ids[0] else [100])
    before = {path: hashlib.sha256(path.read_bytes()).digest() for path in folder.iterdir()}
    destination = tmp_path / "worksheet.pdf"
    result = retrieval.export_question_pdf(
        questions=[{"id": qid} for qid in ids], pdf_dir=str(folder), output_path=str(destination)
    )
    pages = PdfReader(destination).pages
    assert result.included == ids
    assert len(pages) == 2 + 39
    for page in pages[:2]:
        assert abs(float(page.mediabox.width) - 595.28) < 0.01
        assert abs(float(page.mediabox.height) - 841.89) < 0.01
    assert f"Question 1 | {ids[0]} | Pages 3–4" in pages[0].extract_text()
    assert f"Question 37 | {ids[36]} | Page 40" in pages[1].extract_text()
    assert f"Question 38 | {ids[37]} | Page 41" in pages[1].extract_text()
    assert before == {path: hashlib.sha256(path.read_bytes()).digest() for path in folder.iterdir()}


def test_overwrite_cannot_replace_source(tmp_path):
    source = tmp_path / "original.pdf"
    write_pdf(source, [100])
    original = source.read_bytes()
    import pytest

    with pytest.raises(ValueError, match="source PDF"):
        retrieval.export_question_pdf(
            questions=[{"id": "original"}], pdf_dir=str(tmp_path), output_path=str(source), overwrite=True
        )
    assert source.read_bytes() == original


def test_question_page_contents_and_geometry_are_preserved(tmp_path):
    source = tmp_path / "original.pdf"
    writer = PdfWriter()
    page = writer.add_blank_page(width=300, height=400)
    page.rotate(90)
    content = DecodedStreamObject()
    content.set_data(b"q 10 20 30 40 re S Q")
    page[NameObject("/Contents")] = writer._add_object(content)
    with source.open("wb") as stream:
        writer.write(stream)
    original = source.read_bytes()
    destination = tmp_path / "worksheet.pdf"
    retrieval.export_question_pdf(
        questions=[{"id": "original"}], pdf_dir=str(tmp_path), output_path=str(destination)
    )
    merged = PdfReader(destination).pages[1]
    assert content.get_data() in merged.get_contents().get_data()
    assert merged.extract_text().strip() == "2"
    assert tuple(merged.mediabox) == (0, 0, 300, 400)
    assert merged.rotation == 90
    assert source.read_bytes() == original


def test_page_numbers_follow_visible_corners_for_rotated_cropped_pages():
    from pypdf.generic import RectangleObject

    writer = PdfWriter()
    for rotation in (0, 90, 180, 270):
        page = writer.add_blank_page(width=300, height=400)
        page.cropbox = RectangleObject((20, 30, 280, 370))
        page.rotate(rotation)
    retrieval._number_pdf_pages(writer)
    from io import BytesIO

    output = BytesIO()
    writer.write(output)
    output.seek(0)
    for number, page in enumerate(PdfReader(output).pages, 1):
        positions = []

        def capture(text, cm, tm, font, size, number=number, positions=positions):
            if text.strip() == str(number):
                x = tm[4] * cm[0] + tm[5] * cm[2] + cm[4]
                y = tm[4] * cm[1] + tm[5] * cm[3] + cm[5]
                positions.append((x, y, size))

        assert page.extract_text(visitor_text=capture).strip() == str(number)
        assert len(positions) == 1
        x, y, size = positions[0]
        displayed = {
            0: (x - 20, y - 30),
            90: (y - 30, 280 - x),
            180: (280 - x, 370 - y),
            270: (370 - y, x - 20),
        }[page.rotation]
        display_width = 340 if page.rotation in (90, 270) else 260
        assert abs(displayed[0] - (display_width - 5 - 8 * 0.556)) < 0.001
        assert abs(displayed[1] - 5) < 0.001
        assert size == 8
