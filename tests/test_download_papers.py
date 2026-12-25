"""Offline tests for the past paper downloader."""

from io import BytesIO
from urllib.error import HTTPError, URLError

import pytest

import download_papers as downloader

PDF = b"%PDF-1.7\nexample document\n%%EOF\n"


class Response(BytesIO):
    def __init__(self, content: bytes, length: int | None = None):
        super().__init__(content)
        self.headers = {"Content-Length": str(len(content) if length is None else length)}


def test_year_range():
    assert list(downloader.parse_year_range("18-26")) == list(range(2018, 2027))
    assert list(downloader.parse_year_range("2024 - 2024")) == [2024]
    for value in ("26-18", "2024", "abc", "1900-2000"):
        with pytest.raises(ValueError):
            downloader.parse_year_range(value)


def test_discovery_filters_and_deduplicates():
    page = ("4024_s24_qp_22.pdf 4024_s24_qp_22.pdf 4024_w24_ms_21.pdf "
            "4024_s23_qp_1.pdf 4024_m24_qp_22.pdf 1234_s24_qp_22.pdf "
            "4024_s17_ms_22.pdf 4024_s24_gt_22.pdf")
    assert downloader.discover_files(page, "4024", range(2023, 2025)) == [
        ("4024_s23_qp_1.pdf", 2023), ("4024_s24_qp_22.pdf", 2024),
        ("4024_w24_ms_21.pdf", 2024),
    ]


def test_discovery_from_sitemap_slugs():
    page = ("https://example.test/subject-4024-2018-jun-4024-s18-qp-22-pdf "
            "https://example.test/subject-4024may-june-2020-4024s20ms22pdf")
    assert downloader.discover_files(page, "4024", range(2018, 2021)) == [
        ("4024_s18_qp_22.pdf", 2018), ("4024_s20_ms_22.pdf", 2020),
    ]


def test_download_and_skip(monkeypatch, tmp_path):
    calls = []

    def open_pdf(request, timeout):
        calls.append(request.full_url)
        return Response(PDF)

    monkeypatch.setattr(downloader, "urlopen", open_pdf)
    name = "4024_s24_qp_22.pdf"
    assert downloader.download_file(name, 2024, tmp_path).status == "downloaded"
    assert (tmp_path / "2024" / name).read_bytes() == PDF
    assert downloader.download_file(name, 2024, tmp_path).status == "skipped"
    assert len(calls) == 1
    assert calls[0] == downloader.FILE_URL + name


def test_retry_and_incomplete_response(monkeypatch, tmp_path):
    responses = iter([URLError("temporary"), Response(PDF, len(PDF) + 10), Response(PDF)])

    def open_pdf(request, timeout):
        response = next(responses)
        if isinstance(response, Exception):
            raise response
        return response

    monkeypatch.setattr(downloader, "urlopen", open_pdf)
    monkeypatch.setattr(downloader.time, "sleep", lambda _: None)
    assert downloader.download_file("4024_w24_ms_22.pdf", 2024, tmp_path).status == "downloaded"
    assert not list(tmp_path.rglob("*.part"))


def test_invalid_response_does_not_replace_existing_file(monkeypatch, tmp_path):
    target = tmp_path / "2024" / "4024_s24_qp_22.pdf"
    target.parent.mkdir()
    target.write_bytes(b"incomplete")
    monkeypatch.setattr(downloader, "urlopen", lambda *args, **kwargs: Response(b"<html>error</html>"))
    monkeypatch.setattr(downloader.time, "sleep", lambda _: None)
    assert downloader.download_file(target.name, 2024, tmp_path).status == "failed"
    assert target.read_bytes() == b"incomplete"
    assert not list(tmp_path.rglob("*.part"))


def test_missing_file_is_not_retried(monkeypatch, tmp_path):
    calls = []

    def missing(request, timeout):
        calls.append(request.full_url)
        raise HTTPError(request.full_url, 404, "Not found", {}, None)

    monkeypatch.setattr(downloader, "urlopen", missing)
    assert downloader.download_file("4024_w24_ms_22.pdf", 2024, tmp_path).status == "missing"
    assert len(calls) == 1


def test_index_failure_uses_direct_candidates(monkeypatch, tmp_path):
    def unavailable(*args):
        raise URLError("offline")

    monkeypatch.setattr(downloader, "ROOT", tmp_path)
    monkeypatch.setattr(downloader, "fetch_index", unavailable)
    monkeypatch.setattr(downloader, "candidate_files", lambda subject, years: [("4024_s24_qp_22.pdf", 2024)])
    monkeypatch.setattr(downloader, "download_file", lambda name, year, dest: downloader.Result(name, "skipped"))
    assert downloader.run_download("4024", range(2024, 2025)) == 0
