from __future__ import annotations

import time

from jarvis.capabilities.apps import AppCapability
from jarvis.capabilities.keyboard import KeyboardCapability
from jarvis.capabilities.messaging_recipient import MessagingRecipientMixin
from jarvis.capabilities.results import ToolResult
from jarvis.capabilities.ui_accessibility import UIAccessibilityCapability
from jarvis.capabilities.windows import WindowCapability

# Label fields checked on the conversation header element. AXValue is never
# read. Message bubbles are never scanned, so a name that merely appears inside
# a message cannot be mistaken for the open conversation's recipient.
_HEADER_LABEL_FIELDS = ("description", "title")
MIN_RECIPIENT_LENGTH = 2

# Accessibility identifiers of the "who am I talking to" header, per messaging
# app. Extensible: add an app's header id here rather than branching on the app
# name. WhatsApp exposes the open conversation's recipient as the description of
# NavigationBar_HeaderViewButton.
DEFAULT_CONVERSATION_HEADER_IDENTIFIERS = ("NavigationBar_HeaderViewButton",)

# Accessibility query that focuses the message composer, per app. The value is
# an AX identifier (matched by focus_ui_element), which is stable and
# locale-independent, unlike the visible placeholder text. Extensible per app.
DEFAULT_COMPOSER_QUERIES = {
    "whatsapp": "ChatBar_ComposerTextView",
}

# AX query that focuses the contact/conversation search field, per app. Used to
# navigate to a recipient by name before sending.
DEFAULT_SEARCH_QUERIES = {
    "whatsapp": "TokenizedSearchBar_TextView",
}

# AX identifier of the "send" button, per app. Pressing it is more reliable than
# a Return keystroke and needs no composer focus (which some apps, e.g. the
# WhatsApp Catalyst app, never confirm).
DEFAULT_SEND_BUTTON_QUERIES = {
    "whatsapp": "ChatBar_SendButton",
}

# Messaging apps reached through an account API instead of their UI. Telegram's
# native macOS app exposes nothing of its window to Accessibility, so its
# conversation header can never be verified on screen; the API resolves the
# recipient against the user's own chats instead (see capabilities/telegram.py).
API_MESSAGING_APPS = frozenset({"telegram"})

# Reasons from verify_recipient that navigation can try to resolve (wrong chat
# open, or the app not frontmost). Anything else is a hard refusal.
_NAVIGABLE_REASONS = {
    "header_mismatch",
    "conversation_header_not_found",
    "active_app_mismatch",
}


