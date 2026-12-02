# AI Database Design Assistant
Turns plain-English requirements into entities, attributes, relationships, junction tables, SQL (SQLite/MySQL/PostgreSQL),
normalization analysis, index advice, a Mermaid ER diagram, and SQL SELECT queries. Projects are stored in SQLite.

## Setup
```
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m spacy download en_core_web_sm                # optional; app falls back to rule-based NLP without it
python app.py                                          # open http://127.0.0.1:5000
pytest -q                                              # run tests
```
## Use
1. **Analyze**: name the project, paste requirements (see tests/test_all.py `REQ` for a sample), click Analyze.
2. **Tables & Editor**: edit the schema JSON, Validate & save; SQL, ER, normalization refresh.
3. **SQL & Indexes**: choose dialect, copy/download. **Query Generator**: e.g. "Get all students enrolled in the Java course".
4. **ER Diagram**: zoom, full screen, SVG download. **Export**: SQL / JSON saved to `exports/`.
## Limits
Normalization is rule-based (names and keys only, no true functional dependencies). The schema editor is JSON-based.
No LLM is used. Generated queries are never executed.
