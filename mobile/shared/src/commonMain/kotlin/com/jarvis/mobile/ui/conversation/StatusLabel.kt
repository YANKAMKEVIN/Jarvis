package com.jarvis.mobile.ui.conversation

import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import com.jarvis.mobile.designsystem.JarvisTheme
import com.jarvis.mobile.presentation.conversation.ExchangeStatusUi
import com.jarvis.mobile.resources.Res
import com.jarvis.mobile.resources.status_cancelled
import com.jarvis.mobile.resources.status_confirmation
import com.jarvis.mobile.resources.status_done
import com.jarvis.mobile.resources.status_failed
import com.jarvis.mobile.resources.status_question
import com.jarvis.mobile.resources.status_running
import org.jetbrains.compose.resources.stringResource

/** The colour that carries each outcome, shared by a reply's label and its hairline. */
@Composable
internal fun ExchangeStatusUi.tint(): Color {
    val colors = JarvisTheme.colors
    return when (this) {
        ExchangeStatusUi.RUNNING, ExchangeStatusUi.WAITING_CONFIRMATION -> colors.accent
        ExchangeStatusUi.DONE -> colors.success
        ExchangeStatusUi.WAITING_ANSWER -> colors.question
        ExchangeStatusUi.FAILED -> colors.danger
        ExchangeStatusUi.CANCELLED -> colors.textMuted
    }
}

/** Where an exchange stands, in small capitals above Jarvis' words. */
@Composable
internal fun StatusLabel(status: ExchangeStatusUi, modifier: Modifier = Modifier) {
    val label = stringResource(
        when (status) {
            ExchangeStatusUi.RUNNING -> Res.string.status_running
            ExchangeStatusUi.DONE -> Res.string.status_done
            ExchangeStatusUi.WAITING_CONFIRMATION -> Res.string.status_confirmation
            ExchangeStatusUi.WAITING_ANSWER -> Res.string.status_question
            ExchangeStatusUi.FAILED -> Res.string.status_failed
            ExchangeStatusUi.CANCELLED -> Res.string.status_cancelled
        },
    )
    Text(label.uppercase(), modifier, color = status.tint(), style = JarvisTheme.typography.caps)
}
