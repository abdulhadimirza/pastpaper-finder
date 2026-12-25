"""Debug output modes and batch tracing."""

import json
from concurrent.futures import ThreadPoolExecutor

import pytest

import main
import retrieval


@pytest.mark.parametrize("mode", ["off", "summary", "full"])
def test_debug_modes(monkeypatch, capsys, mode):
    monkeypatch.setattr(main, "DEBUG_MODE", mode)
    calls = []

    def summary():
        calls.append(True)
        return {"preview": "short"}

    main.print_exchange("Request", {"reasoning_content": "private", "content": "complete"}, summary=summary)
    output = capsys.readouterr()
    assert output.out == ""
    assert bool(calls) == (mode == "summary")
    if mode == "off":
        assert output.err == ""
    elif mode == "summary":
        assert '"preview": "short"' in output.err
        assert "private" not in output.err
    else:
        assert '"reasoning_content": "private"' in output.err


def test_invalid_debug_mode(monkeypatch):
    monkeypatch.setattr(main, "DEBUG_MODE", "invalid")
    with pytest.raises(ValueError, match="DEBUG_MODE"):
        main.print_exchange("Request", {}, summary=dict)


def test_parallel_debug_blocks(monkeypatch, capsys):
    monkeypatch.setattr(main, "DEBUG_MODE", "full")

    def emit(number):
        token = retrieval.review_batch_number.set(number)
        try:
            main.print_exchange("Request", {"number": number}, summary=dict)
        finally:
            retrieval.review_batch_number.reset(token)

    with ThreadPoolExecutor(max_workers=8) as executor:
        list(executor.map(emit, range(1, 31)))
    blocks = capsys.readouterr().err.strip().split("\n\n")
    assert len(blocks) == 30
    for block in blocks:
        heading, payload = block.split("\n", 1)
        number = int(heading.split()[2])
        assert json.loads(payload) == {"number": number}


def test_review_batch_context_is_scoped(monkeypatch):
    seen = []

    def review(**kwargs):
        seen.append((retrieval.review_batch_number.get(), kwargs["batch"][0]["id"]))
        return []

    monkeypatch.setattr(retrieval, "review_batch", review)
    questions = {str(i): {"id": str(i), "paper": 1,
                          "syllabus_coverage": {"2025-2027": {"status": "included"}}} for i in range(3)}
    retrieval.practice_pool(client=None, run_turn=None, questions=questions, student_difficulties="test",
                            batch_size=1, papers=[1])
    assert sorted(seen) == [(1, "0"), (2, "1"), (3, "2")]
    assert retrieval.review_batch_number.get() is None


def test_preview_is_bounded():
    preview = main.debug_preview("line\n" * 100)
    assert "\n" not in preview
    assert len(preview) == main._PREVIEW_LENGTH + 1
