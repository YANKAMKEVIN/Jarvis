"""UI tree snapshots for AccessibilityTools: capture, element serialization and handle release."""

from __future__ import annotations

from typing import Any

from jarvis.tools.accessibility_backend import (  # noqa: F401 -- re-exported
    ApplicationServicesAccessibilityBackend,
)
from jarvis.tools.accessibility_common import (  # noqa: F401 -- re-exported
    AX_ERROR_CODES,
    DEFAULT_UI_MAX_DEPTH,
    DEFAULT_UI_MAX_ELEMENTS,
    INTERESTING_ROLES,
    K_CFNUMBER_SINT32,
    K_CFSTRING_UTF8,
    K_CG_NULL_WINDOW_ID,
    K_CG_WINDOW_LIST_EXCLUDE_DESKTOP_ELEMENTS,
    K_CG_WINDOW_LIST_OPTION_ON_SCREEN_ONLY,
    MAX_UI_DEPTH,
    MAX_UI_ELEMENTS,
    SECURE_ROLES,
    SOFT_ATTRIBUTE_ERROR_CODES,
    SYSTEM_WINDOW_OWNERS,
    TEXT_ROLES,
    VALUE_SUMMARY_MAX_CHARS,
    AccessibilityError,
    CFRange,
    CGPoint,
    CGSize,
    compact_element,
    is_short_exact_query,
    match_elements,
    normalize_text,
    searchable_fields,
    should_include_element,
    strict_int,
    strip_handle,
    strip_handles,
    validate_query,
)


class AccessibilitySnapshotMixin:
    """Methods of AccessibilityTools; relies on the attributes it sets up."""

    def _snapshot_tree(
        self,
        root,
        max_depth: int,
        max_elements: int,
        retain_matches: bool = False,
    ) -> dict[str, Any]:
        elements = []
        diagnostics = []
        truncated = False
        focused_element = None

        def visit(element, path: list[int], depth: int) -> None:
            nonlocal truncated, focused_element

            if len(elements) >= max_elements:
                truncated = True
                return

            try:
                snapshot = self._snapshot_element(element, path)
            except AccessibilityError as error:
                diagnostics.append(
                    {
                        "path": path,
                        "error_code": error.code,
                    }
                )
                return

            if should_include_element(snapshot):
                snapshot["element_id"] = f"ephemeral-{len(elements) + 1}"

                if retain_matches:
                    snapshot["_handle"] = self.backend.retain(element)

                elements.append(snapshot)

                if snapshot.get("focused"):
                    focused_element = strip_handle(snapshot)

            if depth >= max_depth:
                return

            try:
                children = self.backend.children(element)
            except AccessibilityError as error:
                diagnostics.append(
                    {
                        "path": path,
                        "error_code": error.code,
                    }
                )
                return

            for index, child in enumerate(children):
                try:
                    visit(child, [*path, index], depth + 1)
                finally:
                    self.backend.release(child)

        visit(root, [], 0)

        return {
            "elements": elements if retain_matches else [strip_handle(item) for item in elements],
            "count": len(elements),
            "truncated": truncated,
            "focused_element": focused_element,
            "diagnostics": diagnostics,
        }

    def _snapshot_element(self, element, path: list[int]) -> dict[str, Any]:
        return compact_element(dict(self.backend.element_snapshot(element, path)))

    def _release_snapshot_handles(self, snapshot: dict[str, Any] | None) -> None:
        if snapshot is None:
            return

        for element in snapshot.get("elements", []):
            handle = element.get("_handle")

            if handle is not None:
                self.backend.release(handle)
