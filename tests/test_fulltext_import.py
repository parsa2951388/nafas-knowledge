import gzip
import json
import tempfile
import unittest
from pathlib import Path

from unittest.mock import patch

from scripts.ingest_full_wikipedia import clean_text, extract_pages, make_record, write_gzip_shard


class FullTextImportTests(unittest.TestCase):
    def sample_page(self):
        return {
            "ns": 0,
            "pageid": 123,
            "title": "Sample article",
            "fullurl": "https://en.wikipedia.org/wiki/Sample_article",
            "extract": ("A complete sample article. " * 60),
            "revisions": [{
                "revid": 456,
                "timestamp": "2026-12-04T10:00:00Z",
                "user": "ExampleEditor"
            }]
        }

    def test_clean_text_preserves_paragraphs_and_normalizes(self):
        self.assertEqual(clean_text("  Alpha  \r\n\r\n Beta \u200f "), "Alpha\n\nBeta")

    def test_make_record_is_fulltext_source_copy_with_provenance(self):
        record = make_record("en", self.sample_page(), "2026-12-04T10:00:00Z")
        self.assertIsNotNone(record)
        self.assertEqual(record["record_type"], "encyclopedia_full_article_copy")
        self.assertEqual(record["source"]["revision_id"], 456)
        self.assertIn("oldid=456", record["source"]["exact_revision_url"])
        self.assertEqual(len(record["content_hash_sha256"]), 64)
        self.assertEqual(record["quality"]["status"], "unreviewed")

    def test_make_record_rejects_short_content_and_disambiguation(self):
        page = self.sample_page()
        page["extract"] = "Too short"
        self.assertIsNone(make_record("en", page, "2026-12-04T10:00:00Z"))
        page = self.sample_page()
        page["pageprops"] = {"disambiguation": ""}
        self.assertIsNone(make_record("en", page, "2026-12-04T10:00:00Z"))

    def test_gzip_shard_round_trip(self):
        record = make_record("en", self.sample_page(), "2026-12-04T10:00:00Z")
        with tempfile.TemporaryDirectory() as tmp:
            info = write_gzip_shard("en", [record], 1, Path(tmp))
            path = Path(tmp) / "en" / "shard-000001.jsonl.gz"
            with gzip.open(path, "rt", encoding="utf-8") as handle:
                loaded = json.loads(handle.readline())
            self.assertEqual(loaded["id"], record["id"])
            self.assertEqual(info["records"], 1)
            self.assertGreater(info["size_bytes"], 0)


    @patch("scripts.ingest_full_wikipedia.request_json")
    def test_fetches_random_batch_then_full_text_for_all_page_ids(self, mock_request):
        pages = [self.sample_page(), {**self.sample_page(), "pageid": 789, "title": "Second article"}]
        mock_request.side_effect = [
            {
                "query": {"random": [{"id": 123}, {"id": 789}]},
                "continue": {"rncontinue": "cursor-1", "continue": "||"}
            },
            {"query": {"pages": pages}}
        ]
        fetched, continuation = extract_pages("en", None, 0)
        self.assertEqual(len(fetched), 2)
        self.assertEqual(continuation["rncontinue"], "cursor-1")
        self.assertEqual(mock_request.call_count, 2)
        random_params = mock_request.call_args_list[0].args[1]
        detail_params = mock_request.call_args_list[1].args[1]
        self.assertEqual(random_params["list"], "random")
        self.assertEqual(random_params["rnlimit"], 50)
        self.assertNotIn("generator", random_params)
        self.assertEqual(detail_params["pageids"], "123|789")
        self.assertNotIn("rvlimit", detail_params)


if __name__ == "__main__":
    unittest.main()
