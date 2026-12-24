# Past paper to JSONL prompt

Copy the prompt below into an AI chat and attach the past paper PDF and the
matching Cambridge syllabus JSON from `syllabuses/`. Attach the matching mark
scheme if available.

---

Convert the attached past paper into a JSONL question dataset for a student
practice retrieval app. The app uses topics, skills and solution steps to find
questions that address a student's weaknesses. Read every page, including
diagrams, graphs and tables. Use the attached syllabus JSON as the authority for
topic IDs, names, parent relationships and paper numbers.

## Extract questions

- Create one record per numbered question. Keep all its lettered or roman-numeral
  parts together, in order, with their labels and instructions. Include necessary
  shared context. Exclude cover pages, blank pages and general exam instructions.
- Transcribe the full question accurately, including subject notation, units,
  tables, given values and requested precision where applicable. Use clear
  plain text notation, such as `x^2` or `H2O` where appropriate. Preserve meaningful
  line breaks with JSON escapes (`\n`).
- Put diagram descriptions directly in `question_text` where the diagram appears,
  using `[Diagram: ...]`. Describe the exact visible structure so an LLM can
  reconstruct the relationships. Include labels, connections, relative
  positions, marked equal lengths or angles, parallel lines, right-angle
  marks, shading, and all given measurements with units where applicable.
- For graphs, describe axes, units, scales, plotted points, curves, intercepts,
  open or closed endpoints and labelled features as shown. For tables, preserve
  headers and entries with clear row and column associations. Describe
  explicitly marked facts and distinguish them from approximate visual
  placement. Never invent measurements or infer unmarked properties from
  appearance. Do not include answers or solution hints in diagram descriptions.
- If a page or diagram is unreadable, inspect it again if possible. If still
  unreadable, report the question and missing information separately and omit
  its record rather than guessing.

## Output schema

Use exactly these keys in every JSON object.

- `id` is a unique string in the format
  `<syllabus>_<session><year>_qp_<paper><variant>_Q<question>`, for example
  `4024_s26_qp_22_Q2`. Here `4024` is the syllabus code, `s26` is the
  May/June 2026 session, `22` is paper 2 variant 2, and `Q2` is question 2.
  Use `m` for February/March, `s` for May/June and `w` for October/November.
  Read the actual identifiers from the paper or filename. If any are missing,
  report what is needed to construct the ID instead of guessing.
- `year` is the examination year as an integer.
- `paper` is the integer paper number listed in the syllabus. Do not confuse
  it with a variant number.
- `question_number` is the printed question number, as an integer or string.
- `question_text` is the full prompt with embedded diagram descriptions.
- `topics` is a nonempty array of syllabus topic ID strings.
- `subtopics` is a nonempty array of the specific syllabus subtopic ID strings
  tested across the question's parts.
- `topic_names` is the array of exact syllabus names corresponding to
  `topics`, in the same order.
- `subtopic_names` is the array of exact syllabus names corresponding to
  `subtopics`, in the same order.
- `skills` is a nonempty array of short, specific skills needed to answer the
  question, such as `"balancing chemical equations"` or `"evaluating source reliability"`.
  Choose skills that will help match student weaknesses.
- `solution_steps` is a nonempty array of concise, correct guidance for all
  parts, labelled by part where useful. Include calculations and final answers
  where applicable, or expected reasoning and marking points for written answers.
  Use the mark scheme if attached and check the answer independently.

Select only topics actually tested. Include the parent topic of every selected
subtopic, with no duplicate IDs. Use the syllabus's exact names and IDs as
strings, including IDs such as `"2.10"`. Check that every name matches its ID.

## Example record

This maths example illustrates the format. Use the actual PDF contents and
the attached syllabus for the selected subject.

~~~json
{"id":"4024_s26_qp_22_Q2","year":2026,"paper":2,"question_number":2,"question_text":"Triangle ABC is shown below.\n[Diagram: AB and AC have matching tick marks. Angle BAC is labelled 40 degrees. B and C are joined by the base BC.]\nFind angle ABC.","topics":["4"],"subtopics":["4.6"],"topic_names":["Geometry"],"subtopic_names":["Angles"],"skills":["angles in an isosceles triangle"],"solution_steps":["AB = AC, so angles ABC and BCA are equal.","Subtract 40 degrees from 180 degrees.","Divide 140 degrees by 2 to get 70 degrees."]}
~~~

## Validate and deliver

Check every numbered question against the PDF, every diagram against its image,
all IDs for uniqueness, and all taxonomy labels against the attached syllabus.
Ensure each record parses as JSON and contains all required fields. Write UTF-8
JSONL with one complete JSON object per line, no surrounding array, no blank
lines and no Markdown fences.

If file creation is available, provide a downloadable `.jsonl` file named after
the paper. Otherwise return the JSONL in a single code block for saving. If it
exceeds the output limit, provide numbered consecutive chunks and state where
to continue. Keep any warnings or missing-question report outside the file or
code block. Report how many records were produced and any omitted questions.
