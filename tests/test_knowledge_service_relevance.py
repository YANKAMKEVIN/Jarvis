"""Knowledge service: topic relevance, source types and undated results."""

import unittest
from datetime import date, datetime

from jarvis.knowledge.models import (
    SearchResult,
    SourceType,
)
from jarvis.knowledge.service import KnowledgeService
from knowledge_fakes import (
    FakeBrain,
    FakeProvider,
    KnowledgeServiceTestBase,
)


class KnowledgeServiceRelevanceTest(KnowledgeServiceTestBase):
    def test_news_relevance_beats_recency(self):
        off_topic_recent = SearchResult(
            "Foire d'Evreux 2026 : le programme complet",
            "https://example.com/foire",
            "La foire ouvre ses portes.",
            pubdate="25 minutes ago",
        )
        relevant_older = SearchResult(
            "Une erreur liee a l'intelligence artificielle secoue une entreprise",
            "https://example.com/ia",
            "Un systeme automatise est mis en cause.",
            pubdate="4 hours ago",
        )
        brain = FakeBrain()
        service = KnowledgeService(
            brain=brain,
            provider=FakeProvider(results=[off_topic_recent, relevant_older]),
            now=lambda: datetime(2026, 9, 19, 21, 45, 0),
            today=lambda: date(2026, 9, 19),
        )

        service.answer(
            "Quelles sont les principales actualités sur l'intelligence artificielle aujourd'hui ?"
        )

        self.assertEqual(brain.source_batches[0][0].url, relevant_older.url)

    def test_ia_alias_matches_intelligence_artificielle_topic(self):
        relevant = SearchResult(
            "Virginia Dignum, specialiste de l'ethique et de l'IA",
            "https://example.com/ia",
            "Interview sur les risques des systemes automatises.",
            pubdate="4 hours ago",
        )
        off_topic = SearchResult(
            "Spotify et Deezer changent leurs tarifs",
            "https://example.com/music",
            "Les plateformes ajustent leurs offres.",
            pubdate="1 hour ago",
        )
        brain = FakeBrain()
        service = KnowledgeService(
            brain=brain,
            provider=FakeProvider(results=[off_topic, relevant]),
            now=lambda: datetime(2026, 9, 19, 21, 45, 0),
        )

        service.answer(
            "Quelles sont les principales actualités sur l'intelligence artificielle aujourd'hui ?"
        )

        self.assertEqual(brain.source_batches[0][0].url, relevant.url)

    def test_title_match_beats_snippet_match(self):
        title_match = SearchResult(
            "Intelligence artificielle : Gemini presente une nouveaute",
            "https://example.com/title",
            "Annonce produit.",
            pubdate="4 hours ago",
        )
        snippet_match = SearchResult(
            "Une annonce technologique importante",
            "https://example.com/snippet",
            "Le sujet concerne l'intelligence artificielle.",
            pubdate="4 hours ago",
        )
        brain = FakeBrain()
        service = KnowledgeService(
            brain=brain,
            provider=FakeProvider(results=[snippet_match, title_match]),
            now=lambda: datetime(2026, 9, 19, 21, 45, 0),
        )

        service.answer(
            "Quelles sont les principales actualités sur l'intelligence artificielle aujourd'hui ?"
        )

        self.assertEqual(brain.source_batches[0][0].url, title_match.url)

    def test_recency_breaks_equal_relevance_ties(self):
        older = SearchResult(
            "Intelligence artificielle : une annonce",
            "https://example.com/older",
            "Snippet",
            pubdate="7 hours ago",
        )
        newer = SearchResult(
            "Intelligence artificielle : une autre annonce",
            "https://example.com/newer",
            "Snippet",
            pubdate="1 hour ago",
        )
        brain = FakeBrain()
        service = KnowledgeService(
            brain=brain,
            provider=FakeProvider(results=[older, newer]),
            now=lambda: datetime(2026, 9, 19, 21, 45, 0),
        )

        service.answer(
            "Quelles sont les principales actualités sur l'intelligence artificielle aujourd'hui ?"
        )

        self.assertEqual(brain.source_batches[0][0].url, newer.url)

    def test_off_topic_results_are_removed_when_enough_relevant_results_exist(self):
        relevant_one = SearchResult(
            "Intelligence artificielle : Gemini progresse",
            "https://example.com/gemini",
            "Snippet",
            pubdate="4 hours ago",
        )
        relevant_two = SearchResult(
            "Une erreur liee a l'intelligence artificielle",
            "https://example.com/error",
            "Snippet",
            pubdate="6 hours ago",
        )
        off_topic = SearchResult(
            "Foire d'Evreux 2026",
            "https://example.com/foire",
            "Snippet",
            pubdate="25 minutes ago",
        )
        brain = FakeBrain()
        service = KnowledgeService(
            brain=brain,
            provider=FakeProvider(
                results=[
                    off_topic,
                    relevant_one,
                    relevant_two,
                ]
            ),
            now=lambda: datetime(2026, 9, 19, 21, 45, 0),
        )

        service.answer(
            "Quelles sont les principales actualités sur l'intelligence artificielle aujourd'hui ?"
        )

        self.assertEqual(
            [result.url for result in brain.source_batches[0]],
            [
                "https://example.com/gemini",
                "https://example.com/error",
            ],
        )

    def test_news_falls_back_when_no_result_matches_topic_terms(self):
        results = [
            SearchResult(
                "Foire d'Evreux 2026",
                "https://example.com/foire",
                "Snippet",
                pubdate="25 minutes ago",
            ),
            SearchResult(
                "Spotify et Deezer changent leurs tarifs",
                "https://example.com/music",
                "Snippet",
                pubdate="1 hour ago",
            ),
        ]
        brain = FakeBrain()
        service = KnowledgeService(
            brain=brain,
            provider=FakeProvider(results=results),
            now=lambda: datetime(2026, 9, 19, 21, 45, 0),
        )

        service.answer(
            "Quelles sont les principales actualités sur l'intelligence artificielle aujourd'hui ?"
        )

        self.assertEqual(len(brain.source_batches[0]), 2)

    def test_generic_temporal_words_are_not_topic_terms(self):
        topics = KnowledgeService._extract_topic_terms(
            "Quelles sont les principales actualités sur l'intelligence artificielle aujourd'hui ?"
        )
        flattened = set().union(*topics)

        self.assertNotIn("actualites", flattened)
        self.assertNotIn("principales", flattened)
        self.assertNotIn("aujourd", flattened)
        self.assertIn("intelligence artificielle", flattened)

    def test_source_type_classification(self):
        cases = [
            ("https://www.elysee.fr/", SourceType.OFFICIAL),
            ("https://info.gouv.fr/actualite", SourceType.OFFICIAL),
            ("https://fr.wikipedia.org/wiki/Emmanuel_Macron", SourceType.REFERENCE),
            ("https://example.com/article", SourceType.OTHER),
        ]

        for url, expected in cases:
            with self.subTest(url=url):
                self.assertEqual(
                    KnowledgeService._classify_source_type(url),
                    expected,
                )

    def test_source_type_does_not_trigger_system_action(self):
        result = SearchResult(
            "Président de la République française",
            "https://www.elysee.fr/",
            "Emmanuel Macron est mentionne dans ce resultat.",
        )
        brain = FakeBrain()
        service = KnowledgeService(
            brain=brain,
            provider=FakeProvider(results=[result]),
        )

        service.answer("Qui est actuellement le président de France ?")

        self.assertEqual(result.source_type, SourceType.OFFICIAL)
        self.assertEqual(brain.source_batches[0][0].url, result.url)

    def test_news_discards_generic_section_when_articles_exist(self):
        generic = SearchResult(
            "Intelligence artificielle",
            "https://example.com/intelligence-artificielle",
            "Page de rubrique",
        )
        article = SearchResult(
            "Une annonce IA importante",
            "https://example.com/2026/09/19/annonce-ia",
            "Article precis",
            published_date="2026-09-19",
        )
        brain = FakeBrain()
        service = KnowledgeService(
            brain=brain,
            provider=FakeProvider(results=[generic, article]),
        )

        answer = service.answer("Quelles sont les actualités IA aujourd'hui ?")

        self.assertEqual(
            [source.url for source in answer.sources],
            [article.url],
        )

    def test_news_without_dates_does_not_crash_or_drop_all_results(self):
        provider = FakeProvider(
            results=[
                SearchResult(
                    "Article sans date",
                    "https://example.com/article-sans-date",
                    "Snippet utile",
                )
            ]
        )
        service = KnowledgeService(
            brain=FakeBrain(),
            provider=provider,
        )

        answer = service.answer("Quoi de neuf en intelligence artificielle ?")

        self.assertTrue(answer.external_knowledge_retrieved)
        self.assertEqual(
            [source.url for source in answer.sources],
            ["https://example.com/article-sans-date"],
        )

    def test_missing_published_date_stays_unknown(self):
        result = SearchResult(
            "Article sans date",
            "https://example.com/article",
            "Snippet",
        )
        brain = FakeBrain()
        service = KnowledgeService(
            brain=brain,
            provider=FakeProvider(results=[result]),
        )

        service.answer("Quoi de neuf en intelligence artificielle ?")

        self.assertIsNone(brain.source_batches[0][0].published_date)
        self.assertIsNone(brain.source_batches[0][0].normalized_datetime)

    def test_does_not_invent_date_from_url(self):
        result = SearchResult(
            "Article URL datee",
            "https://example.com/20260918/article",
            "Snippet",
        )
        brain = FakeBrain()
        service = KnowledgeService(
            brain=brain,
            provider=FakeProvider(results=[result]),
        )

        service.answer("Quelles sont les actualités IA aujourd'hui ?")

        self.assertIsNone(brain.source_batches[0][0].published_date)


if __name__ == "__main__":
    unittest.main()
