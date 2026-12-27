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

Assume `tmp/` may be empty at the start of every run. Create any needed
scripts, manifests and working folders for the current run. The source papers
and JSONL files contain the required input data. Use available PDF tools for
text positions, page rendering and PDF writing.

The first pass may produce preliminary PDFs. Do not consider them final until
boundary correction and verification have completed.

### Workflow

1. Create a sorted paper manifest under `tmp/` before spawning subagents. Assign
   each paper to exactly one subagent, providing its full source PDF and matching
   JSONL paths. Spawn subagents in parallel for as many papers as possible,
   with no fixed concurrency cap. Give each subagent a unique
   `tmp/<run>/<paper-stem>/attempt-01/` folder for temporary files, extracted
   PDFs and its result report. Source files are read-only. Subagents must write
   only within their assigned folder and must never publish to the final folder.
   Track each paper as pending, running, validated, partial or failed in the
   manifest. Publish only after its subagent has finished and the coordinator
   has independently checked the result report and validated outputs.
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
   inspecting the cause, using a fresh attempt folder after the previous worker
   has stopped. Return specific validation errors to the retrying subagent.
   Do not silently skip unmatched questions.
   Only the coordinator or finalizer publishes to
   `data/<subject>/question_pdfs/`. After workers finish, check for duplicate IDs
   and conflicting output paths, then publish validated files. Use separate
   temporary files for publication and replace each destination only after
   validation succeeds.

## Verification

- Compare the complete expected ID set against the PDFs in each target folder. Check
  every PDF opens and has at least one nonblank page. Flag missing, extra or duplicate IDs.
- Visually inspect samples from each target subject, including a shared page, a multi-page
  question, a diagram and an equation near a boundary. Check the first line and the end
  of each sample against the source. Fix and recheck any clipping or neighboring content.
- Report paper and PDF counts per subject, unresolved errors and any rasterized pages.
