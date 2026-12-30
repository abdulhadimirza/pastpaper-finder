"""Discover subject syllabuses and build local question collections."""

import argparse
import json
import re
import sys
import tempfile
from datetime import date
from pathlib import Path

import retrieval

ROOT = Path(__file__).resolve().parent
SYLLABUSES = ROOT / "syllabuses"
DATA = ROOT / "data"
PERIOD = re.compile(r"(\d{4})-(\d{4})")


def syllabus_versions(code: str, root: Path = SYLLABUSES) -> dict[str, Path]:
    """Return the dated syllabus files for a subject code."""
    if not code.isascii() or not code.isdigit():
        raise ValueError(f"Invalid subject code: {code}")
    versions = {}
    for path in sorted((root / code).glob("*.json")):
        match = PERIOD.fullmatch(path.stem)
        if match and int(match[1]) <= int(match[2]):
            versions[path.stem] = path
    return versions


def available_subjects(root: Path = SYLLABUSES) -> dict[str, str]:
    """Discover subjects from their syllabus folders."""
    subjects: dict[str, str] = {}
    if not root.is_dir():
        return subjects
    for folder in sorted(root.iterdir()):
        if folder.is_dir() and folder.name.isascii() and folder.name.isdigit():
            versions = syllabus_versions(folder.name, root)
            if versions:
                newest = versions[max(versions)]
                subjects[folder.name] = retrieval.load_syllabus(newest)["syllabus"]
    return subjects


def select_syllabus(code: str, version: str | None = None, *,
                    root: Path = SYLLABUSES, today: date | None = None) -> Path:
    """Select an explicit version or the unique syllabus valid this year."""
    versions = syllabus_versions(code, root)
    if version is not None:
        if version not in versions:
            raise ValueError(f"No syllabus version {version} for subject {code}")
        return versions[version]
    year = (today or date.today()).year
    matches = [path for period, path in versions.items()
               if int(period[:4]) <= year <= int(period[5:])]
    if len(matches) != 1:
        raise ValueError(f"Subject {code} has {len(matches)} syllabuses valid in {year}; "
                         "select one with --syllabus-version")
    return matches[0]



def load_components(code: str, syllabus: retrieval.Syllabus, root: Path) -> retrieval.Questions:
    """Load and validate the component files in deterministic order."""
    if not code.isascii() or not code.isdigit():
        raise ValueError(f"Invalid subject code: {code}")
    folder = root / code
    sources = sorted((folder / "questions").glob("*.jsonl"))
    if not sources:
        raise ValueError(f"No component JSONL files in {folder / 'questions'}")
    questions: retrieval.Questions = {}
    for source in sources:
        if not source.name.startswith(f"{code}_"):
            raise ValueError(f"Unexpected subject in filename: {source.name}")
        for question_id, question in retrieval.load_questions(path=source, syllabus=syllabus).items():
            if question_id in questions:
                raise ValueError(f"Duplicate question ID {question_id} in {source}")
            if not question_id.startswith(source.stem + "_"):
                raise ValueError(f"Question ID {question_id} does not match component {source.stem}")
            questions[question_id] = question
    return questions


def write_questions(output: Path, questions: retrieval.Questions) -> None:
    """Write JSONL through a temporary file in the destination directory."""
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n",
                                         dir=output.parent, delete=False) as stream:
            temporary = Path(stream.name)
            for question in questions.values():
                stream.write(json.dumps(question, ensure_ascii=False) + "\n")
        temporary.replace(output)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def build_questions(code: str, syllabus: retrieval.Syllabus, *,
                    root: Path = DATA, write: bool = True) -> tuple[Path, int]:
    """Validate component files and optionally write a deterministic merged file."""
    questions = load_components(code, syllabus, root)
    output = root / code / "derived" / "questions.jsonl"
    if write:
        write_questions(output, questions)
    return output, len(questions)


def main() -> int:
    """Build or validate a subject's local merged question file."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--subject", required=True)
    parser.add_argument("--syllabus-version")
    parser.add_argument("--check", action="store_true", help="Validate without writing")
    args = parser.parse_args()
    try:
        syllabus = retrieval.load_syllabus(select_syllabus(args.subject, args.syllabus_version))
        output, count = build_questions(args.subject, syllabus, write=not args.check)
    except (OSError, ValueError) as error:
        print(f"Data error: {error}", file=sys.stderr)
        return 1
    print(f"Validated {count} questions" if args.check else f"Wrote {count} questions to {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
