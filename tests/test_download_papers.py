"""Offline tests for the paper downloader."""

from io import BytesIO
from urllib.error import HTTPError, URLError

import pytest

import download_papers as downloader


def test_year_range():
    assert list(downloader.parse_year_range("18-26")) == list(range(2018, 2027))
    assert list(downloader.parse_year_range("2024 - 2024")) == [2024]
    assert list(downloader.parse_year_range("24")) == [2024]
    assert list(downloader.parse_year_range(" 2024 ")) == [2024]
    for value in ("26-18", "", "24-", "abc", "1900-2000"):
        with pytest.raises(ValueError):
            downloader.parse_year_range(value)


def test_numbers():
    assert downloader.parse_numbers("1, 2, 4, 2") == [1, 2, 4]
    for value in ("", "1-3", "1,", "10", "0", "a"):
        with pytest.raises(ValueError):
            downloader.parse_numbers(value)


def test_candidates():
    files = downloader.candidate_files("4024", range(2024, 2025), [1, 4], [2])
    assert len(files) == 8
    assert ("4024_s24_qp_12.pdf", 2024) in files
    assert ("4024_w24_ms_42.pdf", 2024) in files


def test_download(monkeypatch, tmp_path):
    calls = []

    def open_pdf(url, timeout):
        calls.append(url)
        return BytesIO(b"%PDF-example")

    monkeypatch.setattr(downloader, "urlopen", open_pdf)
    name = "4024_s24_qp_22.pdf"
    assert downloader.download_file(name, 2024, tmp_path)
    assert (tmp_path / "2024" / name).read_bytes() == b"%PDF-example"
    assert calls == [downloader.FILE_URL + name]


def test_existing_file_is_skipped(monkeypatch, tmp_path):
    name = "4024_s24_qp_22.pdf"
    target = tmp_path / "2024" / name
    target.parent.mkdir()
    target.write_bytes(b"existing file")

    def unexpected_request(*args, **kwargs):
        pytest.fail("Existing files should not trigger a request")

    monkeypatch.setattr(downloader, "urlopen", unexpected_request)
    assert not downloader.download_file(name, 2024, tmp_path)
    assert target.read_bytes() == b"existing file"


@pytest.mark.parametrize("error", [HTTPError("https://example.test", 404, "missing", {}, None),
                                   URLError("offline")])
def test_failure_is_skipped_without_retry(monkeypatch, tmp_path, error):
    calls = []

    def fail(url, timeout):
        calls.append(url)
        raise error

    monkeypatch.setattr(downloader, "urlopen", fail)
    assert not downloader.download_file("4024_w24_ms_22.pdf", 2024, tmp_path)
    assert len(calls) == 1
    assert not list(tmp_path.iterdir())


def test_default_variants(monkeypatch):
    answers = iter(["4024", "24-24", "1, 4", ""])
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    calls = []
    monkeypatch.setattr(downloader, "run_download", lambda *args: calls.append(args) or 0)
    assert downloader.main() == 0
    subject, years, papers, variants = calls[0]
    assert (subject, list(years), papers, variants) == ("4024", [2024], [1, 4], [1, 2, 3])
