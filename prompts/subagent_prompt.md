<path/to/papers>
(Corresponding mark schemes are in the same folders as the papers. Replace qp with ms.)
<path/to/target-syllabus-detailed.md>
tmp/
prompts/past_paper_to_jsonl.md

Process each paper using the prompt and matching syllabus. Spawn subagents to
process papers in parallel, giving each one the same target detailed Markdown path and a separate
temporary subfolder under tmp/.

If no subagents are available to process EVERY paper in parallel, then once a subagent finishes, start a new one for the next paper.

Every paper will have its separate .jsonl file with the name same as the name of the paper, and place it in a flat file structure in the following folder:
<path/to/questions/folder>