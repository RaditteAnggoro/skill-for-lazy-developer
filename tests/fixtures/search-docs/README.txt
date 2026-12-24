Search-docs evaluation fixture. Everything here is synthetic: an invented
public library lending back-end, not real software or real policy. It is
read as text only; the Java and SQL are not built or run.

project/            Python, Java, SQL and YAML source. Its identifiers
                    deliberately avoid the wording of the requirements.
requirements/       Analyst documents (English, Indonesian, HTML) holding
                    REQ-01 to REQ-14.
glossary.json       Business terms and aliases mapped to code identifiers.
traceability.json   Ground truth: one primary file and symbol per requirement.

The fixture measures whether indexing the documents and using the glossary
help a word-matching search find the right code.
