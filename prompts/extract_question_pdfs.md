# Extract question PDFs

Target subjects: <comma-separated subject codes>

For each target subject, extract every complete question from each local question paper into
`data/<subject>/question_pdfs/<question-id>.pdf`.

## Inputs and naming

- Inventory `data/<subject>/papers/**/*_qp_*.pdf` recursively. Exclude mark schemes.
- Match each paper to `data/<subject>/questions/<paper-stem>.jsonl`. Read each record's
  `question_number` and `id`. Use the ID verbatim as the output filename. If no ID is
  available, use `<paper-stem>_Q<number>` and report the missing metadata.
- Keep all subparts, diagrams, tables, answer spaces and continuation pages together.
  Exclude covers, formula sheets, blank pages and neighboring questions. Leave source
  papers and JSONL files unchanged.

## Processing

### Reuse the local helpers when present

If present, inspect `tmp/extract_question_pdf.py` and `tmp/qp_extract/` for reusable
helpers (`make_manifest.py`, `finalize.py`, `verify.py`). These are optional
temporary artifacts. Check their subject lists, paths and platform dependencies before
reuse. Adapt them to the requested subjects and use a fresh run directory. If absent,
implement the workflow below with the available tools.

For helpers with the same interface, use the following command sequence. Replace
`<python>` with the available Python executable and other placeholders with actual
paths. Run extraction once per paper through the bounded subagent pool. Run
finalization after all boundary reports succeed, then verify the outputs.

```text
<python> -c "import pdfplumber, pypdfium2, pypdf, PIL"
<python> <manifest-helper>
<python> <extraction-helper> <paper-path> --work <run-directory>/<paper-stem>
<python> <finalization-helper> --workers 4
<python> <verification-helper>
```

The first pass may produce preliminary PDFs. Do not consider them final until
boundary correction and verification have completed.

### Workflow

1. Create a sorted paper manifest under `tmp/`. Process one paper per subagent, using
   `tmp/<run>/<paper-stem>/` for that agent's temporary files and result report. Keep a
   bounded number of agents/PDF processes active (start with 4–8), and dispatch the next
   paper as each finishes. Do not launch all PDF processes at once. If subagents are
   unavailable, use a bounded local worker pool.
2. Use the local PDF tools already available. Check the active Python environment for
   `pdfplumber`, `pypdfium2`, `pypdf` and Pillow, or equivalent PDF tools. Prefer
   existing dependencies and avoid downloading papers when local copies suffice.
3. Detect question starts from the printed numbers and match them in order to the JSONL
   numbers. For these Cambridge papers, numbers are commonly near x=46–53 points at the
   left margin, in bold or a special embedded font. Search through the whole page body,
   including near the bottom. Check the complete sequence; if it fails, inspect the
   source page visually before changing thresholds. Do not treat diagram labels as
   question numbers.
4. Set boundaries in page coordinates. A formula or matrix may extend above its
   question number. Inspect objects crossing the proposed top cut and expand it to
   include the entire expression. For a question starting near the top of a new page,
   retain the page body above the number if it belongs to that question. Check for
   continuation content before assigning any strip to the previous question. Avoid
   adding empty strips from the next page.
5. Prefer original vector pages for uninterrupted continuation pages. For shared or
   partial pages, isolate the visible question region. One reliable option is PDFium
   rendering at scale 3 (216 DPI) with `page.render(scale=3, crop=(0, h-bottom, 0, top))`
   for top-down coordinates `top`, `bottom` and page height `h`. Embed the resulting
   image at the original physical size. Preserve color when present. This rasterizes
   boundary pages, so report the trade-off. Do not mutate and reuse a source page's
   crop box across questions. A PDF crop box alone can leave neighboring text accessible.
6. Write each output only after its boundaries are validated. Record paper status and
   question count in the paper's work folder. Retry failures individually after
   inspecting the cause. Do not silently skip unmatched questions.

## Verification

- Compare the complete expected ID set against the PDFs in each target folder. Check
  every PDF opens and has at least one nonblank page. Flag missing, extra or duplicate IDs.
- Visually inspect samples from both subjects, including a shared page, a multi-page
  question, a diagram and an equation near a boundary. Check the first line and the end
  of each sample against the source. Fix and recheck any clipping or neighboring content.
- Report paper and PDF counts per subject, unresolved errors and any rasterized pages.
