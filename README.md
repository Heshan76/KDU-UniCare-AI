# UniCare AI | KDU student prototype
Windows: py -3.11 -m venv .venv then .venv\Scripts\python -m pip install -r requirements.txt
Run ollama pull all-minilm and ollama pull qwen2.5:1.5b. Keep Ollama running. Double-click Start.cmd.
Run .venv\Scripts\python engine.py to export the RDF graph.
Six manually curated single-passage records in engine.py. KDU pages are linked in the interface. Original study suggestions are illustrative and require review. No university endorsement.
MiniLM embeddings are indexed in RAM. The chat searches every passage and its example phrases using cosine similarity. The best matching passages are selected before RDF links add related resources. Use answer(q, ontology=False) for a baseline. Expand Sources and details to inspect evidence. History is displayed in session only, each query stands alone. Safety and missing-information safeguards can miss disclosures. Use fictional data only. Verify responses against the evidence. Do not deploy for real counselling.


