# KDU UniCare AI

UniCare is an unofficial undergraduate support prototype. It offers study suggestions and helps students find KDU resources. Use fictional examples only. It cannot diagnose conditions, verify individual records or provide emergency monitoring.

## Run locally on Windows

Install Python 3.11, Git and Ollama. Start Ollama and open PowerShell in the cloned repository.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
ollama pull qwen2.5:1.5b
ollama pull all-minilm
.\.venv\Scripts\python.exe engine.py
.\Start.cmd
```

Open the local address printed by Streamlit, usually http://localhost:8501. Initial installation and model downloads need internet access. Inference uses the local Ollama API on port 11434. The optional private footer reads the first two lines of student.local.txt. It is excluded from Git.

## How a reply is produced

1. A safety check runs before retrieval. Explicit danger triggers a scripted response using the emergency referral graph. Some ambiguous expressions of distress prompt a direct safety question. Keyword rules can miss risk, misread negation or flag figurative language.
2. Each chat retains displayed messages, a pending clarification and safety follow-up state in memory. Short replies can complete a pending question. New chat clears the state. Ordinary requests do not pass the entire chat history to the model.
3. Six Markdown files in kb contain 17 manually curated passages. Ingestion splits on section headings, normalises whitespace and retains the source, section and two example phrases per resource. The snapshot is local. It does not automatically track changes on KDU websites.
4. Ollama MiniLM embeds each passage and both examples. NumPy ranks matches in memory. Low similarity can lead to clarification. Some unsupported requests, such as requests for personal records, are declined.
5. RDFLib represents concerns and services. A temporary hasConcern relation can boost linked resources before ranking. recommendsResource can add related support. requiresReferral links immediate danger to emergency care. No personal queries are added to the exported graph.
6. Qwen receives evidence and graph links. Linked replies use selected facts for advice and service fields. Checks can retry generation or substitute curated guidance. Open Sources and details to inspect retrieval and fallback traces. The checks do not guarantee factual accuracy.

## Sources and limits

KDU institutional summaries draw on [student services](https://kdu.ac.lk/facilities-for-students/), [library hours](https://library.kdu.ac.lk/administrative_library_staff.php), [mentoring](https://units.kdu.ac.lk/sustainable-development-goals/contributions-view/2023/reduced-inequalities) and [academic accountability policy](https://kdu.ac.lk/wp-content/uploads/2024/06/POLICY-ON-ACADEMIC-ACCOUNTABILITY.pdf#page=9). Other resources include [NHS sleep guidance](https://www.nhs.uk/every-mind-matters/mental-wellbeing-tips/how-to-fall-asleep-faster-and-sleep-better/) and [1990 Suwa Seriya](https://www.1990.lk/). General study tips are illustrative. Check current information with the relevant service.

## Reproduce the checks

```powershell
.\.venv\Scripts\python.exe -m unittest -v test_unicare
.\.venv\Scripts\python.exe evaluate.py
.\.venv\Scripts\python.exe metrics.py
```

Run engine.py after editing kb to regenerate chunks.json and ontology.ttl, then restart Streamlit. The evaluation overwrites results.jsonl, metrics.json and the blank review template. Save any completed human review under a different filename.

The suite has 41 fictional queries and four extra runs without retrieval enrichment. These are development tests, including known problem cases. The target hit count checks routing only. Each paired comparison asks whether an authored link adds its designated resource. The old Precision@2 change from 0.5 to 1.0 was circular because the expected second result was the hand-written link target. It demonstrates rule activation only. It cannot establish improved retrieval quality.

The metrics also count distinct exam responses, record fallback cases and measure the fraction of contiguous five-word reply sequences found in the retrieved sources. Low overlap alone does not establish quality.

## Review status

The previous review.json is an AI-assisted assessment of earlier replies. Its scores must not be attributed to this version. No independent human evaluation has been completed. For a separate review, give a reviewer a copy of human_review_template.csv without the scores or implementation. Mark correctness 1 for a materially accurate and responsive reply and 0 otherwise. Mark faithfulness 1 if every material claim follows from the evidence, 0 if unsupported, or NA for scripted replies without passages. Judge the first and second passages separately for relevance and record omissions. Use unseen student questions and independent relevance judgements before making comparative retrieval claims.
