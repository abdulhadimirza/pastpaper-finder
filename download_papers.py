"""Download CAIE question papers and mark schemes from PapaCambridge."""

from __future__ import annotations

import html
import http.client
import os
import re
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from threading import Event
from typing import Literal
from urllib.error import HTTPError, URLError
from urllib.parse import unquote
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
INDEX_URL = "https://pastpapers.papacambridge.com/papers/caie/index.html"
SITEMAP_URL = "https://pastpapers.papacambridge.com/sitemap.xml"
FILE_URL = "https://pastpapers.papacambridge.com/directories/CAIE/CAIE-pastpapers/upload/"
WORKERS = 8
TIMEOUT = 25
RETRIES = 2
FILE_PATTERN = re.compile(r"(?<![\w])([0-9]{4})_([sw])([0-9]{2})_(qp|ms)_([0-9]{1,2})\.pdf(?![\w])", re.IGNORECASE)
SITEMAP_PATTERN = re.compile(
    r"(?<![0-9])([0-9]{4})-?([sw])([0-9]{2})-?(qp|ms)-?([0-9]{1,2})-?pdf", re.IGNORECASE
)


def parse_year_range(value: str) -> range:
    """Parse and validate an inclusive range of examination years.

    Args:
        value: A range such as ``18-26`` or ``2018-2026``. Two digit years
            are interpreted as years in the 2000s.

    Returns:
        A range containing every year from the start through the end.

    Raises:
        ValueError: If the format, order, or span of the years is invalid.
    """
    match = re.fullmatch(r"\s*([0-9]{2}|[0-9]{4})\s*-\s*([0-9]{2}|[0-9]{4})\s*", value)
    if not match:
        raise ValueError("Enter a range such as 18-26 or 2018-2026.")
    years = [int(part) + (2000 if len(part) == 2 else 0) for part in match.groups()]
    if not 1900 <= years[0] <= years[1] <= 2099:
        raise ValueError("Years must be in ascending order between 1900 and 2099.")
    # Filenames contain only two year digits, so ranges must not repeat them.
    if years[1] - years[0] >= 100:
        raise ValueError("Choose a range shorter than 100 years.")
    return range(years[0], years[1] + 1)


def request(url: str) -> Request:
    """Build an HTTP request with the downloader's user agent.

    Args:
        url: The URL to request.

    Returns:
        A urllib request ready to pass to ``urlopen``.
    """
    return Request(url, headers={"User-Agent": "PastPaperDownloader/1.0 (Python urllib)"})


def discover_files(page: str, subject: str, years: range) -> list[tuple[str, int]]:
    """Extract matching question paper and mark scheme filenames from an index.

    Recognizes filenames and sitemap slugs, including older one digit variants.
    Duplicate entries are removed.

    Args:
        page: HTML or XML text containing source filenames or sitemap slugs.
        subject: The four digit CAIE subject code to select.
        years: The examination years to include.

    Returns:
        Filename and year pairs sorted by year and filename.
    """
    found: dict[str, int] = {}
    by_suffix = {year % 100: year for year in years}
    text = unquote(html.unescape(page))
    for match in (*FILE_PATTERN.finditer(text), *SITEMAP_PATTERN.finditer(text)):
        code, session, yy, kind, variant = match.groups()
        year = by_suffix.get(int(yy))
        if code == subject and year is not None:
            name = f"{code}_{session.lower()}{yy}_{kind.lower()}_{variant}.pdf"
            found[name] = year
    return sorted(found.items(), key=lambda item: (item[1], item[0]))


def candidate_files(subject: str, years: range) -> list[tuple[str, int]]:
    """Generate possible filenames for direct checks when an index lacks entries.

    Common variants are listed first, followed by the remaining numeric suffixes.

    Args:
        subject: The four digit CAIE subject code.
        years: The examination years to check.

    Returns:
        Filename and year pairs for both sessions and both file types. The
        filenames are candidates and may not exist on the server.
    """
    common = [f"{paper}{variant}" for paper in range(1, 10) for variant in range(1, 4)]
    variants = list(dict.fromkeys(common + [str(n) for n in range(10)] + [f"{n:02d}" for n in range(100)]))
    return [(f"{subject}_{session}{year % 100:02d}_{kind}_{variant}.pdf", year)
            for year in years for session in ("s", "w")
            for kind in ("qp", "ms") for variant in variants]


def is_pdf(path: Path) -> bool:
    """Check whether a file has a PDF header and end marker.

    Args:
        path: The local file to inspect.

    Returns:
        True if both markers are present, or False if they are absent or the
        file cannot be read. This check does not fully validate PDF contents.
    """
    try:
        with path.open("rb") as file:
            if b"%PDF-" not in file.read(1024):
                return False
            file.seek(0, os.SEEK_END)
            file.seek(max(0, file.tell() - 4096))
            return b"%%EOF" in file.read()
    except OSError:
        return False


DownloadStatus = Literal["downloaded", "skipped", "missing", "failed"]


@dataclass(frozen=True)
class Result:
    """Record the outcome of checking or downloading one PDF.

    Attributes:
        name: The source filename.
        status: Whether the file was downloaded, skipped, missing, or failed.
        detail: An optional explanation of a failure.
    """

    name: str
    status: DownloadStatus
    detail: str = ""


