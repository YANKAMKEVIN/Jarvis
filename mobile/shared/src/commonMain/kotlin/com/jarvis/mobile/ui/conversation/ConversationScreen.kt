package com.jarvis.mobile.ui.conversation

import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.tooling.preview.Preview
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.jarvis.mobile.designsystem.JarvisTheme
import com.jarvis.mobile.designsystem.components.JarvisBackground
import com.jarvis.mobile.designsystem.components.JarvisNotice
import com.jarvis.mobile.presentation.conversation.ConfirmationUi
import com.jarvis.mobile.presentation.conversation.ConnectionUi
import com.jarvis.mobile.presentation.conversation.ConversationEvent
import com.jarvis.mobile.presentation.conversation.ConversationUiState
import com.jarvis.mobile.presentation.conversation.ConversationViewModel
import com.jarvis.mobile.presentation.conversation.ExchangeStatusUi
import com.jarvis.mobile.presentation.conversation.ExchangeUi
import com.jarvis.mobile.presentation.conversation.StepUi
import org.koin.compose.viewmodel.koinViewModel

@Composable
fun ConversationScreen(viewModel: ConversationViewModel = koinViewModel()) {
    val state by viewModel.state.collectAsStateWithLifecycle()
    val voice = rememberVoice(viewModel.spoken, viewModel::onEvent)
    ConversationScreenContent(state = state, onEvent = viewModel::onEvent, onMicClick = voice?.let { it::start })
    val listening = voice?.listening
    if (voice != null && listening != null) ListeningOverlay(listening, level = { voice.level }, onCancel = voice::stop)
}

@Composable
fun ConversationScreenContent(
    state: ConversationUiState,
    onEvent: (ConversationEvent) -> Unit,
    /** What the microphone button does; null on a phone that cannot listen, which then shows none. */
    onMicClick: (() -> Unit)? = null,
) {
    var isUnpairAsked by rememberSaveable { mutableStateOf(false) }
    Box(Modifier.fillMaxSize().windowInsetsPadding(WindowInsets.safeDrawing), contentAlignment = Alignment.TopCenter) {
        Column(Modifier.widthIn(max = JarvisTheme.spacing.contentMaxWidth).fillMaxSize()) {
            ConversationTopBar(
                gatewayName = state.gatewayName,
                connection = state.connection,
                isWorking = state.items.any { it.status == ExchangeStatusUi.RUNNING },
                onUnpairClick = { isUnpairAsked = true },
            )
            if (state.items.isEmpty()) {
                EmptyConversation(onSuggestionClick = { onEvent(ConversationEvent.DraftChanged(it)) }, Modifier.weight(1f))
            } else {
                ExchangeList(state.items, onEvent, Modifier.weight(1f).fillMaxWidth())
            }
            state.error?.let { error ->
                JarvisNotice(
                    error.message(),
                    Modifier.padding(horizontal = JarvisTheme.spacing.m),
                    onDismiss = { onEvent(ConversationEvent.ErrorDismissed) },
                )
            }
            Composer(
                draft = state.draft,
                canSend = state.canSend,
                isAnswering = state.answeringId != null,
                onDraftChange = { onEvent(ConversationEvent.DraftChanged(it)) },
                onSend = { onEvent(ConversationEvent.SendClicked) },
                onMicClick = onMicClick.takeUnless { state.isSending },
            )
        }
    }
    if (isUnpairAsked) {
        UnpairDialog(
            onConfirm = {
                isUnpairAsked = false
                onEvent(ConversationEvent.UnpairClicked)
            },
            onDismiss = { isUnpairAsked = false },
        )
    }
}

@Preview
@Composable
private fun ConversationScreenEmptyPreview() {
    JarvisTheme {
        JarvisBackground { ConversationScreenContent(ConversationUiState(gatewayName = "MacBook Pro", connection = ConnectionUi.ONLINE), onEvent = {}) }
    }
}

@Preview
@Composable
private fun ConversationScreenPreview() {
    val running = ExchangeUi("1", "Ouvre Safari", "18:02", ExchangeStatusUi.RUNNING, null, StepUi.APPS, 1, null, null, isBusy = false)
    val waiting = ExchangeUi(
        id = "2",
        request = "Préviens Paul que j’arrive",
        time = "18:03",
        status = ExchangeStatusUi.WAITING_CONFIRMATION,
        reply = null,
        step = null,
        stepCount = 2,
        confirmation = ConfirmationUi("WhatsApp", "Paul", "J’arrive dans dix minutes."),
        question = null,
        isBusy = false,
    )
    JarvisTheme {
        JarvisBackground {
            ConversationScreenContent(
                ConversationUiState(gatewayName = "MacBook Pro", connection = ConnectionUi.ONLINE, items = listOf(running, waiting), draft = "Et"),
                onEvent = {},
            )
        }
    }
}
