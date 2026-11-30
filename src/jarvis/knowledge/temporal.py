"""Publication dates of search results: parsing, normalization, temporal status."""
import re
from collections.abc import Callable
from datetime import date, datetime, timedelta

from jarvis.knowledge.models import SearchResult, TemporalStatus


class TemporalMetadataMixin:
    """Date handling of KnowledgeService (needs ``self.now``)."""

    now: Callable[[], datetime]

    def _normalize_temporal_metadata(
        self,
        results: list[SearchResult],
    ) -> None:
        for result in results:
            result.normalized_datetime = self._normalize_result_datetime(result)

    def _normalize_result_datetime(
        self,
        result: SearchResult,
    ) -> datetime | None:
        return (
            self._parse_absolute_datetime(result.published_date)
            or self._parse_absolute_datetime(result.pubdate)
            or self._parse_relative_datetime(result.pubdate)
        )

    @staticmethod
    def _parse_absolute_datetime(value: str | None) -> datetime | None:
        if not value:
            return None

        text = str(value).strip()

        for date_format in (
            "%Y-%m-%d",
            "%Y-%m-%d %H:%M:%S",
            "%Y-%m-%dT%H:%M:%S",
            "%Y-%m-%dT%H:%M:%S%z",
        ):
            try:
                return datetime.strptime(text, date_format)
            except ValueError:
                pass

        if text.endswith("Z"):
            try:
                return datetime.fromisoformat(
                    text[:-1] + "+00:00"
                )
            except ValueError:
                return None

        try:
            return datetime.fromisoformat(text)
        except ValueError:
            return None

    def _parse_relative_datetime(
        self,
        value: str | None,
    ) -> datetime | None:
        if not value:
            return None

        match = re.fullmatch(
            r"\s*(\d+)\s+(minute|minutes|hour|hours|day|days)\s+ago\s*",
            str(value).lower(),
        )

        if not match:
            return None

        amount = int(match.group(1))
        unit = match.group(2)

        if unit.startswith("minute"):
            delta = timedelta(minutes=amount)
        elif unit.startswith("hour"):
            delta = timedelta(hours=amount)
        else:
            delta = timedelta(days=amount)

        return self.now() - delta

    @staticmethod
    def _assign_temporal_statuses(
        results: list[SearchResult],
        current_date: date | None,
    ) -> None:
        yesterday = (
            current_date - timedelta(days=1)
            if current_date is not None
            else None
        )

        for result in results:
            if result.normalized_datetime is None:
                result.temporal_status = TemporalStatus.UNKNOWN
                continue

            if current_date is None:
                result.temporal_status = TemporalStatus.RECENT
                continue

            result_date = result.normalized_datetime.date()

            if result_date == current_date:
                result.temporal_status = TemporalStatus.TODAY
            elif result_date == yesterday:
                result.temporal_status = TemporalStatus.YESTERDAY
            else:
                result.temporal_status = TemporalStatus.RECENT
