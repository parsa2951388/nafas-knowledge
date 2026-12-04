import importlib.util
import io
import pathlib
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

MODULE_PATH = pathlib.Path(__file__).parents[1] / "scripts" / "ingest_wikipedia.py"
spec = importlib.util.spec_from_file_location("ingest_wikipedia", MODULE_PATH)
ingest = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ingest)


class CleanTextTests(unittest.TestCase):
    def test_normalizes_whitespace_and_unicode(self):
        value = "  First\u200e   sentence.\n\n\nSecond   sentence.  "
        self.assertEqual(ingest.clean_text(value), "First sentence.\n\nSecond sentence.")


class PageRecordTests(unittest.TestCase):
    def test_builds_source_linked_record(self):
        page = {
            "pageid": 42,
            "title": "Black hole",
            "fullurl": "https://en.wikipedia.org/wiki/Black_hole",
            "extract": "A black hole is a region of spacetime with gravity so strong that nothing can escape. " * 5,
            "revisions": [{"revid": 1234}],
            "pageprops": {},
        }
        record = ingest.page_to_record("en", page, "2026-12-04T00:00:00Z")
        self.assertIsNotNone(record)
        self.assertEqual(record["id"], "wiki:en:42:1234")
        self.assertIn("https://en.wikipedia.org/wiki/Black_hole", record["source"]["url"])
        self.assertIn("action=history", record["source"]["attribution_url"])
        self.assertEqual(record["quality"]["status"], "unreviewed")

    def test_rejects_disambiguation_pages(self):
        page = {
            "pageid": 99,
            "title": "Mercury",
            "extract": "A long enough extract. " * 20,
            "pageprops": {"disambiguation": ""},
        }
        self.assertIsNone(ingest.page_to_record("en", page, "2026-12-04T00:00:00Z"))

    def test_rejects_short_extracts(self):
        page = {"pageid": 100, "title": "Tiny", "extract": "Too short"}
        self.assertIsNone(ingest.page_to_record("en", page, "2026-12-04T00:00:00Z"))


class BatchTests(unittest.TestCase):
    def test_carries_mediawiki_continuation_and_caps_records(self):
        page1 = {
            "pageid": 1,
            "title": "First article",
            "fullurl": "https://en.wikipedia.org/wiki/First_article",
            "extract": "This is a sufficiently long article introduction. " * 8,
            "revisions": [{"revid": 11}],
            "pageprops": {},
        }
        page2 = {
            "pageid": 2,
            "title": "Second article",
            "fullurl": "https://en.wikipedia.org/wiki/Second_article",
            "extract": "This is another sufficiently long article introduction. " * 8,
            "revisions": [{"revid": 12}],
            "pageprops": {},
        }
        calls = []
        responses = [
            {"query": {"pages": [page1]}, "continue": {"continue": "||", "grncontinue": "next"}},
            {"query": {"pages": [page2]}},
        ]

        def fake_fetch(language, params):
            calls.append(dict(params))
            return responses.pop(0)

        lang_state = {"count": 0, "next_shard": 1, "continue": {}, "recent_page_ids": []}
        records, updated, count = ingest.collect_language(
            "en", lang_state, 2, max_api_calls=3, fetcher=fake_fetch, sleeper=lambda _: None
        )
        self.assertEqual(len(records), 2)
        self.assertEqual(count, 2)
        self.assertEqual(calls[1]["grncontinue"], "next")
        self.assertEqual(updated["count"], 2)
        self.assertEqual(updated["continue"], {})


# Workflow bootstrap trigger: pipeline files are now committed on main.\n\n
class ApiRequestTests(unittest.TestCase):
    def test_multi_page_generator_request_does_not_set_rvlimit(self):
        fake_response = io.BytesIO(b'{"query":{"pages":[]}}')
        with patch.object(ingest, "urlopen", return_value=fake_response) as mocked:
            ingest.fetch_api("en", {})
        request = mocked.call_args.args[0]
        query = parse_qs(urlsplit(request.full_url).query)
        self.assertNotIn("rvlimit", query)
        self.assertEqual(query["generator"], ["random"])
        self.assertEqual(query["grnfilterredir"], ["nonredirects"])


if __name__ == "__main__":
    unittest.main()
