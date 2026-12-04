#!/usr/bin/env python3
"""Import full plain-text Wikipedia articles into NAFAS in resumable batches.

This is source copying, not original research or fact verification.
Only Wikipedia article text is stored; every record keeps revision provenance
and license information. Uses Python's standard library only.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import random
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, quote
from urllib.request import Request, urlopen

LANGUAGES = ("en", "fa")
TARGET_PER_LANGUAGE = 50_000
REQUEST_LIMIT = 50
MIN_CHARS = 100
USER_AGENT = (
    "NAFAS-Knowledge-Corpus/2.0 "
    "(https://github.com/parsa2951388/nafas-knowledge; "
    "full-text, attributed public encyclopedia import)"
)
LICENSE_TEXT = (
    "Wikipedia text is generally available under CC BY-SA 4.0; "
    "legacy and page-specific notices may also reference GFDL or other terms. "
    "Preserve attribution and share-alike terms; check page history and notices."
)


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def clean_text(value: str) -> str:
    value = str(value or "").replace("\r\n", "\n").replace("\r", "\n")
    value = value.replace("\u200e", "").replace("\u200f", "").replace("\ufeff", "")
    lines = [line.rstrip() for line in value.split("\n")]
    compact = []
    blank = False
    for line in lines:
        line = line.strip()
        if not line:
            if not blank:
                compact.append("")
            blank = True
        else:
            compact.append(line)
            blank = False
    return "\n".join(compact).strip()


def request_json(url: str, params: dict, retries: int = 7) -> dict:
    full_url = url + "?" + urlencode(params)
    for attempt in range(retries):
        req = Request(full_url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
        try:
            with urlopen(req, timeout=90) as response:
                return json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            if exc.code not in (429, 500, 502, 503, 504):
                raise
            retry_after = exc.headers.get("Retry-After")
            delay = int(retry_after) if retry_after and retry_after.isdigit() else min(60, 2 ** attempt + random.random())
            time.sleep(delay)
        except (URLError, TimeoutError, json.JSONDecodeError):
            if attempt == retries - 1:
                raise
            time.sleep(min(60, 2 ** attempt + random.random()))
    raise RuntimeError("MediaWiki API retry limit exceeded")


def load_json(path: Path, default):
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def initial_state():
    return {
        "schema_version": 1,
        "target_total": 100000,
        "target_per_language": TARGET_PER_LANGUAGE,
        "languages": {
            lang: {"count": 0, "next_shard": 1, "continue": None, "seen_page_ids": []}
            for lang in LANGUAGES
        },
        "updated_at": utc_now(),
    }


def initial_manifest():
    return {
        "schema_version": 1,
        "dataset": "NAFAS full-text Wikipedia source copies",
        "dataset_type": "copied_source_articles",
        "is_original_research": False,
        "is_fact_checked": False,
        "target_total": 100000,
        "target_per_language": {"en": TARGET_PER_LANGUAGE, "fa": TARGET_PER_LANGUAGE},
        "records_ingested": 0,
        "languages": {
            lang: {"target": TARGET_PER_LANGUAGE, "ingested": 0, "remaining": TARGET_PER_LANGUAGE}
            for lang in LANGUAGES
        },
        "shards": [],
        "source_policy": {
            "sources": ["English Wikipedia", "Persian Wikipedia"],
            "content_type": "full article plaintext extracts returned by the MediaWiki API",
            "attribution": "Each record contains page URL, exact revision URL, page-history URL, page ID, revision ID, and revision author where available.",
            "license": LICENSE_TEXT,
            "quality": "Raw copied source material; unreviewed; not independently verified; not a complete research synthesis."
        },
        "complete": False,
        "updated_at": utc_now(),
    }


def extract_pages(language: str, continuation: dict | None, request_delay: float) -> tuple[list[dict], dict | None]:
    endpoint = f"https://{language}.wikipedia.org/w/api.php"
    random_params = {
        "action": "query",
        "list": "random",
        "rnnamespace": 0,
        "rnfilterredir": "nonredirects",
        "rnlimit": REQUEST_LIMIT,
        "format": "json",
        "formatversion": 2,
        "maxlag": 5,
    }
    if continuation:
        random_params.update(continuation)

    listing = request_json(endpoint, random_params)
    if "error" in listing:
        raise RuntimeError(f"{language} Wikipedia random-list error: {listing['error']}")
    random_pages = listing.get("query", {}).get("random", []) or []
    page_ids = [str(item.get("id")) for item in random_pages if item.get("id")]
    next_continuation = listing.get("continue")

    if not page_ids:
        return [], next_continuation

    # Keep one delay between every pair of API calls.
    time.sleep(request_delay)
    details_params = {
        "action": "query",
        "pageids": "|".join(page_ids),
        "prop": "extracts|info|pageprops|revisions",
        "explaintext": 1,
        "inprop": "url",
        "rvprop": "ids|timestamp|user",
        "format": "json",
        "formatversion": 2,
        "maxlag": 5,
    }
    details = request_json(endpoint, details_params)
    if "error" in details:
        raise RuntimeError(f"{language} Wikipedia page-fetch error: {details['error']}")
    pages = details.get("query", {}).get("pages", []) or []
    return pages, next_continuation

def make_record(language: str, page: dict, retrieved_at: str) -> dict | None:
    if not isinstance(page, dict) or page.get("ns", 0) != 0:
        return None
    if "disambiguation" in (page.get("pageprops") or {}):
        return None
    title = str(page.get("title") or "").strip()
    page_id = page.get("pageid")
    revisions = page.get("revisions") or []
    revision = revisions[0] if revisions else {}
    revision_id = revision.get("revid")
    content = clean_text(page.get("extract", ""))
    if not title or not page_id or not revision_id or len(content) < MIN_CHARS:
        return None

    encoded_title = quote(title.replace(" ", "_"), safe="()_-")
    base = f"https://{language}.wikipedia.org"
    revision_url = f"{base}/w/index.php?title={encoded_title}&oldid={revision_id}"
    history_url = f"{base}/w/index.php?title={encoded_title}&action=history"
    page_url = str(page.get("fullurl") or f"{base}/wiki/{encoded_title}")
    content_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()

    return {
        "id": f"wiki-full:{language}:{page_id}:{revision_id}",
        "record_type": "encyclopedia_full_article_copy",
        "language": language,
        "title": title,
        "topics": [title],
        "content": content,
        "content_hash_sha256": content_hash,
        "source": {
            "publisher": "Wikipedia",
            "project": f"{language}.wikipedia.org",
            "language": language,
            "page_id": int(page_id),
            "revision_id": int(revision_id),
            "revision_timestamp": revision.get("timestamp"),
            "revision_author": revision.get("user"),
            "url": page_url,
            "exact_revision_url": revision_url,
            "attribution_url": history_url,
            "license": LICENSE_TEXT,
        },
        "retrieved_at": retrieved_at,
        "quality": {
            "status": "unreviewed",
            "method": "Full plaintext article retrieved from the official MediaWiki Action API; whitespace normalized only.",
            "human_review_required": True,
            "note": "Copied source article, not independently researched, fact-checked, or peer-reviewed. Verify page-level notices and preserve attribution and share-alike obligations."
        }
    }


def write_gzip_shard(language: str, records: list[dict], shard_number: int, output_root: Path) -> dict:
    directory = output_root / language
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"shard-{shard_number:06d}.jsonl.gz"
    with path.open("wb") as raw:
        with gzip.GzipFile(fileobj=raw, mode="wb", mtime=0, compresslevel=6) as compressed:
            for record in records:
                line = (json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
                compressed.write(line)
    data = path.read_bytes()
    return {
        "path": path.as_posix(),
        "language": language,
        "records": len(records),
        "size_bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "first_id": records[0]["id"],
        "last_id": records[-1]["id"],
    }


def run(args) -> int:
    state_path = Path(args.state)
    manifest_path = Path(args.manifest)
    output_root = Path(args.output)
    state = load_json(state_path, initial_state())
    manifest = load_json(manifest_path, initial_manifest())

    for lang in LANGUAGES:
        state["languages"].setdefault(lang, initial_state()["languages"][lang])
        manifest["languages"].setdefault(lang, {"target": TARGET_PER_LANGUAGE, "ingested": 0, "remaining": TARGET_PER_LANGUAGE})

    any_change = False
    retrieved_at = utc_now()
    for language in LANGUAGES:
        lang_state = state["languages"][language]
        lang_manifest = manifest["languages"][language]
        remaining = max(0, TARGET_PER_LANGUAGE - int(lang_manifest.get("ingested", 0)))
        if remaining == 0:
            continue

        seen = set(str(x) for x in lang_state.get("seen_page_ids", []))
        added: list[dict] = []
        candidate_count = 0
        continuation = lang_state.get("continue")
        for _ in range(args.requests_per_language):
            if len(added) >= min(args.max_records_per_language, remaining):
                break
            pages, next_continuation = extract_pages(language, continuation, args.request_delay)
            candidate_count += len(pages)
            print(f"{language}: fetched {len(pages)} full-text page candidates")
            continuation = next_continuation
            for page in pages:
                page_id = str(page.get("pageid", ""))
                if not page_id or page_id in seen:
                    continue
                record = make_record(language, page, retrieved_at)
                if record is None:
                    continue
                seen.add(page_id)
                added.append(record)
                if len(added) >= min(args.max_records_per_language, remaining):
                    break
            if not next_continuation:
                continuation = None
            time.sleep(args.request_delay)

        lang_state["continue"] = continuation
        lang_state["seen_page_ids"] = sorted(seen, key=lambda x: int(x))
        if added:
            shard = write_gzip_shard(language, added, int(lang_state.get("next_shard", 1)), output_root)
            manifest.setdefault("shards", []).append(shard)
            lang_state["next_shard"] = int(lang_state.get("next_shard", 1)) + 1
            lang_state["count"] = int(lang_state.get("count", 0)) + len(added)
            lang_manifest["ingested"] = int(lang_manifest.get("ingested", 0)) + len(added)
            lang_manifest["remaining"] = max(0, TARGET_PER_LANGUAGE - lang_manifest["ingested"])
            any_change = True
            print(f"{language}: examined {candidate_count} candidates; added {len(added)} full articles ({shard['size_bytes']} compressed bytes)")
        else:
            print(f"{language}: examined {candidate_count} candidates; no eligible new articles in this batch")

    manifest["records_ingested"] = sum(int(manifest["languages"][l].get("ingested", 0)) for l in LANGUAGES)
    manifest["complete"] = manifest["records_ingested"] >= 100000
    manifest["updated_at"] = utc_now()
    state["updated_at"] = utc_now()

    if any_change:
        state_path.parent.mkdir(parents=True, exist_ok=True)
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        state_path.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"TOTAL: {manifest['records_ingested']}/100000 full-text article copies; complete={manifest['complete']}")
    return 0


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--requests-per-language", type=int, default=10)
    parser.add_argument("--max-records-per-language", type=int, default=500)
    parser.add_argument("--request-delay", type=float, default=1.25)
    parser.add_argument("--output", default="data/fulltext")
    parser.add_argument("--state", default="state/fulltext-progress.json")
    parser.add_argument("--manifest", default="fulltext-manifest.json")
    args = parser.parse_args()
    if not 1 <= args.requests_per_language <= 20:
        parser.error("--requests-per-language must be between 1 and 20")
    if not 1 <= args.max_records_per_language <= 1000:
        parser.error("--max-records-per-language must be between 1 and 1000")
    if args.request_delay < 1:
        parser.error("--request-delay must be at least 1 second")
    return args


if __name__ == "__main__":
    try:
        raise SystemExit(run(parse_args()))
    except KeyboardInterrupt:
        print("Interrupted; rerun to resume from the last committed checkpoint.", file=sys.stderr)
        raise SystemExit(130)
