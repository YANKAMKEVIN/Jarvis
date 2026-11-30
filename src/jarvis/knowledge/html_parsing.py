"""HTML helpers for the keyless web provider: text extraction and DuckDuckGo result parsing."""

from __future__ import annotations

import html
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser

from jarvis.knowledge.keyless import _NON_TEXT_TAGS


def _strip_html(markup: str) -> str:
    extractor = _TextExtractor()
    try:
        extractor.feed(markup)
    except Exception:
        return ""
    return " ".join("".join(extractor.chunks).split())


# A boundary between these is a word boundary, even with no whitespace in the markup.
_BLOCK_TAGS = frozenset(
    {
        "address",
        "article",
        "aside",
        "blockquote",
        "br",
        "dd",
        "div",
        "dl",
        "dt",
        "figcaption",
        "figure",
        "footer",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "header",
        "hr",
        "li",
        "main",
        "nav",
        "ol",
        "p",
        "pre",
        "section",
        "table",
        "td",
        "th",
        "title",
        "tr",
        "ul",
    }
)


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.chunks: list[str] = []
        self._skipping: list[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag in _NON_TEXT_TAGS:
            self._skipping.append(tag)
        elif tag in _BLOCK_TAGS:
            self.chunks.append(" ")

    def handle_endtag(self, tag: str) -> None:
        if self._skipping and self._skipping[-1] == tag:
            self._skipping.pop()
        elif tag in _BLOCK_TAGS:
            self.chunks.append(" ")

    def handle_data(self, data: str) -> None:
        if not self._skipping:
            self.chunks.append(data)


class _DuckDuckGoResultParser(HTMLParser):
    """Pull (title, url, snippet) tuples from DuckDuckGo's HTML results page.

    Result links carry class 'result__a' and a redirect href of the form
    //duckduckgo.com/l/?uddg=<encoded target>; snippets carry 'result__snippet'.
    Unknown markup is ignored, so a layout change degrades to fewer or no
    results instead of an error.
    """

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.results: list[tuple[str, str, str]] = []
        self._in_title = False
        self._in_snippet = False
        self._snippet_depth = 0
        self._title_parts: list[str] = []
        self._snippet_parts: list[str] = []
        self._pending_url: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self._in_snippet:
            if tag not in {"br", "img", "hr", "input", "meta", "link"}:
                self._snippet_depth += 1
            return
        attributes = {key: value or "" for key, value in attrs}
        classes = attributes.get("class", "")
        if tag == "a" and "result__a" in classes:
            self._in_title = True
            self._title_parts = []
            self._pending_url = _decode_ddg_href(attributes.get("href", ""))
        elif ("result__snippet" in classes) and tag in ("a", "div", "span"):
            self._in_snippet = True
            self._snippet_depth = 1
            self._snippet_parts = []

    def handle_endtag(self, tag: str) -> None:
        if self._in_title and tag == "a":
            self._in_title = False
            title = " ".join("".join(self._title_parts).split())
            url = self._pending_url or ""
            self.results.append((title, url, ""))
            self._pending_url = None
        elif self._in_snippet:
            if tag in {"br", "img", "hr", "input", "meta", "link"}:
                return
            self._snippet_depth -= 1
            if self._snippet_depth > 0:
                return
            self._in_snippet = False
            snippet = " ".join("".join(self._snippet_parts).split())
            if snippet and self.results:
                title, url, _ = self.results[-1]
                self.results[-1] = (title, url, snippet)

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self._title_parts.append(data)
        elif self._in_snippet:
            self._snippet_parts.append(data)


def _decode_ddg_href(href: str) -> str:
    if not href:
        return ""
    href = html.unescape(href)
    if href.startswith("//"):
        href = "https:" + href
    parsed = urllib.parse.urlparse(href)
    if "duckduckgo.com" in parsed.netloc and parsed.path.startswith("/l/"):
        target = urllib.parse.parse_qs(parsed.query).get("uddg")
        if target:
            return target[0]
    return href
