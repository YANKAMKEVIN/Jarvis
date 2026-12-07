package com.jarvis.mobile.ui.conversation

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import com.jarvis.mobile.designsystem.JarvisTheme
import com.jarvis.mobile.presentation.conversation.ConversationEvent
import com.jarvis.mobile.presentation.conversation.ExchangeUi

/** One request and what became of it. */
@Composable
internal fun ExchangeItem(
    exchange: ExchangeUi,
    onEvent: (ConversationEvent) -> Unit,
    modifier: Modifier = Modifier,
) {
    Column(modifier, verticalArrangement = Arrangement.spacedBy(JarvisTheme.spacing.s)) {
        RequestBubble(exchange.request, exchange.time)
        ExchangeReply(exchange, onEvent)
    }
}
