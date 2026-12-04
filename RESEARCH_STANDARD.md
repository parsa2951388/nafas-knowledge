# NAFAS Complete Research Standard

## Purpose
This standard defines what counts as one complete research report in the 100,000-report NAFAS corpus. A title, search result, Wikipedia lead, abstract, or AI-generated passage without verifiable evidence is not a report.

## Completion gate
A report may be counted as complete only when all of the following are true:

1. It answers one clearly stated research question with a defined scope.
2. It contains an executive summary, background/context, methodology, at least five substantive analytical sections, findings, limitations, and a conclusion.
3. It cites at least five distinct, directly inspected sources. Prefer primary research, official datasets, standards, laws, technical documentation, or original institutional material. For topics where primary sources are unavailable, explain why and use authoritative secondary sources.
4. Material factual claims are connected to citation IDs. The source record must include a stable URL and enough metadata to identify the work.
5. The report distinguishes established findings, estimates, contested interpretations, and uncertainty.
6. It records the search date, relevant date range, inclusion/exclusion criteria, and important limitations.
7. It passes schema validation, URL checks, duplicate detection, and automated citation-coverage checks.
8. No section is padded with invented facts, unsupported claims, repeated text, or placeholder language.

## Recommended report shape
A normal broad topic should usually contain approximately 1,000–2,500 words. Narrow technical questions may be shorter only when the evidence genuinely supports a complete answer; the exception must be justified in the report's scope or limitations. Length alone never proves completeness.

## Source hierarchy
Prefer:
- Primary research papers and original datasets.
- Official government, intergovernmental, university, standards-body, and regulator sources.
- Official technical specifications and documentation.
- High-quality systematic reviews and scholarly books.
- Reputable reference works for background only.

Search snippets and AI-generated search summaries are discovery aids, not citable evidence. Wikipedia lead sections can help identify terminology and sources, but the existing lead extracts in this repository do not qualify as complete reports.

## Citation and factuality rules
- Inspect the source itself before citing it.
- Do not invent article titles, authors, dates, DOIs, URLs, quotations, or page numbers.
- Prefer at least two independent sources for important claims and identify disagreement where it matters.
- Use publication dates for time-sensitive claims and record the date the source was accessed.
- Mark unresolved contradictions and missing evidence explicitly.
- Respect source licenses and preserve required attribution. Do not copy entire copyrighted articles into NAFAS reports; write original syntheses and quote only when legally appropriate.

## High-stakes subjects
For medicine, law, finance, public safety, and other high-impact areas, use current primary/official sources, show jurisdiction and date, state uncertainty, and avoid presenting the corpus as a substitute for qualified professional advice.

## Two-language policy
English and Persian reports are separate deliverables, not machine-translated count padding. Persian versions must be checked for technical terminology, meaning, citations, and readability. A translated report is counted only after source alignment and language QA.

## Publication policy
Research preparation and publication are separate stages. Prepared reports remain in staging and do not enter the public `main` corpus until the full release is validated. The release manifest must show actual counts by language, source coverage, validation results, and checksums. If fewer than 100,000 reports pass the completion gate, the release must say incomplete and must not claim 100,000 complete reports.
