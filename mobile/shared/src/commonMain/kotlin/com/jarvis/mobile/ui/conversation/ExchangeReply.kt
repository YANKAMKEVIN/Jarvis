package com.jarvis.mobile.ui.conversation

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.jarvis.mobile.designsystem.JarvisTheme
import com.jarvis.mobile.designsystem.components.JarvisButton
import com.jarvis.mobile.designsystem.components.JarvisOutlinedButton
import com.jarvis.mobile.designsystem.components.JarvisPanel
import com.jarvis.mobile.presentation.conversation.ConversationEvent
import com.jarvis.mobile.presentation.conversation.ExchangeStatusUi
import com.jarvis.mobile.presentation.conversation.ExchangeUi
import com.jarvis.mobile.presentation.conversation.StepUi
import com.jarvis.mobile.resources.Res
import com.jarvis.mobile.resources.confirmation_confirm
import com.jarvis.mobile.resources.confirmation_reject
import com.jarvis.mobile.resources.confirmation_title
import com.jarvis.mobile.resources.exchange_cancel
import com.jarvis.mobile.resources.question_hint
import com.jarvis.mobile.resources.reply_cancelled
import com.jarvis.mobile.resources.reply_done
import com.jarvis.mobile.resources.reply_failed
import com.jarvis.mobile.resources.reply_question
import org.jetbrains.compose.resources.stringResource

/**
 * Jarvis' side of an exchange, on the left: what it is doing, what it answered, or what it needs
 * from the owner (an agreement, a precision). Screen readers announce it when it changes.
 */
@Composable
internal fun ExchangeReply(
    exchange: ExchangeUi,
    onEvent: (ConversationEvent) -> Unit,
    modifier: Modifier = Modifier,
) {
    JarvisPanel(
        modifier.fillMaxWidth().padding(end = 32.dp).semantics { liveRegion = LiveRegionMode.Polite },
        tint = exchange.status.tint().copy(alpha = HAIRLINE_ALPHA),
    ) {
        StatusLabel(exchange.status)
        when (exchange.status) {
            ExchangeStatusUi.RUNNING -> RunningReply(exchange, onEvent)
            ExchangeStatusUi.DONE -> ReplyText(exchange.reply ?: stringResource(Res.string.reply_done))
            ExchangeStatusUi.WAITING_CONFIRMATION -> ConfirmationReply(exchange, onEvent)
            ExchangeStatusUi.WAITING_ANSWER -> QuestionReply(exchange.question ?: stringResource(Res.string.reply_question))
            ExchangeStatusUi.FAILED -> ReplyText(exchange.reply ?: stringResource(Res.string.reply_failed))
            ExchangeStatusUi.CANCELLED -> ReplyText(exchange.reply ?: stringResource(Res.string.reply_cancelled), isMuted = true)
        }
    }
}

@Composable
private fun ReplyText(text: String, isMuted: Boolean = false) {
    val colors = JarvisTheme.colors
    Text(text, color = if (isMuted) colors.textMuted else colors.text, style = JarvisTheme.typography.ui.bodyLarge)
}

@Composable
private fun RunningReply(exchange: ExchangeUi, onEvent: (ConversationEvent) -> Unit) {
    ReplyText((exchange.step ?: StepUi.THINKING).label())
    JarvisOutlinedButton(
        stringResource(Res.string.exchange_cancel),
        onClick = { onEvent(ConversationEvent.CancelClicked(exchange.id)) },
        enabled = !exchange.isBusy,
        tint = JarvisTheme.colors.textMuted,
    )
}

@Composable
private fun ConfirmationReply(exchange: ExchangeUi, onEvent: (ConversationEvent) -> Unit) {
    Text(
        stringResource(Res.string.confirmation_title),
        color = JarvisTheme.colors.text,
        style = JarvisTheme.typography.ui.titleMedium,
        fontWeight = FontWeight.SemiBold,
    )
    exchange.confirmation?.let { ConfirmationDetails(it) }
    Row(
        Modifier.fillMaxWidth().padding(top = JarvisTheme.spacing.xs),
        horizontalArrangement = Arrangement.spacedBy(JarvisTheme.spacing.s),
    ) {
        JarvisOutlinedButton(
            stringResource(Res.string.confirmation_reject),
            onClick = { onEvent(ConversationEvent.RejectClicked(exchange.id)) },
            Modifier.weight(1f),
            enabled = !exchange.isBusy,
            tint = JarvisTheme.colors.danger,
        )
        JarvisButton(
            stringResource(Res.string.confirmation_confirm),
            onClick = { onEvent(ConversationEvent.ConfirmClicked(exchange.id)) },
            Modifier.weight(1f),
            enabled = !exchange.isBusy,
        )
    }
}

@Composable
private fun QuestionReply(question: String) {
    ReplyText(question)
    Text(stringResource(Res.string.question_hint), color = JarvisTheme.colors.textMuted, style = JarvisTheme.typography.ui.bodySmall)
}

private const val HAIRLINE_ALPHA = 0.55f
