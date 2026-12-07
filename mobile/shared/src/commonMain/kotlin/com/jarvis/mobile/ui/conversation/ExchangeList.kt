package com.jarvis.mobile.ui.conversation

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.ui.Modifier
import com.jarvis.mobile.designsystem.JarvisTheme
import com.jarvis.mobile.presentation.conversation.ConversationEvent
import com.jarvis.mobile.presentation.conversation.ExchangeUi

/** The exchanges, oldest first; the list follows the newest one as it arrives and as it changes. */
@Composable
internal fun ExchangeList(
    exchanges: List<ExchangeUi>,
    onEvent: (ConversationEvent) -> Unit,
    modifier: Modifier = Modifier,
) {
    val spacing = JarvisTheme.spacing
    val listState = rememberLazyListState()
    val newest = exchanges.lastOrNull()
    LaunchedEffect(exchanges.size, newest?.status) {
        if (exchanges.isNotEmpty()) listState.animateScrollToItem(exchanges.lastIndex)
    }
    LazyColumn(
        modifier,
        state = listState,
        contentPadding = PaddingValues(horizontal = spacing.m, vertical = spacing.m),
        verticalArrangement = Arrangement.spacedBy(spacing.l),
    ) {
        items(exchanges, key = { it.id }) { exchange -> ExchangeItem(exchange, onEvent) }
    }
}
