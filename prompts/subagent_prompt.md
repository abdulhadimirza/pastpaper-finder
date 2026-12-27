<path/to/papers>
(Corresponding mark schemes are in the same folders as the papers. Replace qp with ms.)

<path/to/target-syllabus-detailed.md>
<path/to/temporary-folder>
prompts/past_paper_to_jsonl.md
<path/to/questions/folder>

Process every paper using the conversion prompt and target syllabus.

- Build a manifest of all papers before spawning subagents.
- Assign each paper to exactly one subagent, with its full source path,
  matching mark scheme, target syllabus path and conversion prompt path.
- Give each subagent a unique temporary folder for its assigned paper.
- Subagents must write outputs only in their assigned temporary folders.
- Track each paper as pending, running, validated, partial or failed.
- Validate each output before moving it to the questions folder.
- Retry failed or partial papers after their previous subagent has stopped.
- Before finishing, reconcile the manifest against all source papers.

Deliver one .jsonl file per paper in the flat questions folder.
Use the same filename stem as the question paper.