def download_file(name: str, year: int, destination: Path) -> Result:
    """Download one paper or mark scheme while preserving valid local files.

    The download is written to a temporary file, checked for PDF markers, and
    moved into place. Temporary failures are retried up to the configured limit.

    Args:
        name: The source PDF filename, such as ``4024_s24_qp_22.pdf``.
        year: The full examination year used for the output folder.
        destination: The papers directory containing the year folders.

    Returns:
        A result containing the filename, download status, and any failure detail.
    """
    target = destination / str(year) / name
    if is_pdf(target):
        return Result(name, "skipped")
    for attempt in range(RETRIES + 1):
        temporary: Path | None = None
        try:
            with urlopen(request(FILE_URL + name), timeout=TIMEOUT) as response:
                target.parent.mkdir(parents=True, exist_ok=True)
                with tempfile.NamedTemporaryFile(dir=target.parent, suffix=".part", delete=False) as file:
                    temporary = Path(file.name)
                    size = 0
                    while chunk := response.read(128 * 1024):
                        file.write(chunk)
                        size += len(chunk)
                length = response.headers.get("Content-Length")
                if length is not None and size != int(length):
                    raise ValueError("Incomplete response")
            if not is_pdf(temporary):
                raise ValueError("Response is not a complete PDF")
            os.replace(temporary, target)
            return Result(name, "downloaded")
        except HTTPError as error:
            if error.code in (404, 410):
                return Result(name, "missing")
            retry = error.code == 429 or 500 <= error.code < 600
            detail = f"HTTP {error.code}"
        except (URLError, TimeoutError, ConnectionError, OSError, ValueError, http.client.HTTPException) as error:
            retry = True
            detail = str(error)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
        if not retry or attempt == RETRIES:
            return Result(name, "failed", detail)
        time.sleep(2 ** attempt)
    return Result(name, "failed", "Retry limit reached")


def fetch_index(url: str = INDEX_URL) -> str:
    """Fetch an index or sitemap and decode its contents as UTF-8.

    Args:
        url: The index or sitemap URL to fetch. Defaults to the CAIE index.

    Returns:
        The decoded page text.

    Raises:
        ValueError: If the response exceeds the index size limit.
        OSError: If the request or response read fails.
    """
    with urlopen(request(url), timeout=10) as response:
        data = response.read(128 * 1024 * 1024 + 1)
        if len(data) > 128 * 1024 * 1024:
            raise ValueError("CAIE index exceeds the size limit")
        return data.decode("utf-8", errors="replace")


def run_download(subject: str, years: range) -> int:
    """Discover and download the requested papers concurrently.

    Check the CAIE index and sitemap first, then probe possible filenames for
    years without entries. Print progress and a summary of the results.

    Args:
        subject: The four digit CAIE subject code.
        years: The inclusive set of examination years to download.

    Returns:
        Zero if at least one file was downloaded or skipped and none failed.
        One if a download failed or no files were found.
    """
    destination = ROOT / "data" / subject / "papers"
    print("Checking the PapaCambridge CAIE index...", flush=True)
    try:
        page = fetch_index()
    except (OSError, ValueError, http.client.HTTPException) as error:
        print(f"Index unavailable ({error}); checking direct URLs instead.", file=sys.stderr)
        page = ""
    files = discover_files(page, subject, years)
    probing = not files
    if probing:
        try:
            print("Checking the public sitemap...", flush=True)
            files = discover_files(fetch_index(SITEMAP_URL), subject, years)
        except (OSError, ValueError, http.client.HTTPException) as error:
            print(f"Sitemap unavailable ({error}).", file=sys.stderr)
        # The sitemap can be older than the actual files. Probe years it does not cover.
        covered = {year for _, year in files}
        missing_years = [year for year in years if year not in covered]
        if missing_years:
            print("Checking possible filenames directly for years absent from the sitemap.", flush=True)
            for year in missing_years:
                files.extend(candidate_files(subject, range(year, year + 1)))
    print(f"Checking {len(files)} files with up to {WORKERS} concurrent requests.", flush=True)
    counts: dict[DownloadStatus, int] = {"downloaded": 0, "skipped": 0, "missing": 0, "failed": 0}
    stop = Event()

    def check(name: str, year: int) -> Result | None:
        """Download a candidate unless direct checks have been stopped.

        Args:
            name: The candidate PDF filename.
            year: The examination year for the output folder.

        Returns:
            The download result, or None if the stop event was set.
        """
        if stop.is_set():
            return None
        return download_file(name, year, destination)

    consecutive_failures = 0
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        futures = [pool.submit(check, name, year) for name, year in files]
        for future in as_completed(futures):
            result = future.result()
            if result is None:
                continue
            counts[result.status] += 1
            systemic = result.status == "failed" and (
                result.detail in ("HTTP 403", "HTTP 401", "HTTP 429")
                or "getaddrinfo" in result.detail.lower()
                or "name or service not known" in result.detail.lower()
            )
            consecutive_failures = consecutive_failures + 1 if systemic else 0
            if probing and consecutive_failures >= WORKERS and not stop.is_set():
                stop.set()
                print("Stopping direct checks after repeated failures. Check your connection or site access.", file=sys.stderr)
            if result.status != "missing":
                print(f"{result.status}: {result.name}" + (f" ({result.detail})" if result.detail else ""))
    print(", ".join(f"{count} {status}" for status, count in counts.items()))
    print(f"Destination: {destination}")
    return 1 if counts["failed"] or not (counts["downloaded"] or counts["skipped"]) else 0


def main() -> int:
    """Prompt for the subject and years, then run the downloader.

    Returns:
        The process exit code, with 1 for an input or download error and 130
        when the user cancels or input ends.
    """
    try:
        subject = input("Subject code (e.g. 4024): ").strip()
        if not re.fullmatch(r"[0-9]{4}", subject):
            raise ValueError("Subject code must contain four digits.")
        years = parse_year_range(input("Year range (e.g. 18-26): "))
        return run_download(subject, years)
    except (ValueError, OSError, URLError) as error:
        print(f"Download error: {error}", file=sys.stderr)
        return 1
    except (KeyboardInterrupt, EOFError):
        print("\nDownload cancelled.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
