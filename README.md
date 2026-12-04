# NAFAS Knowledge Base

**A source-attributed, bilingual knowledge corpus for NAFAS.**

> وضعیت فارسی: این مخزن برای نگهداری مدخل‌های دانشی منبع‌دار NAFAS ساخته شده است. هدف اولیه ۱۰۰٬۰۰۰ مدخل است: ۵۰٬۰۰۰ مدخل انگلیسی و ۵۰٬۰۰۰ مدخل فارسی. شمار واقعی فقط در `manifest.json` ثبت می‌شود و تا زمانی که داده‌ها واقعاً وارد نشده باشند، صفر می‌ماند.

## What this corpus contains

The initial corpus is built from the **lead sections** of English and Persian Wikipedia articles through the official MediaWiki Action API. Each record includes its article URL, page ID, revision ID, revision-history URL for attribution, retrieval time, content hash, and an explicit `unreviewed` quality flag.

This is a broad encyclopedic starting corpus, **not 100,000 independently researched or peer-reviewed scientific reports**. High-stakes, rapidly changing, or technical claims should be checked against primary sources before NAFAS presents them as established facts.

## Target and progress

| Language | Target | Current count |
|---|---:|---:|
| English (`en`) | 50,000 | See `manifest.json` |
| فارسی (`fa`) | 50,000 | See `manifest.json` |
| **Total** | **100,000** | **See `manifest.json`** |

`manifest.json` is the authoritative progress report. `state/progress.json` stores MediaWiki continuation cursors and ingestion progress. Data is saved as UTF-8 JSON Lines in bounded shards under `data/en/` and `data/fa/`.

## Ingestion

A GitHub Actions workflow runs every five minutes with a bounded batch of up to 100 MediaWiki API requests per language, and can also be started manually:

1. Request up to 500 eligible article lead sections in each language.
2. Skip disambiguation pages, non-main-namespace pages, and extracts shorter than 200 characters.
3. Preserve the continuation cursor so each run proceeds through the same MediaWiki random-page sequence rather than restarting.
4. Write source-attributed records to new JSONL shards and update `manifest.json` and `state/progress.json`.
5. Commit only when new data or state has changed.

The workflow requires no API key or paid data provider. GitHub Actions must be enabled for this repository. Scheduled runs can be delayed; use **Actions → Ingest NAFAS Knowledge → Run workflow** to start a run immediately.

## Record format

See [`schema/knowledge-record.schema.json`](schema/knowledge-record.schema.json). Every record has:

- stable ID containing language, Wikipedia page ID, and revision ID;
- title, language, topics, and extracted lead-section text;
- SHA-256 content hash;
- canonical article URL and revision-history URL;
- source license notice;
- retrieval timestamp and explicit quality status.

## Licensing and attribution

Wikipedia text is available under the **Creative Commons Attribution-ShareAlike 4.0 International License (CC BY-SA 4.0)** and the **GNU Free Documentation License (GFDL)**, subject to the source page's licensing notices. The source article and its revision-history URL are retained in every record. Reusers must preserve attribution and comply with the applicable share-alike terms. See [`NOTICE.md`](NOTICE.md) and [Wikimedia's reuse guidance](https://foundation.wikimedia.org/wiki/Policy:Terms_of_Use).

The ingestion scripts and workflow configuration are project code, separate from the licensed encyclopedia text.

## Use from NAFAS

Public shard URLs follow this pattern:

`https://raw.githubusercontent.com/parsa2951388/nafas-knowledge/main/data/en/shard-000001.jsonl`

NAFAS still needs a retrieval/indexing integration before the live Worker can search this repository at question time. Storing records here does not, by itself, connect them to the production Worker or make the 100,000-record target complete.

## Local checks

```bash
python -m unittest discover -s tests -v
python scripts/ingest_wikipedia.py --per-language 10 --target-per-language 50000
```

The second command contacts Wikipedia; a successful unit-test run does not mean the external ingestion has run.


## Important distinction: excerpts are not complete research

The existing `data/en/` and `data/fa/` shards contain Wikipedia article lead-section excerpts collected for source discovery. They are **not complete research reports**, have not been independently reviewed, and do **not** count toward the 100,000 complete-report target. See `research-manifest.json` for the authoritative complete-research count and `RESEARCH_STANDARD.md` for the acceptance criteria. The legacy excerpt-ingestion workflow is paused so these excerpts are not mistaken for finished research.


## New full-text source-copy corpus (100,000 target)

The repository now has a separate, resumable import for **full article plaintext**, distinct from the older lead-section excerpt dataset and from NAFAS-authored research reports.

- Target: 50,000 English and 50,000 Persian Wikipedia articles.
- Progress: [fulltext-manifest.json](fulltext-manifest.json) is authoritative; it begins at zero and is updated only after actual article records are written.
- Importer: [scripts/ingest_full_wikipedia.py](scripts/ingest_full_wikipedia.py).
- GitHub Actions: [Import 100k full-text Wikipedia articles](.github/workflows/ingest-fulltext.yml), scheduled every five minutes and resumable from the committed checkpoint.
- Output: compressed JSONL shards under data/fulltext/en/ and data/fulltext/fa/.
- Checkpoint: state/fulltext-progress.json.

Each copied article keeps its page ID, exact revision ID and URL, revision history URL, author where available, retrieval time, and content hash. The importer retrieves the full plaintext extract, not only the lead/intro section, and does not apply an article-length truncation.

**Important:** these are copied encyclopedia source articles, not 100,000 original research reports, systematic reviews, or fact-checked findings. Each page remains unreviewed and must retain its applicable attribution and share-alike notices. The old lead-section records and the full-text corpus have separate manifests and are not double-counted.
