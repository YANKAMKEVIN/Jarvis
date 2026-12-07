package com.jarvis.mobile.domain.model

/** One written request and what became of it. */
data class Exchange(
    val id: String,
    /** Grows with every change the Mac makes to this exchange: the higher one is the newer. */
    val revision: Long,
    val text: String,
    val createdAtEpochMillis: Long,
    val state: ExchangeState,
    val reply: String?,
    val stepCount: Int,
    val currentStep: String?,
    val confirmation: Confirmation?,
    val question: String?,
)

enum class ExchangeState {
    RUNNING,
    COMPLETED,
    NEEDS_CONFIRMATION,
    NEEDS_CLARIFICATION,
    FAILED,
    CANCELLED,
}

/** An outward action Jarvis prepared and will only run once the owner agrees. */
data class Confirmation(
    val tool: String,
    val app: String?,
    val recipient: String?,
    val text: String?,
)
