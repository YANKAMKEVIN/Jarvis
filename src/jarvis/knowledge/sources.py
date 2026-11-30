"""Search results: source type, generic section pages, text normalization."""
import re
import unicodedata
import urllib.parse

from jarvis.knowledge.models import SearchResult, SourceReference, SourceType


class SourceClassificationMixin:
    """Source handling of KnowledgeService."""

    @classmethod
    def _assign_source_types(cls, results: list[SearchResult]) -> None:
        for result in results:
            result.source_type = cls._classify_source_type(result.url)

    @staticmethod
    def _classify_source_type(url: str) -> SourceType:
        hostname = urllib.parse.urlparse(url).hostname or ""
        hostname = hostname.lower()

        if hostname.startswith("www."):
            hostname = hostname[4:]

        official_domains = {
            "elysee.fr",
            "gouvernement.fr",
            "info.gouv.fr",
            "service-public.fr",
        }

        if hostname in official_domains or any(
            hostname.endswith(f".{domain}")
            for domain in official_domains
        ):
            return SourceType.OFFICIAL

        if hostname == "wikipedia.org" or hostname.endswith(".wikipedia.org"):
            return SourceType.REFERENCE

        news_markers = (
            "news.",
            "lemonde.fr",
            "lefigaro.fr",
            "france24.com",
            "bbc.com",
            "reuters.com",
        )

        if hostname.startswith(news_markers) or hostname in news_markers:
            return SourceType.NEWS

        return SourceType.OTHER

    @staticmethod
    def _looks_like_generic_section(result: SearchResult) -> bool:
        if result.published_date:
            return False

        parsed = urllib.parse.urlparse(result.url)
        path = parsed.path.rstrip("/").lower()
        title = SourceClassificationMixin._normalize(result.title)

        section_markers = (
            "/tag/",
            "/tags/",
            "/topic/",
            "/topics/",
            "/rubrique/",
            "/dossier/",
            "/category/",
            "/categories/",
        )

        if any(marker in path for marker in section_markers):
            return True

        last_segment = path.rsplit("/", 1)[-1]

        broad_titles = {
            "actualite intelligence artificielle",
            "actualites intelligence artificielle",
            "intelligence artificielle",
        }

        if last_segment in {
            "actualite",
            "actualites",
            "ai",
            "ia",
            "intelligence-artificielle",
            "tech",
            "technologie",
        }:
            return title in broad_titles

        return title in broad_titles

    @staticmethod
    def _normalize(text: str) -> str:
        text = text.lower()
        text = "".join(
            char
            for char in unicodedata.normalize("NFD", text)
            if unicodedata.category(char) != "Mn"
        )
        text = re.sub(r"[^a-z0-9àâçéèêëîïôûùüÿñæœ\s']", " ", text)
        text = text.replace("'", " ")
        return " ".join(text.split())

    @staticmethod
    def _source_references(
        results: list[SearchResult],
    ) -> list[SourceReference]:
        return [
            SourceReference(
                title=result.title or result.url,
                url=result.url,
            )
            for result in results
        ]
