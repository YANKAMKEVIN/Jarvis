package com.jarvis.mobile.domain.usecase

import com.jarvis.mobile.domain.model.AppError
import com.jarvis.mobile.domain.model.AppResult
import com.jarvis.mobile.domain.model.Exchange
import com.jarvis.mobile.domain.repository.ConversationRepository

/** Sends a written request to Jarvis, refusing locally what the Mac would refuse anyway. */
class SendRequestUseCase(private val repository: ConversationRepository) {
    suspend operator fun invoke(text: String): AppResult<Exchange> =
        when (val checked = checkRequestText(text)) {
            is AppResult.Failure -> checked
            is AppResult.Success -> repository.send(checked.value)
        }
}

/** Answers a question Jarvis asked before it could go on. */
class AnswerQuestionUseCase(private val repository: ConversationRepository) {
    suspend operator fun invoke(exchangeId: String, text: String): AppResult<Exchange> =
        when (val checked = checkRequestText(text)) {
            is AppResult.Failure -> checked
            is AppResult.Success -> repository.answer(exchangeId, checked.value)
        }
}

const val MAX_REQUEST_LENGTH = 500

internal fun checkRequestText(text: String): AppResult<String> {
    val cleaned = text.trim()
    return when {
        cleaned.isEmpty() -> AppResult.Failure(AppError.EmptyText)
        cleaned.length > MAX_REQUEST_LENGTH -> AppResult.Failure(AppError.TextTooLong)
        else -> AppResult.Success(cleaned)
    }
}
