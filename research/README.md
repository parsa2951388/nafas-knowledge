# NAFAS Complete Research Corpus

This branch is the preparation area for **100,000 distinct, complete Persian research reports**. Source material may be in Persian, English, or another language, but each report's synthesis and final deliverable must be Persian.

## Publication rule

A report is counted only after it has a specific research question, scoped methodology, at least five distinct inspected sources, five or more substantive analytical sections, source-linked findings, limitations, and a conclusion. Titles, abstracts, snippets, Wikipedia lead extracts, unsourced generated text, and translations counted as duplicates do not qualify.

See [RESEARCH_STANDARD.md](../main/RESEARCH_STANDARD.md), [report schema](../main/schema/complete-research-report.schema.json), and [research-manifest.json](research-manifest.json).

## Output structure

- `reports/fa/`: one complete Persian report per stable report ID.
- `sources/`: source metadata where a shared source record is useful.
- `exports/`: numbered UTF-8 text bundles for offline reading.
- `research-manifest.json`: authoritative validated counts.

## Quality and integrity

Every major factual claim must be traceable to an inspected source. Important disagreements must be recorded. High-impact and time-sensitive topics require current primary or official sources. Research type must be labeled honestly: a narrative synthesis is not a registered systematic review, a meta-analysis, an experiment, or peer-reviewed work.

No paid services, paid APIs, or fabricated source records are permitted. Failed or incomplete checks leave the report as a draft and it must not increase the validated count.
