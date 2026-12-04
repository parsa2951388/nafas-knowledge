#!/usr/bin/env python3
"""Incrementally build a bilingual, attributed Wikipedia lead-section corpus.

The script uses only Python's standard library. It is designed for serialized
GitHub Actions runs and stores the MediaWiki continuation cursor between runs.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

REPO_URL = "https://github.com/parsa2951388/nafas-knowledge"
LANGUAGES = ("en", "fa")
API_LIMIT = 50
MAX_EXTRACT_CHARS = 6000
MIN_EXTRACT_CHARS = 200
USER_AGENT = f"NAFAS-Knowledge-Corpus/1.0 ({REPO_URL}; public research archive)"
LICENSE_NOTICE = "CC BY-SA 4.0 and GNU Free Documentation License (GFDL)"


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def clean_text(value: str) -> str:
    """Normalize a plain-text MediaWiki extract without rewriting its meaning."""
    value = html.unescape(str(value or ""))
    value = value.replace("\u200e", "").replace("\u200f", "").replace("\ufeff", "")
    value = value.replace("\r\n", "\n").replace("\r", "\n")
    paragraphs = []
    for paragraph in re.split(r"\n\s*\n+", value):
        paragraph = re.sub(r"[\t\v\f ]+", " ", paragraph)
        paragraph = re.sub(r" *\n *", "\n", paragraph).strip()
        if paragraph:
            paragraphs.append(paragraph)
    return "\n\n".join(paragraphs).strip()


def page_to_record(language: str, page: dict, retrieved_at: str) -> dict | None:
    """Convert one MediaWiki page to a source-attributed knowledge record."""
    if language not in LANGUAGES or not isinstance(page, dict):
        return None
    pageprops = page.get("pageprops") or {}
    if "disambiguation" in pageprops or page.get("ns", 0) != 0:
        return None

    title = str(page.get("title") or "").strip()
    page_id = page.get("pageid")
    extract = clean_text(page.get("extract", ""))
    if not title or not page_id or len(extract) < MIN_EXTRACT_CHARS:
        return None

    extract = extract[:MAX_EXTRACT_CHARS].rstrip()
    revision_list = page.get("revisions") or []
    revision_id = revision_list[0].get("revid") if revision_list and isinstance(revision_list[0], dict) else None
    article_url = page.get("fullurl")
    if not article_url:
        slug = quote(title.replace(" ", "_"), safe="()_-")
        article_url = f"https://{language}.wikipedia.org/wiki/{slug}"
    history_title = quote(title.replace(" ", "_"), safe="()_-")
    history_url = f"https://{language}.wikipedia.org/w/index.php?title={history_title}&action=history"
    content_hash = hashlib.sha256(extract.encode("utf-8")).hexdigest()

    return {
        "id": f"wiki:{language}:{page_id}:{revision_id or 'unknown'}",
        "record_type": "encyclopedia_lead",
        "language": language,
        "title": title,
        "topics": [title],
        "content": extract,
        "content_hash_sha256": content_hash,
        "source": {
            "publisher": "Wikipedia",
            "language": language,
            "page_id": page_id,
            "revision_id": revision_id,
            "url": article_url,
            "attribution_url": history_url,
            "license": LICENSE_NOTICE,
        },
        "retrieved_at": retrieved_at,
        "quality": {
            "status": "unreviewed",
            "method": "MediaWiki API lead-section extract",
            "human_review_required": True,
            "note": "Use as an encyclopedic starting point; verify time-sensitive or high-stakes claims against primary sources.",
        },
    }


def fetch_api(language: str, params: dict, timeout: int = 35) -> dict:
    query = dict(params)
    query.update({
        "action": "query",
        "generator": "random",
        "grnnamespace": 0,
        "grnfilterredir": "nonredirects",
        "grnlimit": API_LIMIT,
        "prop": "extracts|info|revisions|pageprops",
        "explaintext": 1,
        "exintro": 1,
        "exchars": MAX_EXTRACT_CHARS,
        "inprop": "url",
        "rvprop": "ids",
        # Do not set rvlimit: MediaWiki rejects it for multi-page generator requests.
        "format": "json",
        "formatversion": 2,
        "maxlag": 5,
    })
    url = f"https://{language}.wikipedia.org/w/api.php?{urlencode(query)}"
    request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    for attempt in range(4):
        try:
            with urlopen(request, timeout=timeout) as response:
                payload = json.loads(response.read().decode("utf-8"))
            if "error" in payload:
                raise RuntimeError(f"MediaWiki API error: {payload['error']}")
            return payload
        except HTTPError as exc:
            if exc.code not in (429, 500, 502, 503, 504) or attempt == 3:
                raise
            retry_after = exc.headers.get("Retry-After")
            delay = int(retry_after) if retry_after and retry_after.isdigit() else 2 ** (attempt + 1)
            time.sleep(min(delay, 30))
        except (URLError, TimeoutError, json.JSONDecodeError):
            if attempt == 3:
                raise
            time.sleep(2 ** (attempt + 1))
    raise RuntimeError("MediaWiki API request failed after retries")


def collect_language(
    language: str,
    lang_state: dict,
    per_language: int,
    *,
    max_api_calls: int = 30,
    fetcher=fetch_api,
    sleeper=time.sleep,
) -> tuple[list[dict], dict, int]:
    """Collect one bounded batch and persist the MediaWiki continuation cursor."""
    state = {
        "count": int(lang_state.get("count", 0)),
        "next_shard": int(lang_state.get("next_shard", 1)),
        "continue": dict(lang_state.get("continue") or {}),
        "recent_page_ids": list(lang_state.get("recent_page_ids") or []),
    }
    recent_ids = {str(value) for value in state["recent_page_ids"]}
    records: list[dict] = []
    calls = 0
    retrieved_at = utc_now()

    while len(records) < per_language and calls < max_api_calls:
        payload = fetcher(language, state["continue"])
        calls += 1
        pages = (payload.get("query") or {}).get("pages") or []
        for page in pages:
            page_id = str(page.get("pageid", ""))
            if not page_id or page_id in recent_ids:
                continue
            record = page_to_record(language, page, retrieved_at)
            if record is None:
                continue
            records.append(record)
            recent_ids.add(page_id)
            if len(records) >= per_language:
                break

        next_cursor = payload.get("continue") or {}
        state["continue"] = next_cursor
        if not pages or not next_cursor and len(records) < per_language:
            break
        if len(records) < per_language and calls < max_api_calls:
            sleeper(0.25)

    state["count"] += len(records)
    state["recent_page_ids"] = list(recent_ids)[-2000:]
    return records, state, calls


def load_json(path: Path, default):
    if not path.exists():
        return default
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def write_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8", newline="\n") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    temporary.replace(path)


def write_shard(root: Path, language: str, shard_number: int, records: list[dict]) -> dict:
    relative = Path("data") / language / f"shard-{shard_number:06d}.jsonl"
    target = root / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8", newline="\n") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n")
    return {
        "path": relative.as_posix(),
        "language": language,
        "records": len(records),
        "size_bytes": target.stat().st_size,
        "first_id": records[0]["id"],
        "last_id": records[-1]["id"],
    }


def run(root: Path, per_language: int, target_per_language: int, max_api_calls: int) -> dict:
    state_path = root / "state" / "progress.json"
    manifest_path = root / "manifest.json"
    state = load_json(state_path, {
        "schema_version": 1,
        "target_per_language": target_per_language,
        "languages": {
            language: {"count": 0, "next_shard": 1, "continue": {}, "recent_page_ids": []}
            for language in LANGUAGES
        },
    })
    manifest = load_json(manifest_path, {
        "schema_version": 1,
        "dataset": "NAFAS Bilingual Encyclopedia Knowledge Base",
        "target_records": target_per_language * len(LANGUAGES),
        "records_ingested": 0,
        "languages": {},
        "shards": [],
        "source_policy": {
            "sources": ["English Wikipedia", "Persian Wikipedia"],
            "content_type": "article lead-section extracts",
            "attribution": "Every record includes article URL and revision-history URL.",
            "content_license": LICENSE_NOTICE,
            "quality": "Unreviewed source excerpts; not primary-source verified.",
        },
    })

    new_shards = []
    for language in LANGUAGES:
        lang_state = state["languages"].setdefault(language, {
            "count": 0, "next_shard": 1, "continue": {}, "recent_page_ids": []
        })
        remaining = max(0, target_per_language - int(lang_state.get("count", 0)))
        if remaining <= 0:
            continue
        batch_target = min(per_language, remaining)
        records, updated_state, calls = collect_language(
            language, lang_state, batch_target, max_api_calls=max_api_calls
        )
        if records:
            shard_info = write_shard(root, language, int(updated_state["next_shard"]), records)
            updated_state["next_shard"] = int(updated_state["next_shard"]) + 1
            new_shards.append(shard_info)
            manifest["shards"].append(shard_info)
        updated_state["last_attempt_at"] = utc_now()
        updated_state["last_api_calls"] = calls
        state["languages"][language] = updated_state
        manifest["languages"][language] = {
            "target": target_per_language,
            "ingested": int(updated_state["count"]),
            "remaining": max(0, target_per_language - int(updated_state["count"])),
        }

    state["target_per_language"] = target_per_language
    manifest["target_records"] = target_per_language * len(LANGUAGES)
    manifest["records_ingested"] = sum(
        int(state["languages"].get(language, {}).get("count", 0)) for language in LANGUAGES
    )
    manifest["updated_at"] = utc_now()
    manifest["complete"] = manifest["records_ingested"] >= manifest["target_records"]
    write_json(state_path, state)
    write_json(manifest_path, manifest)
    return {"new_shards": new_shards, "manifest": manifest, "state": state}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--per-language", type=int, default=500)
    parser.add_argument("--target-per-language", type=int, default=50_000)
    parser.add_argument("--max-api-calls", type=int, default=30)
    args = parser.parse_args(argv)
    if not (1 <= args.per_language <= 5000):
        parser.error("--per-language must be between 1 and 5000")
    if not (1 <= args.target_per_language <= 100_000):
        parser.error("--target-per-language must be between 1 and 100000")
    if not (1 <= args.max_api_calls <= 100):
        parser.error("--max-api-calls must be between 1 and 100")

    try:
        result = run(args.root.resolve(), args.per_language, args.target_per_language, args.max_api_calls)
    except Exception as exc:  # noqa: BLE001 - surfaced clearly to GitHub Actions logs
        print(f"Ingestion failed: {exc}", file=sys.stderr)
        return 1
    print(json.dumps({
        "new_shards": result["new_shards"],
        "records_ingested": result["manifest"]["records_ingested"],
        "target_records": result["manifest"]["target_records"],
        "complete": result["manifest"]["complete"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
