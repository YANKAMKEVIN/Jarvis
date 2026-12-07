package com.jarvis.mobile.presentation.conversation

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.jarvis.mobile.domain.model.AppError
import com.jarvis.mobile.domain.model.AppResult
import com.jarvis.mobile.domain.model.Exchange
import com.jarvis.mobile.domain.usecase.AnswerQuestionUseCase
import com.jarvis.mobile.domain.usecase.CancelRequestUseCase
import com.jarvis.mobile.domain.usecase.ConfirmActionUseCase
import com.jarvis.mobile.domain.usecase.ObserveConnectionUseCase
import com.jarvis.mobile.domain.usecase.ObserveExchangesUseCase
import com.jarvis.mobile.domain.usecase.ObservePairedGatewayUseCase
import com.jarvis.mobile.domain.usecase.RejectActionUseCase
import com.jarvis.mobile.domain.usecase.SendRequestUseCase
import com.jarvis.mobile.domain.usecase.SyncConversationUseCase
import com.jarvis.mobile.domain.usecase.UnpairUseCase
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import kotlinx.datetime.TimeZone

/** The use cases of the conversation screen, grouped so the ViewModel's constructor stays readable. */
class ConversationUseCases(
    val observeGateway: ObservePairedGatewayUseCase,
    val observeExchanges: ObserveExchangesUseCase,
    val observeConnection: ObserveConnectionUseCase,
    val sync: SyncConversationUseCase,
    val send: SendRequestUseCase,
    val answer: AnswerQuestionUseCase,
    val confirm: ConfirmActionUseCase,
    val reject: RejectActionUseCase,
    val cancel: CancelRequestUseCase,
    val unpair: UnpairUseCase,
)

class ConversationViewModel(
    private val useCases: ConversationUseCases,
    zone: TimeZone = TimeZone.currentSystemDefault(),
) : ViewModel() {
    private val local = MutableStateFlow(ConversationLocalState())

    val state: StateFlow<ConversationUiState> = combine(
        useCases.observeGateway(),
        useCases.observeConnection(),
        useCases.observeExchanges(),
        local,
    ) { gateway, connection, exchanges, localState ->
        conversationUiState(gateway?.name.orEmpty(), connection, exchanges, localState, zone)
    }.stateIn(viewModelScope, SharingStarted.Eagerly, ConversationUiState())

    init {
        viewModelScope.launch {
            // This ViewModel outlives a pairing: each newly paired Mac gets its own sync and a blank composer.
            useCases.observeGateway().map { it != null }.distinctUntilChanged().collectLatest { isPaired ->
                if (isPaired) {
                    // Returns only when the Mac refuses this phone (revoked there): pair again.
                    useCases.sync()
                    // Unpairing changes the very flow collected here: it must not be cut half-way by it.
                    withContext(NonCancellable) { useCases.unpair() }
                } else {
                    local.value = ConversationLocalState()
                }
            }
        }
    }

    fun onEvent(event: ConversationEvent) {
        when (event) {
            is ConversationEvent.DraftChanged -> local.update { it.copy(draft = event.text) }
            ConversationEvent.SendClicked -> send()
            is ConversationEvent.ConfirmClicked -> act(event.exchangeId) { useCases.confirm(it) }
            is ConversationEvent.RejectClicked -> act(event.exchangeId) { useCases.reject(it) }
            is ConversationEvent.CancelClicked -> act(event.exchangeId) { useCases.cancel(it) }
            ConversationEvent.ErrorDismissed -> local.update { it.copy(error = null) }
            ConversationEvent.UnpairClicked -> viewModelScope.launch { useCases.unpair() }
        }
    }

    private fun send() {
        val current = state.value
        // The local flag is read directly: the combined state lags one dispatch behind a double tap.
        if (local.value.isSending || !current.canSend) return
        local.update { it.copy(isSending = true, error = null) }
        viewModelScope.launch {
            val answering = current.answeringId
            val result = if (answering != null) useCases.answer(answering, current.draft) else useCases.send(current.draft)
            local.update {
                when (result) {
                    // The text is kept on failure: nothing typed is ever lost.
                    is AppResult.Success -> it.copy(isSending = false, draft = "")
                    is AppResult.Failure -> it.copy(isSending = false, error = result.error.visible())
                }
            }
        }
    }

    /** Runs one action on an exchange; a second tap while it is on its way does nothing. */
    private fun act(exchangeId: String, action: suspend (String) -> AppResult<Exchange>) {
        if (exchangeId in local.value.busyIds) return
        local.update { it.copy(busyIds = it.busyIds + exchangeId, error = null) }
        viewModelScope.launch {
            val result = action(exchangeId)
            local.update {
                val error = (result as? AppResult.Failure)?.error?.visible()
                it.copy(busyIds = it.busyIds - exchangeId, error = error ?: it.error)
            }
        }
    }

    /** A revoked phone is sent back to pairing by the sync loop: no message to show here. */
    private fun AppError.visible(): ConversationErrorUi? =
        if (this == AppError.Unauthorized || this == AppError.NotPaired) null else toConversationError()
}
