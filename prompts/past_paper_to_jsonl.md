# Past paper to JSONL prompt

Convert the supplied past paper into a JSONL question dataset for a student practice retrieval app. The app uses question text, skills and solution steps to retrieve questions that address a student's weaknesses.

## Inputs

- The question paper
- The matching mark scheme, if available
- The subject and paper number
- The target detailed syllabus Markdown file and applicable topic numbers
- The selected paper settings for skills and solution_steps
- An assigned temporary output folder, if working as a subagent

Read every question page, including diagrams, graphs and tables. Use the detailed syllabus to identify skills when required and classify coverage for every question. Restrict syllabus references to the target paper's topics and their subtopics.

Include the fields below only when enabled for the paper. Always include id, year, paper, variant, question_number and question_text. Omit disabled fields entirely. Do not emit empty arrays or placeholder coverage.

## Extract questions

- Create one record per printed numbered question. Keep all lettered and roman-numeral parts together, in order, with their labels and instructions.
- Include shared context needed to answer the question. Exclude cover pages, blank pages and general exam instructions.
- Transcribe the full question accurately, including notation, units, values, precision requirements and all multiple-choice options.
- Use clear plain text notation, such as `x^2` or `H2O` where appropriate.
- Preserve meaningful line breaks using JSON escapes (`\n`).
- Check question boundaries against the paper. Numbered statements within a question are not separate questions.
- Determine the expected question count from the actual paper. Do not
  assume a fixed count or count subparts separately.
- Include continuation text and figures for questions spanning pages.
- Preserve apparent source errors verbatim. Explain any ambiguity separately
  rather than silently correcting the question.

## Diagrams, graphs and tables

- Put diagram descriptions directly in `question_text` where they appear, using `[Diagram: ...]`.
- Describe visible labels, connections, relative positions, marked equalities, angles, shading and given measurements.
- For graphs, describe axes, units, scales, plotted features, intercepts and endpoints as shown.
- For tables, preserve headers and entries with clear row and column associations.
- Describe multiple-choice diagrams individually, retaining their option labels.
- Distinguish explicitly marked facts from approximate visual positions. Never invent measurements or infer unmarked properties.
- Do not include answers or solution hints in diagram descriptions.
- If text extraction loses notation, diagrams or layout, inspect the rendered page before transcribing.
- Check that diagram descriptions contain enough information to answer the
  question without seeing the original image.
- If content remains unreadable after visual inspection, omit the affected record and report its question number and missing information separately. Mark the paper as partial.

## Output schema

Use these keys according to the paper settings above.

- `id` is a unique string in the format
  `<syllabus>_<session><year>_qp_<paper><variant>_Q<question>`.
  Read identifiers from the paper or filename. Use `m` for February/March,
  `s` for May/June and `w` for October/November.
- `year` is the examination year as an integer.
- `paper` is the integer paper number.
- `variant` is the second digit of the paper code as an integer.
- `question_number` is the printed question number, as an integer or string.
- `question_text` is the full prompt with embedded diagram descriptions.
- `skills` is a nonempty array of short, specific skills actually tested
  across the question's parts. Avoid generic labels.
- `solution_steps` is a nonempty array of concise, correct guidance for
  all parts. Label parts where useful. Include calculations, final answers
  or expected reasoning and marking points. For multiple-choice questions,
  explain why the correct option is correct. An answer letter alone is
  insufficient.
- `syllabus_coverage` is an object keyed by the target syllabus version
  from the Markdown filename. Its value contains `status` and, when
  required, `reason`.
  Extract only the year range for the key, such as `2026-2028` from
  `2026-2028-detailed.md`.

When solution_steps is enabled, use the mark scheme to check answers independently. If identifiers are missing, report what is needed instead of guessing.

## Syllabus coverage

Always classify each numbered question against the supplied target syllabus sections for this paper. Check every subpart and the required methods and depth against the detailed objectives.

- `included` if all parts are within scope. Omit `reason`.
- `partial` if some parts are outside scope.
- `excluded` if all parts are outside scope.
- `uncertain` if the syllabus evidence is insufficient.

For every status except `included`, provide a nonempty `reason` identifying the relevant parts and syllabus limitation or uncertainty.

Do not default questions to `included` without checking the objectives. Preserve the complete question and solution regardless of coverage status.

## Validate and deliver

- Reconcile question numbers against the printed paper.
- Check every question, diagram and table against its source.
- When solutions are enabled, check them against the mark scheme and independently verify reasoning.
- Check every multiple-choice option against the paper. When solutions are enabled,
  confirm that the explained answer matches the mark scheme's option letter.
- Check IDs for uniqueness and agreement with the paper identifiers.
- Check required fields and nonempty arrays for enabled skills and solution steps.
- Confirm disabled fields are absent.
- Check coverage keys, statuses and reasons.
- Write UTF-8 JSONL with one complete JSON object per line, no surrounding
  array, no blank lines and no Markdown fences.
- Write the complete file once. Never append to an existing output.
- If assigned a temporary folder, write the candidate JSONL and all
  intermediate files only inside that folder. Do not modify shared outputs
  or another worker's files.
- Read the saved JSONL back and parse every line to verify the final file.
- Name the JSONL using the question paper's filename stem.
- Save `validation.json` alongside the candidate JSONL when working in an
  assigned temporary folder. Use the format below.

```json
{
  "status": "complete",
  "source": "<question-paper-filename>",
  "source_questions": 3,
  "records": 3,
  "unique_ids": 3,
  "missing_question_numbers": [],
  "unresolved_issues": []
}
```

Replace the example values with the actual filename and counts. Use
`complete`, `partial` or `failed` for `status`. Mark the paper complete
only when all printed questions are accounted for and validation has passed.
Record any unresolved diagram, solution or syllabus issues in
`unresolved_issues`.

If file creation is unavailable, return the JSONL in a single code block. If it exceeds the output limit, provide numbered consecutive chunks and state where to continue.

Report separately from the JSONL

- Output path, if saved
- Record count and unique ID count
- Missing question numbers
- Any unresolved diagram, solution or syllabus issues
- Status as complete, partial or failed

Keep warnings and reports outside the JSONL.
