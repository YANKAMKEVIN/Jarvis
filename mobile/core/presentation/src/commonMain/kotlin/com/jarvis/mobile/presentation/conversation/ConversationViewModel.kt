package com.jarvis.mobile.presentation.conversation

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.jarvis.mobile.domain.model.AppError
import com.jarvis.mobile.domain.model.AppResult
import com.jarvis.mobile.domain.model.Exchange
import com.jarvis.mobile.domain.model.ExchangeState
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
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.receiveAsFlow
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

    /** Requests said aloud whose outcome has not been read back yet. */
    private val awaitingSpeech = MutableStateFlow(emptySet<String>())
    private val speech = Channel<SpokenUi>(Channel.BUFFERED)

    /** One-shot: each settled spoken request is said once, by whoever holds the screen. */
    val spoken: Flow<SpokenUi> = speech.receiveAsFlow()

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
                    awaitingSpeech.value = emptySet()
                }
            }
        }
        viewModelScope.launch {
            combine(useCases.observeExchanges(), awaitingSpeech) { exchanges, ids ->
                exchanges.filter { it.id in ids && it.state != ExchangeState.RUNNING }
            }.collect { settled ->
                if (settled.isEmpty()) return@collect
                awaitingSpeech.update { ids -> ids - settled.map { it.id }.toSet() }
                settled.mapNotNull { it.toSpoken() }.forEach { speech.send(it) }
            }
        }
    }

    fun onEvent(event: ConversationEvent) {
        when (event) {
            is ConversationEvent.DraftChanged -> local.update { it.copy(draft = event.text) }
            ConversationEvent.SendClicked -> if (state.value.canSend) send(state.value.draft, isSpoken = false)
            is ConversationEvent.Dictated -> if (event.text.isNotBlank()) send(event.text, isSpoken = true)
            ConversationEvent.DictationUnavailable -> show(ConversationErrorUi.NoDictation)
            ConversationEvent.MicrophoneDenied -> show(ConversationErrorUi.MicrophoneDenied)
            ConversationEvent.DictationFailed -> show(ConversationErrorUi.ListeningFailed)
            is ConversationEvent.ConfirmClicked -> act(event.exchangeId) { useCases.confirm(it) }
            is ConversationEvent.RejectClicked -> act(event.exchangeId) { useCases.reject(it) }
            is ConversationEvent.CancelClicked -> act(event.exchangeId) { useCases.cancel(it) }
            ConversationEvent.ErrorDismissed -> local.update { it.copy(error = null) }
            ConversationEvent.UnpairClicked -> viewModelScope.launch { useCases.unpair() }
        }
    }

    private fun show(error: ConversationErrorUi) = local.update { it.copy(error = error) }

    private fun send(text: String, isSpoken: Boolean) {
        // The local flag is read directly: the combined state lags one dispatch behind a double tap.
        if (local.value.isSending) return
        val answering = state.value.answeringId
        local.update { it.copy(isSending = true, error = null) }
        viewModelScope.launch {
            val result = if (answering != null) useCases.answer(answering, text) else useCases.send(text)
            if (isSpoken && result is AppResult.Success) awaitingSpeech.update { it + result.value.id }
            local.update { it.afterSend(text, isSpoken, result) }
        }
    }

    /** Nothing typed or said is ever lost: a failed request stays in the composer. */
    private fun ConversationLocalState.afterSend(text: String, isSpoken: Boolean, result: AppResult<Exchange>) = when (result) {
        is AppResult.Success -> copy(isSending = false, draft = if (isSpoken) draft else "")
        is AppResult.Failure -> copy(
            isSending = false,
            draft = if (isSpoken && draft.isBlank()) text else draft,
            error = result.error.visible(),
        )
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
