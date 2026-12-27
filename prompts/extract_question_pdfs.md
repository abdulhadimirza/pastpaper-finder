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

## Shared rules

Assume `tmp/` may be empty at the start of every run. Create any needed
scripts, manifests and working folders for the current run. The source papers
and JSONL files contain the required input data. Use available PDF tools for
text positions, page rendering and PDF writing.

The first pass may produce preliminary PDFs. Do not consider them final until
boundary correction and verification have completed.

- Use the local PDF tools already available. Check the active Python environment for
   `pdfplumber`, `pypdfium2`, `pypdf` and Pillow, or equivalent PDF tools. Prefer
   existing dependencies and avoid downloading papers when local copies suffice.
   If unavailable, check bundled Python runtimes and equivalent local renderers
   before marking a paper partial.
- Detect question starts from the printed numbers and match them in order to the JSONL
   numbers. For these Cambridge papers, numbers are commonly near x=46–53 points at the
   left margin, in bold or a special embedded font. Search through the whole page body,
   including near the bottom. Check the complete sequence; if it fails, inspect the
   source page visually before changing thresholds. Do not treat diagram labels as
   question numbers.
- Set boundaries in page coordinates. A formula or matrix may extend above its
   question number. Inspect objects crossing the proposed top cut and expand it to
   include the entire expression. For a question starting near the top of a new page,
   retain the page body above the number if it belongs to that question. Check for
   continuation content before assigning any strip to the previous question. Avoid
   adding empty strips from the next page. Exclude blank pages, barcodes, publisher
   notices, section headings and instructions such as “Question X starts on page Y”.
- Prefer original vector pages for uninterrupted continuation pages. For shared or
   partial pages, isolate the visible question region. One reliable option is PDFium
   rendering at scale 3 (216 DPI) with `page.render(scale=3, crop=(0, h-bottom, 0, top))`
   for top-down coordinates `top`, `bottom` and page height `h`. Embed the resulting
   image at the original physical size. Preserve color when present. This rasterizes
   boundary pages, so report the trade-off. Do not mutate and reuse a source page's
   crop box across questions. A PDF crop box alone can leave neighboring text accessible.

## Subagent workflow

Each subagent processes exactly one assigned paper. Write only within the assigned
`tmp/<run>/<paper-stem>/attempt-01/` folder, including extracted PDFs and the result
report. Never publish to the final folder. Follow the shared rules above.

1. Treat outputs as preliminary until verified. Before marking a paper validated,
   independently check every question's boundaries against the source. For
   structured questions, check the final answer lines, mark allocations and
   `[Total: N]` labels. Retain the complete labels with a small margin, excluding
   footers. Re-render corrected pages and update the recorded regions to match.
   Automate coordinate and text checks where reliable, and visually inspect
   ambiguous or flagged boundaries at higher resolution.
   Record paper status, question count, actual page coordinates, rasterized page
   count, visual checks, corrections and nonblank checks in the result report.
   Do not silently skip unmatched questions. Report partial or failed status for
   unresolved issues.
2. Check every PDF opens and every page is nonblank. Use lightweight automated
   checks where possible. Visually inspect representative shared pages,
   multi-page questions, diagrams and equations near boundaries where present.
   Inspect flagged boundaries individually. Reuse previews and recheck corrected
   pages at higher resolution as needed.

## Coordinator workflow

1. Create a sorted paper manifest under `tmp/` before spawning subagents. Assign
   each paper to exactly one subagent, providing its full source PDF and matching
   JSONL paths and unique attempt folder. Spawn subagents in parallel for as many
   papers as possible, with no fixed concurrency cap. Track each paper as pending,
   running, validated, partial or failed in the manifest.
2. Independently check each finished result report and its outputs. Audit IDs,
   reported regions against actual PDFs, nonblank pages and structured-question
   totals. Return specific validation errors for correction. Retry in a fresh
   attempt folder only after the previous worker has stopped.
3. Only the coordinator or finalizer publishes to
   `data/<subject>/question_pdfs/`. Check for duplicate IDs and conflicting output
   paths, then publish validated files using separate temporary files and atomic
   replacement after validation succeeds.

## Final verification

- Compare the complete expected ID set against the PDFs in each target folder. Check
  every PDF opens and every page is nonblank. Flag missing, extra or duplicate IDs.
- Use lightweight automated checks where possible. Resolve flagged cuts before
  publication.
- Visually inspect samples from each target subject, including a shared page, a multi-page
  question, a diagram and an equation near a boundary where present. Check the first
  line and end of each sample against the source. Resolve flagged cuts before publication.
- After publication, compare file hashes with the validated staged PDFs.
- Report paper and PDF counts per subject, unresolved errors and any rasterized pages.
