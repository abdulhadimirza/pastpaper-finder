<path/to/papers>
(Corresponding mark schemes are in the same folders as the papers. Replace qp with ms.)

<path/to/target-syllabus-detailed.md>
<subject and paper settings: topic numbers and enabled fields>
<path/to/temporary-folder>
prompts/past_paper_to_jsonl.md
<path/to/questions/folder>

Process every paper using the conversion prompt and target syllabus.

- Build a manifest of all papers before spawning subagents.
- Assign each paper to exactly one subagent, with its full source path,
  matching mark scheme, target syllabus path, paper settings and conversion prompt path.
- Give each subagent a unique temporary folder for its assigned paper.
- Use a unique staging folder per paper and attempt. Never reuse an
  unfinished attempt's output as a completed result.
- Subagents must write outputs only in their assigned temporary folders.
- Track each paper as pending, running, validated, partial or failed.
- Publish only after the subagent has finished and its validation report
  indicates complete.
- Independently validate the saved JSONL against the source identifiers,
  printed question count and required schema before publishing.
- If validation fails, return the specific errors for correction.
  Do not publish partial or invalid files.
- Retry failed or partial papers after their previous subagent has stopped.
- Keep the manifest updated as each paper is published. On resumption,
  revalidate existing outputs before deciding which papers to skip.
- Before finishing, reconcile the manifest against all source papers.

Deliver one .jsonl file per paper in the flat questions folder.
Use the same filename stem as the question paper.
