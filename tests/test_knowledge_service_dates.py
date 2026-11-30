"""Knowledge service: publication dates, relative dates and temporal status."""

import unittest
from datetime import date, datetime

from jarvis.knowledge.models import (
    SearchResult,
    TemporalStatus,
)
from jarvis.knowledge.service import KnowledgeService
from knowledge_fakes import (
    FakeBrain,
    FakeProvider,
    KnowledgeServiceTestBase,
)


class KnowledgeServiceDatesTest(KnowledgeServiceTestBase):
    def test_news_prefers_dated_results(self):
        dated = SearchResult(
            "Article date",
            "https://example.com/date",
            "Snippet date",
            published_date="2026-09-19",
        )
        undated = SearchResult(
            "Article sans date",
            "https://example.com/undated",
            "Snippet sans date",
        )
        brain = FakeBrain()
        service = KnowledgeService(
            brain=brain,
            provider=FakeProvider(results=[undated, dated]),
        )

        service.answer("Donne-moi les dernières nouvelles sur Apple")

        self.assertEqual(brain.source_batches[0][0].url, dated.url)

    def test_news_prefers_more_recent_dated_result(self):
        older = SearchResult(
            "Article ancien",
            "https://example.com/old",
            "Snippet ancien",
            published_date="2026-05-04",
        )
        recent = SearchResult(
            "Article recent",
            "https://example.com/recent",
            "Snippet recent",
            published_date="2026-09-18",
        )
        brain = FakeBrain()
        service = KnowledgeService(
            brain=brain,
            provider=FakeProvider(results=[older, recent]),
        )

        service.answer("Quelles sont les actualités IA aujourd'hui ?")

        self.assertEqual(brain.source_batches[0][0].url, recent.url)

    def test_published_date_iso_is_normalized(self):
        result = SearchResult(
            "Article",
            "https://example.com/article",
            "Snippet",
            published_date="2026-09-18T08:15:00",
        )
        service = self.make_news_service([result])

        service.answer("Quelles sont les actualités IA aujourd'hui ?")

        self.assertEqual(
            result.normalized_datetime,
            datetime(2026, 9, 18, 8, 15, 0),
        )

    def test_pubdate_absolute_is_used_when_published_date_missing(self):
        result = SearchResult(
            "Article",
            "https://example.com/article",
            "Snippet",
            pubdate="2026-05-04 07:18:00",
        )
        service = self.make_news_service([result])

        service.answer("Quelles sont les actualités IA aujourd'hui ?")

        self.assertEqual(
            result.normalized_datetime,
            datetime(2026, 5, 4, 7, 18, 0),
        )

    def test_relative_one_hour_ago_is_normalized(self):
        result = SearchResult(
            "Article",
            "https://example.com/article",
            "Snippet",
            pubdate="1 hour ago",
        )
        service = self.make_news_service([result])

        service.answer("Quelles sont les actualités IA aujourd'hui ?")

        self.assertEqual(
            result.normalized_datetime,
            datetime(2026, 9, 19, 18, 0, 0),
        )

    def test_relative_seven_hours_ago_is_normalized(self):
        result = SearchResult(
            "Article",
            "https://example.com/article",
            "Snippet",
            pubdate="7 hours ago",
        )
        service = self.make_news_service([result])

        service.answer("Quelles sont les actualités IA aujourd'hui ?")

        self.assertEqual(
            result.normalized_datetime,
            datetime(2026, 9, 19, 12, 0, 0),
        )

    def test_relative_one_day_ago_is_normalized(self):
        result = SearchResult(
            "Article",
            "https://example.com/article",
            "Snippet",
            pubdate="1 day ago",
        )
        service = self.make_news_service([result])

        service.answer("Quelles sont les actualités IA aujourd'hui ?")

        self.assertEqual(
            result.normalized_datetime,
            datetime(2026, 9, 18, 19, 0, 0),
        )

    def test_relative_plural_units_are_normalized(self):
        cases = [
            ("2 minutes ago", datetime(2026, 9, 19, 18, 58, 0)),
            ("2 hours ago", datetime(2026, 9, 19, 17, 0, 0)),
            ("2 days ago", datetime(2026, 9, 17, 19, 0, 0)),
        ]

        for pubdate, expected in cases:
            with self.subTest(pubdate=pubdate):
                result = SearchResult(
                    "Article",
                    f"https://example.com/{pubdate}",
                    "Snippet",
                    pubdate=pubdate,
                )
                service = self.make_news_service([result])

                service.answer("Quelles sont les actualités IA aujourd'hui ?")

                self.assertEqual(result.normalized_datetime, expected)

    def test_unknown_relative_date_stays_unknown(self):
        result = SearchResult(
            "Article",
            "https://example.com/article",
            "Snippet",
            pubdate="last Tuesday",
        )
        service = self.make_news_service([result])

        service.answer("Quelles sont les actualités IA aujourd'hui ?")

        self.assertIsNone(result.normalized_datetime)

    def test_missing_temporal_metadata_stays_unknown(self):
        result = SearchResult(
            "Article",
            "https://example.com/article",
            "Snippet",
        )
        service = self.make_news_service([result])

        service.answer("Quelles sont les actualités IA aujourd'hui ?")

        self.assertIsNone(result.normalized_datetime)

    def test_news_sort_uses_normalized_relative_dates(self):
        one_hour = SearchResult(
            "1h",
            "https://example.com/1h",
            "Snippet",
            pubdate="1 hour ago",
        )
        seven_hours = SearchResult(
            "7h",
            "https://example.com/7h",
            "Snippet",
            pubdate="7 hours ago",
        )
        one_day = SearchResult(
            "1d",
            "https://example.com/1d",
            "Snippet",
            pubdate="1 day ago",
        )
        absolute_old = SearchResult(
            "old",
            "https://example.com/old",
            "Snippet",
            published_date="2026-05-04",
        )
        brain = FakeBrain()
        service = KnowledgeService(
            brain=brain,
            provider=FakeProvider(
                results=[
                    absolute_old,
                    one_day,
                    seven_hours,
                    one_hour,
                ]
            ),
            now=lambda: datetime(2026, 9, 19, 19, 0, 0),
            today=lambda: date(2026, 9, 19),
        )

        service.answer("Quelles sont les actualités IA aujourd'hui ?")

        self.assertEqual(
            [result.url for result in brain.source_batches[0]],
            [
                "https://example.com/1h",
                "https://example.com/7h",
                "https://example.com/1d",
                "https://example.com/old",
            ],
        )

    def test_today_temporal_status(self):
        result = SearchResult(
            "Article today",
            "https://example.com/today",
            "Snippet",
            pubdate="1 hour ago",
        )
        service = self.make_news_service([result])

        service.answer("Quelles sont les actualités IA aujourd'hui ?")

        self.assertEqual(result.temporal_status, TemporalStatus.TODAY)

    def test_yesterday_temporal_status(self):
        result = SearchResult(
            "Article yesterday",
            "https://example.com/yesterday",
            "Snippet",
            pubdate="1 day ago",
        )
        service = self.make_news_service([result])

        service.answer("Quelles sont les actualités IA aujourd'hui ?")

        self.assertEqual(result.temporal_status, TemporalStatus.YESTERDAY)

    def test_recent_temporal_status(self):
        result = SearchResult(
            "Article recent",
            "https://example.com/recent",
            "Snippet",
            published_date="2026-05-04",
        )
        service = self.make_news_service([result])

        service.answer("Quelles sont les actualités IA aujourd'hui ?")

        self.assertEqual(result.temporal_status, TemporalStatus.RECENT)

    def test_unknown_temporal_status(self):
        result = SearchResult(
            "Article unknown",
            "https://example.com/unknown",
            "Snippet",
        )
        service = self.make_news_service([result])

        service.answer("Quelles sont les actualités IA aujourd'hui ?")

        self.assertEqual(result.temporal_status, TemporalStatus.UNKNOWN)


if __name__ == "__main__":
    unittest.main()
