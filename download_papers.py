"""Download CAIE papers and mark schemes from PapaCambridge."""

import http.client
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent
FILE_URL = "https://pastpapers.papacambridge.com/directories/CAIE/CAIE-pastpapers/upload/"
WORKERS = 8


def parse_year_range(value: str) -> range:
    """Parse a single year or an inclusive range of years."""
    match = re.fullmatch(r"\s*([0-9]{2}|[0-9]{4})(?:\s*-\s*([0-9]{2}|[0-9]{4}))?\s*", value)
    if not match:
        raise ValueError("Enter a year or range such as 24 or 18-26.")
    first, last = match.groups()
    start, end = (int(part) + (2000 if len(part) == 2 else 0) for part in (first, last or first))
    if not 1900 <= start <= end <= 2099 or end - start >= 100:
        raise ValueError("Enter an ascending year range shorter than 100 years.")
    return range(start, end + 1)


def parse_numbers(value: str) -> list[int]:
    parts = [part.strip() for part in value.split(",")]
    if not all(re.fullmatch(r"[1-9]", part) for part in parts):
        raise ValueError("Enter comma-separated numbers from 1 to 9.")
    return list(dict.fromkeys(map(int, parts)))


def candidate_files(subject: str, years: range, papers: list[int],
                    variants: list[int]) -> list[tuple[str, int]]:
    return [
        (f"{subject}_{session}{year % 100:02d}_{kind}_{paper}{variant}.pdf", year)
        for year in years
        for session in ("s", "w")
        for kind in ("qp", "ms")
        for paper in papers
        for variant in variants
    ]


def download_file(name: str, year: int, destination: Path) -> bool:
    target = destination / str(year) / name
    if target.is_file():
        return False
    try:
        with urlopen(FILE_URL + name, timeout=25) as response:
            data = response.read()
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return True
    except (OSError, http.client.HTTPException):
        return False


def run_download(subject: str, years: range, papers: list[int], variants: list[int]) -> int:
    destination = ROOT / "data" / subject / "papers"
    files = candidate_files(subject, years, papers, variants)
    print(f"Downloading {len(files)} candidates with {WORKERS} workers.")
    downloaded = 0
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        results = pool.map(lambda item: download_file(item[0], item[1], destination), files)
        for (name, _), success in zip(files, results):
            if success:
                downloaded += 1
                print(f"Downloaded {name}")
    print(f"{downloaded} downloaded, {len(files) - downloaded} skipped.")
    print(f"Destination: {destination}")
    return 0


def main() -> int:
    try:
        subject = input("Subject code (e.g. 4024): ").strip()
        if not re.fullmatch(r"[0-9]{4}", subject):
            raise ValueError("Subject code must contain four digits.")
        years = parse_year_range(input("Year or range (e.g. 24 or 18-26): "))
        papers = parse_numbers(input("Paper numbers (e.g. 1, 2, 4): "))
        variants = parse_numbers(input("Variants [1, 2, 3]: ").strip() or "1, 2, 3")
        return run_download(subject, years, papers, variants)
    except ValueError as error:
        print(f"Input error: {error}", file=sys.stderr)
        return 1
    except (KeyboardInterrupt, EOFError):
        print("\nDownload cancelled.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
