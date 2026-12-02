# Echo — organizational knowledge, public edition

Echo makes the versioned knowledge of **Common Chord Global**, a fictional company with synthetic records, searchable and reusable. It is source-cited and labelled by knowledge state.

- **Knowledge base:** the owner-approved public corpus `ccg-public-corpus/0.2` (corpus id `sha256:f74adda41ed538d7`, 12 documents), in `knowledge/`.
  - Every file is SHA-256-checked on load. An altered file is reported and excluded.
- **Search:** Echo v0.1's lexical keyword matching, unchanged. It is not semantic understanding, and nothing is generated.
- **Context packs:** Sales, Finance, Operations and Leadership packs quote document text verbatim with citations, as reference data. They export as Markdown or JSON.
- **Knowledge states** are kept distinct:
  - implemented (live Chord rules and data);
  - guideline;
  - reference;
  - simulated change;
  - proposed.
- Historical Echo evaluation results were measured on a private project corpus. They are not results on this public corpus and are not shown here.
- No AI, no network calls, no uploads, nothing stored.

Run: `streamlit run streamlit_app.py` (Python 3.13). Tests: `python -m pytest tests -q`.
