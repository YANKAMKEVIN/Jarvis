"""Knowledge: SearXNG provider (parsing, encoding, errors)."""

import unittest
import urllib.error
import urllib.parse

from jarvis.knowledge.models import (
    SearchMode,
)
from jarvis.knowledge.searxng import SearXNGError, SearXNGProvider
from knowledge_fakes import (
    FakeResponse,
    RecordingUrlOpen,
    json_response,
)


class SearXNGProviderTest(unittest.TestCase):
    def test_parses_valid_response(self):
        opener = RecordingUrlOpen(
            json_response(
                {
                    "results": [
                        {
                            "title": "Titre",
                            "url": "https://example.com",
                            "content": "Extrait utile",
                            "publishedDate": "2026-09-19",
                            "engines": ["duckduckgo"],
                            "score": 3.5,
                        }
                    ]
                }
            )
        )
        provider = SearXNGProvider(
            base_url="http://127.0.0.1:8888",
            timeout=7,
            urlopen=opener,
        )

        results = provider.search("question")

        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].title, "Titre")
        self.assertEqual(results[0].url, "https://example.com")
        self.assertEqual(results[0].snippet, "Extrait utile")
        self.assertEqual(results[0].published_date, "2026-09-19")
        self.assertIsNone(results[0].pubdate)
        self.assertEqual(results[0].engines, ["duckduckgo"])
        self.assertEqual(opener.timeouts, [7])

    def test_parses_pubdate_from_response(self):
        opener = RecordingUrlOpen(
            json_response(
                {
                    "results": [
                        {
                            "title": "Titre",
                            "url": "https://example.com",
                            "content": "Extrait utile",
                            "publishedDate": None,
                            "pubdate": "1 hour ago",
                        }
                    ]
                }
            )
        )
        provider = SearXNGProvider(urlopen=opener)

        results = provider.search("question")

        self.assertIsNone(results[0].published_date)
        self.assertEqual(results[0].pubdate, "1 hour ago")

    def test_encodes_query_with_accents_spaces_and_special_chars(self):
        provider = SearXNGProvider(base_url="http://localhost:8888")
        query = "météo d'aujourd'hui & demain ?"

        url = provider.build_search_url(query)
        parsed = urllib.parse.urlparse(url)
        params = urllib.parse.parse_qs(parsed.query)

        self.assertEqual(params["q"], [query])
        self.assertEqual(params["format"], ["json"])

    def test_news_mode_sends_news_category(self):
        provider = SearXNGProvider(base_url="http://localhost:8888")

        url = provider.build_search_url(
            "actualités IA",
            mode=SearchMode.NEWS,
        )
        params = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)

        self.assertEqual(params["categories"], ["news"])

    def test_general_mode_does_not_force_news_category(self):
        provider = SearXNGProvider(base_url="http://localhost:8888")

        url = provider.build_search_url(
            "président actuel",
            mode=SearchMode.GENERAL,
        )
        params = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)

        self.assertNotIn("categories", params)

    def test_result_without_snippet_is_parsed(self):
        opener = RecordingUrlOpen(
            json_response(
                {
                    "results": [
                        {
                            "title": "Titre sans extrait",
                            "url": "https://example.com",
                        }
                    ]
                }
            )
        )
        provider = SearXNGProvider(urlopen=opener)

        results = provider.search("question")

        self.assertEqual(results[0].snippet, "")

    def test_invalid_json_raises_error(self):
        provider = SearXNGProvider(
            urlopen=RecordingUrlOpen(FakeResponse(b"{not json")),
        )

        with self.assertRaises(SearXNGError):
            provider.search("question")

    def test_inaccessible_searxng_raises_error(self):
        provider = SearXNGProvider(
            urlopen=RecordingUrlOpen(
                error=urllib.error.URLError("connection refused"),
            ),
        )

        with self.assertRaises(SearXNGError):
            provider.search("question")

    def test_timeout_raises_error(self):
        provider = SearXNGProvider(
            urlopen=RecordingUrlOpen(error=TimeoutError()),
        )

        with self.assertRaises(SearXNGError):
            provider.search("question")

    def test_non_200_raises_error(self):
        provider = SearXNGProvider(
            urlopen=RecordingUrlOpen(json_response({}, status=503)),
        )

        with self.assertRaises(SearXNGError):
            provider.search("question")


if __name__ == "__main__":
    unittest.main()
