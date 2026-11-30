"""Recipient checks for MessagingCapability: open the right conversation and prove it is the right one."""

from __future__ import annotations

from typing import Any

from jarvis.capabilities import messaging as _messaging  # late lookups: patchable, no cycle
from jarvis.capabilities.results import ToolResult
from jarvis.tools.accessibility import normalize_text


class MessagingRecipientMixin:
    """Methods of MessagingCapability; relies on the attributes it sets up."""

    def verify_recipient(self, app_name: str, expected_recipient: str) -> ToolResult:
        if not isinstance(app_name, str) or not app_name.strip():
            return ToolResult.failure(
                action="verify_recipient",
                message="Le nom de l'application de messagerie est obligatoire.",
                error_code="invalid_app_name",
            )

        if not isinstance(expected_recipient, str) or not expected_recipient.strip():
            return ToolResult.failure(
                action="verify_recipient",
                message="Le destinataire attendu est obligatoire.",
                error_code="invalid_recipient",
            )

        if self.is_api_app(app_name):
            return self.telegram.resolve(expected_recipient)

        needle = normalize_text(expected_recipient)

        if len(needle) < _messaging.MIN_RECIPIENT_LENGTH:
            return ToolResult.failure(
                action="verify_recipient",
                message="Le destinataire attendu est trop court pour etre verifie.",
                error_code="invalid_recipient",
            )

        active = self.windows.get_active_window()

        if not active.ok:
            return ToolResult.failure(
                action="verify_recipient",
                message=(
                    "Impossible de lire la fenetre active pour verifier le "
                    "destinataire ; aucun envoi n'a ete prepare."
                ),
                error_code=active.error_code or "no_window",
            )

        observed_app = active.data.get("target_app")

        if not self._same_app(app_name, observed_app):
            return ToolResult(
                ok=False,
                action="verify_recipient",
                message=(
                    f"{app_name} n'est pas l'application active. Ouvre la "
                    "conversation voulue avant l'envoi."
                ),
                data={
                    "recipient_verified": False,
                    "reason": "active_app_mismatch",
                    "observed_app": observed_app,
                },
                error_code="recipient_not_verified",
            )

        inspected = self.ui_accessibility.inspect_ui(max_depth=6, max_elements=150)

        if not inspected.ok:
            return ToolResult.failure(
                action="verify_recipient",
                message=(
                    "Impossible d'inspecter la fenetre pour verifier le "
                    "destinataire ; aucun envoi n'a ete prepare."
                ),
                error_code=inspected.error_code or "inspect_failed",
            )

        headers = self._header_elements(inspected.data.get("elements", []))

        if not headers:
            return ToolResult(
                ok=False,
                action="verify_recipient",
                message=(
                    "Impossible de localiser l'en-tete de la conversation pour "
                    "verifier le destinataire ; rien n'a ete prepare."
                ),
                data={
                    "recipient_verified": False,
                    "reason": "conversation_header_not_found",
                    "target_app": observed_app,
                },
                error_code="recipient_not_verified",
            )

        if not self._header_matches(needle, headers):
            return ToolResult(
                ok=False,
                action="verify_recipient",
                message=(
                    "La conversation ouverte ne correspond pas au destinataire "
                    "attendu. Ouvre la bonne conversation ; rien n'a ete prepare."
                ),
                data={
                    "recipient_verified": False,
                    "reason": "header_mismatch",
                    "target_app": observed_app,
                },
                error_code="recipient_not_verified",
            )

        return ToolResult.success(
            action="verify_recipient",
            message="Le destinataire de la conversation ouverte a ete verifie.",
            recipient_verified=True,
            target_app=observed_app,
            recipient_length=len(expected_recipient),
        )

    def ensure_recipient(self, app_name: str, expected_recipient: str) -> ToolResult:
        """Guarantee the intended recipient's chat is open, navigating if needed.

        Verifies the open conversation; if it is the wrong chat (or the app is
        not frontmost) and the app supports contact search, navigates to the
        recipient and verifies again. Returns a verified result, or a fail-safe
        refusal — the send is only prepared when this returns ok.
        """
        last = self.verify_recipient(app_name, expected_recipient)
        if last.ok or self.is_api_app(app_name):
            # API resolution is already exhaustive: no UI navigation to retry.
            return last

        resolvable = (
            last.error_code == "recipient_not_verified"
            and last.data.get("reason") in _messaging._NAVIGABLE_REASONS
            and self.search_query(app_name) is not None
        )
        if not resolvable:
            # A definitive wrong chat with no search path won't fix itself.
            return last

        # Bringing the app frontmost and revealing the search field is timing-
        # sensitive (today's no_window / search_field_not_found were transient).
        # Retry only when navigation itself FAILS; if it succeeds but opens the
        # wrong chat, that is a real mismatch -- refuse at once without re-typing.
        for attempt in range(self.navigate_attempts):
            navigation = self.navigate_to_recipient(app_name, expected_recipient)
            if navigation.ok:
                # Re-verify against the header AFTER navigating: the safety net.
                # If the wrong chat (or none) opened, this refuses; nothing is sent.
                return self.verify_recipient(app_name, expected_recipient)

            last = navigation
            if attempt < self.navigate_attempts - 1:
                self.sleeper(self.retry_settle_seconds)

        return last

    def navigate_to_recipient(self, app_name: str, expected_recipient: str) -> ToolResult:
        """Open the app, search the recipient by name and open the top result.

        Mechanical only (focus search, type, Enter); correctness is confirmed by
        the caller's re-verification of the conversation header. Non-destructive:
        it never sends anything.
        """
        query = self.search_query(app_name)

        if query is None:
            return ToolResult.failure(
                action="navigate_to_recipient",
                message="La recherche de contact n'est pas supportee pour cette application.",
                error_code="search_not_supported",
            )

        opened = self.apps.open_app(app_name)

        if not opened.ok:
            return ToolResult.failure(
                action="navigate_to_recipient",
                message=f"Impossible d'ouvrir {app_name}.",
                error_code=opened.error_code or "system_error",
            )

        focused = self.windows.focus_window(app_name)

        if not focused.ok or focused.data.get("state_confirmed") is not True:
            return ToolResult.failure(
                action="navigate_to_recipient",
                message=f"Impossible de mettre {app_name} au premier plan.",
                error_code=focused.error_code or "no_window",
            )

        # Focus the search field by AXPress, not AXSetFocused: like the WhatsApp
        # composer, the search field never confirms programmatic focus, but it
        # honors a press and then real keystrokes land in it. Correctness is
        # still guaranteed by the caller re-verifying the conversation header.
        search = self.ui_accessibility.activate_ui_element(query)

        if not search.ok:
            return ToolResult.failure(
                action="navigate_to_recipient",
                message="Le champ de recherche n'a pas pu etre active.",
                error_code=search.error_code or "search_field_not_found",
            )

        # Clear any residual search text first, then re-focus, so the contact
        # query is exactly `expected_recipient` and not corrupted by leftovers.
        self.ui_accessibility.set_value(query, "")
        self.ui_accessibility.activate_ui_element(query)

        self.sleeper(self.search_settle_seconds)
        typed = self.keyboard.type_text(expected_recipient)

        if typed.data.get("command_executed") is not True:
            return ToolResult.failure(
                action="navigate_to_recipient",
                message="La saisie du nom dans la recherche a echoue.",
                error_code=typed.error_code or "command_not_executed",
            )

        self.sleeper(self.search_settle_seconds)

        entered = self.keyboard.press_key("enter")

        if entered.data.get("command_executed") is not True:
            return ToolResult.failure(
                action="navigate_to_recipient",
                message="L'ouverture du resultat de recherche a echoue.",
                error_code=entered.error_code or "command_not_executed",
            )

        self.sleeper(self.search_settle_seconds)

        return ToolResult.success(
            action="navigate_to_recipient",
            message="Navigation vers le contact envoyee ; verification en cours.",
            target_app=app_name,
            recipient_length=len(expected_recipient),
        )

    def _header_elements(self, elements: Any) -> list[dict[str, Any]]:
        if not isinstance(elements, list):
            return []

        return [
            element
            for element in elements
            if isinstance(element, dict) and element.get("identifier") in self.header_identifiers
        ]

    @staticmethod
    def _header_matches(needle: str, headers: list[dict[str, Any]]) -> bool:
        for header in headers:
            for field in _messaging._HEADER_LABEL_FIELDS:
                value = header.get(field)

                if isinstance(value, str) and needle in normalize_text(value):
                    return True

        return False

    @staticmethod
    def _same_app(expected: str, observed: Any) -> bool:
        if not isinstance(expected, str) or not isinstance(observed, str):
            return False

        return expected.strip().casefold() == observed.strip().casefold()