class MessagingCapability(MessagingRecipientMixin):
    """Safety checks for sending messages to people, on top of confirmation.

    The main risk of sending a message is reaching the wrong recipient, not the
    typing. verify_recipient confirms that the conversation currently in front
    belongs to the intended app and visibly names the intended recipient; it
    fails safe (refuses) when it cannot prove this, so the send is never
    prepared against the wrong chat. It never reads message content (AXValue).
    """

    DEFAULT_SEARCH_SETTLE_SECONDS = 0.4
    # Bringing an app frontmost and revealing its search field is timing-
    # sensitive: a first pass can see the wrong window or a not-yet-ready field.
    # Retrying the verify/navigate cycle a few times absorbs that.
    DEFAULT_NAVIGATE_ATTEMPTS = 3
    DEFAULT_RETRY_SETTLE_SECONDS = 0.6
    # WhatsApp sometimes hasn't rendered the conversation pane (composer) yet,
    # or the window is too narrow to show it; retry focusing the composer while
    # bringing the app frontmost and, as a fallback, widening the window.
    DEFAULT_COMPOSER_WAIT_ATTEMPTS = 4

    def __init__(
        self,
        windows: WindowCapability | None = None,
        ui_accessibility: UIAccessibilityCapability | None = None,
        apps: AppCapability | None = None,
        keyboard: KeyboardCapability | None = None,
        header_identifiers: tuple[str, ...] | None = None,
        composer_queries: dict[str, str] | None = None,
        search_queries: dict[str, str] | None = None,
        search_settle_seconds: float = DEFAULT_SEARCH_SETTLE_SECONDS,
        navigate_attempts: int = DEFAULT_NAVIGATE_ATTEMPTS,
        retry_settle_seconds: float = DEFAULT_RETRY_SETTLE_SECONDS,
        composer_wait_attempts: int = DEFAULT_COMPOSER_WAIT_ATTEMPTS,
        sleeper=None,
        telegram=None,
    ):
        self.windows = windows if windows is not None else WindowCapability()
        self.ui_accessibility = (
            ui_accessibility if ui_accessibility is not None else UIAccessibilityCapability()
        )
        self.apps = apps if apps is not None else AppCapability()
        self.keyboard = keyboard if keyboard is not None else KeyboardCapability()
        self.header_identifiers = (
            tuple(header_identifiers)
            if header_identifiers is not None
            else DEFAULT_CONVERSATION_HEADER_IDENTIFIERS
        )
        source = composer_queries if composer_queries is not None else DEFAULT_COMPOSER_QUERIES
        self._composer_queries = {key.casefold(): value for key, value in source.items()}
        search_source = search_queries if search_queries is not None else DEFAULT_SEARCH_QUERIES
        self._search_queries = {key.casefold(): value for key, value in search_source.items()}
        self._send_button_queries = {
            key.casefold(): value for key, value in DEFAULT_SEND_BUTTON_QUERIES.items()
        }
        self.search_settle_seconds = max(0.0, float(search_settle_seconds))
        self.navigate_attempts = max(1, int(navigate_attempts))
        self.retry_settle_seconds = max(0.0, float(retry_settle_seconds))
        self.composer_wait_attempts = max(1, int(composer_wait_attempts))
        self.sleeper = sleeper if sleeper is not None else time.sleep
        self._telegram = telegram

    @property
    def telegram(self):
        # Lazy: building the API backend reads credentials (env / Keychain).
        if self._telegram is None:
            from jarvis.capabilities.telegram import TelegramMessaging

            self._telegram = TelegramMessaging()
        return self._telegram

    @staticmethod
    def is_api_app(app_name: str) -> bool:
        """Whether this messaging app is driven by its account API, not its UI."""
        return isinstance(app_name, str) and app_name.strip().casefold() in API_MESSAGING_APPS

    def supports_verified_send(self, app_name: str) -> bool:
        """Whether a verified send path (UI composer or account API) exists."""
        return self.is_api_app(app_name) or self.supports_composer_send(app_name)

    def requires_recipient(self, app_name: str) -> bool:
        """API sends always target a named recipient: there is no "open chat"."""
        return self.is_api_app(app_name)

    def requires_unlocked_screen(self, app_name: str) -> bool:
        """UI-driven sends need an unlocked screen; API sends do not."""
        return not self.is_api_app(app_name)

    def search_query(self, app_name: str) -> str | None:
        if not isinstance(app_name, str):
            return None

        return self._search_queries.get(app_name.strip().casefold())

    def composer_query(self, app_name: str) -> str | None:
        """AX query that focuses the composer of a known messaging app."""
        if not isinstance(app_name, str):
            return None

        return self._composer_queries.get(app_name.strip().casefold())

    def send_button_query(self, app_name: str) -> str | None:
        """AX query for the send button of a known messaging app."""
        if not isinstance(app_name, str):
            return None

        return self._send_button_queries.get(app_name.strip().casefold())

    def supports_composer_send(self, app_name: str) -> bool:
        """Whether the verified composer-send path exists for this app."""
        return bool(self.composer_query(app_name) and self.send_button_query(app_name))

    def send_text(self, app_name: str, text: str, recipient: str | None = None) -> ToolResult:
        """Send a message: focus the composer, type, then press send.

        The WhatsApp composer ignores programmatic focus (AXFocused never
        confirms) and does not treat a set AXValue as real input (the send
        button stays hidden). It does honor AXPress to focus, and real
        keystrokes register as input and reveal the send button. So: press the
        composer to focus it, type the text, then press the send button. The
        send button only exists once text has actually been entered, so its
        absence means the text did not register -- we then report a clean
        failure and send nothing. Delivery is checked by "verify, don't
        assume": the composer emptying after the press is state_confirmed.
        """
        if not isinstance(text, str) or not text.strip():
            return ToolResult.failure(
                action="send_text",
                message="Le message a envoyer est vide.",
                error_code="invalid_text",
            )

        if self.is_api_app(app_name):
            if not isinstance(recipient, str) or not recipient.strip():
                return ToolResult.failure(
                    action="send_text",
                    message="Le destinataire est obligatoire pour un envoi Telegram.",
                    error_code="invalid_recipient",
                )
            return self.telegram.send(recipient, text)

        composer = self.composer_query(app_name)
        send_button = self.send_button_query(app_name)
        if not composer or not send_button:
            return ToolResult.failure(
                action="send_text",
                message="L'envoi par champ de saisie n'est pas supporte pour cette application.",
                error_code="composer_unsupported",
            )

        # Bring WhatsApp frontmost first: keystrokes go to the frontmost app, so
        # focusing only the composer element is not enough -- the window must be
        # key for the typing to land.
        self.windows.focus_window(app_name)
        self.sleeper(self.search_settle_seconds)

        # Ensure the composer is present and focused. WhatsApp sometimes hasn't
        # rendered the conversation pane, or the window is too narrow to show it,
        # so retry while bringing the app frontmost and then widening the window.
        focus = self._focus_composer(app_name, composer)
        if not focus.ok:
            return ToolResult(
                ok=False,
                action="send_text",
                message=(
                    "Le champ de saisie de la conversation n'est pas visible. Ouvre "
                    "la conversation ou agrandis la fenetre, puis reessaie."
                ),
                data=dict(focus.data),
                error_code="composer_not_visible",
            )

        # Clear any residual draft so exactly `text` is sent, then re-focus.
        self.ui_accessibility.set_value(composer, "")
        self.ui_accessibility.activate_ui_element(composer)

        typed = self.keyboard.type_text(text)
        if not typed.ok:
            return typed

        self.sleeper(self.search_settle_seconds)
        pressed = self.ui_accessibility.activate_ui_element(send_button)
        if not pressed.ok:
            # No send button means the text never registered as input: fail safe.
            return ToolResult.failure(
                action="send_text",
                message=(
                    "Le message n'a pas pu etre saisi dans le champ (bouton d'envoi "
                    "absent). Rien n'a ete envoye."
                ),
                error_code="composer_not_filled",
            )

        # Verify by effect: a sent message leaves the composer empty.
        self.sleeper(self.search_settle_seconds)
        emptied = False
        after = self.ui_accessibility.read_value(composer)
        if after.ok:
            value = after.data.get("value")
            emptied = value is None or str(value).strip() == ""

        if emptied:
            message = "Message envoye : le champ de saisie s'est vide apres l'envoi."
        else:
            message = (
                "Commande d'envoi envoyee (bouton presse), mais Jarvis n'a pas pu "
                "confirmer que le message est parti."
            )

        return ToolResult.success(
            action="send_text",
            message=message,
            command_executed=True,
            state_confirmed=emptied,
            app=app_name,
            text_length=len(text),
        )

    def _focus_composer(self, app_name: str, composer: str) -> ToolResult:
        """Focus the composer, retrying while bringing the app frontmost and,
        from the second miss, widening the window so the pane is rendered."""
        focus = self.ui_accessibility.activate_ui_element(composer)
        for attempt in range(1, self.composer_wait_attempts):
            if focus.ok:
                return focus
            self.windows.focus_window(app_name)
            if attempt >= 2:
                # The pane may be hidden because the window is too narrow.
                self.windows.maximize_window(app_name)
            self.sleeper(self.retry_settle_seconds)
            focus = self.ui_accessibility.activate_ui_element(composer)
        return focus
