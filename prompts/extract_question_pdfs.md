data/<subject>/questions
data/<subject>/papers
data/<subject>/question_pdfs

Target subjects: <comma-separated subject codes>

Task:

For each of the target subjects, for each paper (qp), extract every full question and place it in a separate PDF in the corresponding question_pdfs folder, with the name of the PDF being the ID of that question in the corresponding questions/ folder (or <paper-pdf-name>_Q<number>).

Process every paper in parallel in a subagent. Spawn as many subagents as possible at one time for fastest parallel processing.

If no subagents are available to process EVERY paper in parallel, then once a subagent finishes, start a new one for the next paper.

The temporary files of each subagent should be in the tmp/ directory in its own independent subfolder.