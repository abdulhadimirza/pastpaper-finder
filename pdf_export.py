"""Validate, assemble and number question PDFs."""

from dataclasses import dataclass

from question_data import Question


@dataclass
class PDFExport:
    """Result of merging question PDFs."""

    path: str | None
    included: list[str]
    skipped: list[str]


def _write_reference_index(writer, entries: list[tuple[str, int]], rows_per_page: int) -> None:
    """Add index pages to a writer, using the final worksheet page numbers."""
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

    index_pages = (len(entries) + rows_per_page - 1) // rows_per_page
    next_page = index_pages + 1
    for start in range(0, len(entries), rows_per_page):
        page = writer.add_blank_page(width=595.28, height=841.89)  # A4 in PDF points
        font = DictionaryObject({
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Courier"),
            NameObject("/Encoding"): NameObject("/WinAnsiEncoding"),
        })
        page[NameObject("/Resources")] = DictionaryObject({
            NameObject("/Font"): DictionaryObject({NameObject("/F1"): writer._add_object(font)})
        })

        def line(text: str, y: int, size: float) -> str:
            # Courier has a fixed width of 0.6 em. Fit long IDs within the margins.
            size = min(size, 511 / (0.6 * max(len(text), 1)))
            encoded = text.encode("cp1252", errors="replace").hex()
            return f"BT /F1 {size:.3f} Tf 42 {y} Td <{encoded}> Tj ET\n"

        commands = [line("Worksheet reference index", 798, 16)]
        for offset, (question_id, count) in enumerate(entries[start:start + rows_per_page]):
            number = start + offset + 1
            pages = f"Page {next_page}" if count == 1 else f"Pages {next_page}–{next_page + count - 1}"
            commands.append(line(f"Question {number} | {question_id} | {pages}", 758 - offset * 18, 10))
            next_page += count
        content = DecodedStreamObject()
        content.set_data("".join(commands).encode("ascii"))
        page[NameObject("/Contents")] = writer._add_object(content)


def _number_pdf_pages(writer) -> None:
    """Stamp numbers at the visible bottom-right of every assembled page."""
    from pypdf import PageObject, Transformation
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

    font = DictionaryObject({
        NameObject("/Type"): NameObject("/Font"),
        NameObject("/Subtype"): NameObject("/Type1"),
        NameObject("/BaseFont"): NameObject("/Helvetica"),
    })
    for number, page in enumerate(writer.pages, 1):
        box = page.cropbox
        left, bottom = float(box.left), float(box.bottom)
        width, height = float(box.width), float(box.height)
        rotation = page.rotation % 360
        display_width, display_height = (height, width) if rotation in (90, 270) else (width, height)
        # Map the displayed page coordinates back to the original page coordinates.
        transforms = {
            0: (1, 0, 0, 1, left, bottom),
            90: (0, 1, -1, 0, left + width, bottom),
            180: (-1, 0, 0, -1, left + width, bottom + height),
            270: (0, -1, 1, 0, left, bottom + height),
        }
        overlay = PageObject.create_blank_page(width=display_width, height=display_height)
        overlay[NameObject("/Resources")] = DictionaryObject({
            NameObject("/Font"): DictionaryObject({NameObject("/PageNumberFont"): font})
        })
        # Helvetica digits are 556 units wide per 1000 units of font size.
        label = str(number)
        x = display_width - 5 - len(label) * 8 * 0.556
        content = DecodedStreamObject()
        content.set_data(f"q 0 g BT /PageNumberFont 8 Tf 1 0 0 1 {x:.4f} 5 Tm ({label}) Tj ET Q\n".encode("ascii"))
        overlay[NameObject("/Contents")] = content
        page.merge_transformed_page(overlay, Transformation(transforms[rotation]))


def export_question_pdf(*, questions: list[Question], pdf_dir: str, output_path: str,
                        overwrite: bool = False) -> PDFExport:
    """Prepend a reference index to available question PDFs in selection order."""
    from io import BytesIO
    from pathlib import Path

    from pypdf import PdfReader, PdfWriter
    from pypdf.errors import PyPdfError

    folder = Path(pdf_dir)
    destination = Path(output_path)
    included: list[str] = []
    skipped: list[str] = []
    validated: list[tuple[str, BytesIO, int]] = []
    for question in questions:
        question_id = question["id"]
        if not question_id or "/" in question_id or "\\" in question_id or question_id in {".", ".."}:
            skipped.append(question_id)
            continue
        try:
            reader = PdfReader(BytesIO((folder / f"{question_id}.pdf").read_bytes()))
            if reader.is_encrypted or not len(reader.pages):
                skipped.append(question_id)
                continue
            # Validate each source before adding it to the combined document.
            single = PdfWriter()
            single.append(reader)
            buffer = BytesIO()
            single.write(buffer)
            buffer.seek(0)
            count = len(PdfReader(buffer).pages)
        except (OSError, ValueError, PyPdfError):
            skipped.append(question_id)
            continue
        included.append(question_id)
        validated.append((question_id, buffer, count))
    if not included:
        return PDFExport(None, included, skipped)
    writer = PdfWriter()
    _write_reference_index(writer, [(question_id, count) for question_id, _, count in validated], rows_per_page=36)
    for _, buffer, _ in validated:
        buffer.seek(0)
        writer.append(PdfReader(buffer))
    _number_pdf_pages(writer)
    if overwrite and destination.exists() and (
        destination.resolve().parent == folder.resolve()
        or any(destination.samefile(source) for source in folder.glob("*.pdf") if source.is_file())
    ):
        raise ValueError("Output cannot overwrite a source PDF in the question directory.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    if overwrite:
        stream = destination.open("wb")
    else:
        original = destination
        number = 0
        while True:
            try:
                stream = destination.open("xb")
                break
            except FileExistsError:
                number += 1
                destination = original.with_name(f"{original.stem} ({number}){original.suffix}")
    with stream:
        writer.write(stream)
    return PDFExport(str(destination), included, skipped)
