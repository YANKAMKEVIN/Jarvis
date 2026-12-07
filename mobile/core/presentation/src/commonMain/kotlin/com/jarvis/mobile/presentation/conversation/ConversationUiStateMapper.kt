package com.jarvis.mobile.presentation.conversation

import com.jarvis.mobile.domain.model.AppError
import com.jarvis.mobile.domain.model.ConnectionState
import com.jarvis.mobile.domain.model.Exchange
import com.jarvis.mobile.domain.model.ExchangeState
import com.jarvis.mobile.domain.usecase.MAX_REQUEST_LENGTH
import kotlinx.datetime.TimeZone
import kotlinx.datetime.toLocalDateTime
import kotlin.time.ExperimentalTime
import kotlin.time.Instant

/** The whole screen state from its sources: a pure function, so every combination is testable. */
fun conversationUiState(
    gatewayName: String,
    connection: ConnectionState,
    exchanges: List<Exchange>,
    local: ConversationLocalState,
    zone: TimeZone,
): ConversationUiState {
    val draftLength = local.draft.trim().length
    return ConversationUiState(
        gatewayName = gatewayName,
        connection = connection.toUi(),
        items = exchanges.map { it.toUi(zone, isBusy = it.id in local.busyIds) },
        draft = local.draft,
        isSending = local.isSending,
        canSend = draftLength in 1..MAX_REQUEST_LENGTH && !local.isSending,
        answeringId = exchanges.lastOrNull()?.takeIf { it.state == ExchangeState.NEEDS_CLARIFICATION }?.id,
        error = local.error,
    )
}

fun ConnectionState.toUi(): ConnectionUi = when (this) {
    ConnectionState.CONNECTING -> ConnectionUi.CONNECTING
    ConnectionState.ONLINE -> ConnectionUi.ONLINE
    ConnectionState.OFFLINE -> ConnectionUi.OFFLINE
}

fun Exchange.toUi(zone: TimeZone, isBusy: Boolean): ExchangeUi {
    val running = state == ExchangeState.RUNNING
    return ExchangeUi(
        id = id,
        request = text,
        time = timeOf(createdAtEpochMillis, zone),
        status = state.toUi(),
        reply = reply,
        step = if (running) stepOf(currentStep) else null,
        stepCount = stepCount,
        confirmation = confirmation?.let { ConfirmationUi(it.app, it.recipient, it.text) },
        question = question,
        isBusy = isBusy,
    )
}

fun ExchangeState.toUi(): ExchangeStatusUi = when (this) {
    ExchangeState.RUNNING -> ExchangeStatusUi.RUNNING
    ExchangeState.COMPLETED -> ExchangeStatusUi.DONE
    ExchangeState.NEEDS_CONFIRMATION -> ExchangeStatusUi.WAITING_CONFIRMATION
    ExchangeState.NEEDS_CLARIFICATION -> ExchangeStatusUi.WAITING_ANSWER
    ExchangeState.FAILED -> ExchangeStatusUi.FAILED
    ExchangeState.CANCELLED -> ExchangeStatusUi.CANCELLED
}

/** What to say aloud for a settled exchange; nothing while it runs, when cancelled, or without words. */
fun Exchange.toSpoken(): SpokenUi? = when (state) {
    ExchangeState.RUNNING, ExchangeState.CANCELLED -> null
    ExchangeState.NEEDS_CONFIRMATION -> SpokenUi.ConfirmationNeeded
    ExchangeState.NEEDS_CLARIFICATION -> question.toWords()
    ExchangeState.COMPLETED, ExchangeState.FAILED -> reply.toWords()
}

private fun String?.toWords(): SpokenUi? = this?.trim()?.takeIf { it.isNotEmpty() }?.let(SpokenUi::Words)

/** Groups Jarvis' tool names into the few kinds of work the phone names. */
fun stepOf(tool: String?): StepUi = when {
    tool.isNullOrBlank() -> StepUi.THINKING
    tool in KNOWN_TOOLS -> KNOWN_TOOLS.getValue(tool)
    tool.startsWith("browse_") -> StepUi.WEB
    "file" in tool || "folder" in tool -> StepUi.FILES
    "app" in tool || "window" in tool -> StepUi.APPS
    else -> StepUi.OTHER
}

private val KNOWN_TOOLS: Map<String, StepUi> = buildMap {
    put("prepare_send_message", StepUi.MESSAGE)
    put("web_answer", StepUi.WEB)
    listOf("recall", "recent_activity").forEach { put(it, StepUi.MEMORY) }
    listOf("find_free_slots", "calendar_conflicts").forEach { put(it, StepUi.CALENDAR) }
    listOf("search_notes", "read_note", "compare_documents", "extract_document_actions").forEach { put(it, StepUi.NOTES) }
    listOf("get_volume", "set_volume", "play_pause", "next_track", "previous_track", "get_media_state")
        .forEach { put(it, StepUi.MEDIA) }
    listOf("capture_screen", "capture_window", "find_ui_elements", "activate_ui_element").forEach { put(it, StepUi.SCREEN) }
}

fun AppError.toConversationError(): ConversationErrorUi = when (this) {
    AppError.Unreachable -> ConversationErrorUi.Unreachable
    AppError.TextTooLong -> ConversationErrorUi.TextTooLong
    is AppError.Rejected -> if (message.isBlank()) ConversationErrorUi.Unexpected else ConversationErrorUi.Refused(message)
    else -> ConversationErrorUi.Unexpected
}

@OptIn(ExperimentalTime::class)
internal fun timeOf(epochMillis: Long, zone: TimeZone): String {
    val local = Instant.fromEpochMilliseconds(epochMillis).toLocalDateTime(zone)
    return "${local.hour.toString().padStart(2, '0')}:${local.minute.toString().padStart(2, '0')}"
}
