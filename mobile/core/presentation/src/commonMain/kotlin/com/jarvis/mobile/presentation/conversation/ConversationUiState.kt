package com.jarvis.mobile.presentation.conversation

data class ConversationUiState(
    val gatewayName: String = "",
    val connection: ConnectionUi = ConnectionUi.CONNECTING,
    /** Oldest first. */
    val items: List<ExchangeUi> = emptyList(),
    val draft: String = "",
    val isSending: Boolean = false,
    val canSend: Boolean = false,
    /** Set while the newest exchange is a question from Jarvis: the composer answers it. */
    val answeringId: String? = null,
    val error: ConversationErrorUi? = null,
)

enum class ConnectionUi {
    CONNECTING,
    ONLINE,
    OFFLINE,
}

data class ExchangeUi(
    val id: String,
    val request: String,
    /** Local time of the request, "HH:mm". */
    val time: String,
    val status: ExchangeStatusUi,
    val reply: String?,
    /** What Jarvis is doing right now; only while running. */
    val step: StepUi?,
    val stepCount: Int,
    val confirmation: ConfirmationUi?,
    val question: String?,
    /** A confirm, reject or cancel request for this exchange is on its way. */
    val isBusy: Boolean,
)

enum class ExchangeStatusUi {
    RUNNING,
    DONE,
    WAITING_CONFIRMATION,
    WAITING_ANSWER,
    FAILED,
    CANCELLED,
}

/** The kind of work behind a tool name, as the phone words it. */
enum class StepUi {
    THINKING,
    MEMORY,
    APPS,
    WEB,
    FILES,
    SCREEN,
    MESSAGE,
    MEDIA,
    CALENDAR,
    NOTES,
    OTHER,
}

data class ConfirmationUi(
    val app: String?,
    val recipient: String?,
    val text: String?,
)

sealed interface ConversationErrorUi {
    data object Unreachable : ConversationErrorUi

    data object TextTooLong : ConversationErrorUi

    data object Unexpected : ConversationErrorUi

    /** The phone has no speech recognition to offer. */
    data object NoDictation : ConversationErrorUi

    /** The owner refused the microphone: listening needs it. */
    data object MicrophoneDenied : ConversationErrorUi

    /** Listening started but the phone's speech recognition gave up. */
    data object ListeningFailed : ConversationErrorUi

    /** Jarvis refused, in its own words. */
    data class Refused(val message: String) : ConversationErrorUi
}

sealed interface ConversationEvent {
    data class DraftChanged(val text: String) : ConversationEvent

    data object SendClicked : ConversationEvent

    /** A request said aloud and recognised by the phone: sent as it is, and its answer is read aloud. */
    data class Dictated(val text: String) : ConversationEvent

    data object DictationUnavailable : ConversationEvent

    data object MicrophoneDenied : ConversationEvent

    data object DictationFailed : ConversationEvent

    data class ConfirmClicked(val exchangeId: String) : ConversationEvent

    data class RejectClicked(val exchangeId: String) : ConversationEvent

    data class CancelClicked(val exchangeId: String) : ConversationEvent

    data object ErrorDismissed : ConversationEvent

    data object UnpairClicked : ConversationEvent
}

/** What the phone says aloud once a spoken request settles. */
sealed interface SpokenUi {
    /** Jarvis' own words: its answer or its question. */
    data class Words(val text: String) : SpokenUi

    /** Something is about to leave the Mac: the owner must look at the screen to confirm it. */
    data object ConfirmationNeeded : SpokenUi
}
