package com.jarvis.mobile.presentation.conversation

/** What only this screen knows: the text being typed and the requests on their way. */
data class ConversationLocalState(
    val draft: String = "",
    val isSending: Boolean = false,
    val busyIds: Set<String> = emptySet(),
    val error: ConversationErrorUi? = null,
)
