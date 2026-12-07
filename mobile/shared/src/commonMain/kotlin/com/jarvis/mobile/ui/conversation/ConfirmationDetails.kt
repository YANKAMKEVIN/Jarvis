package com.jarvis.mobile.ui.conversation

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.width
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.jarvis.mobile.designsystem.JarvisTheme
import com.jarvis.mobile.presentation.conversation.ConfirmationUi
import com.jarvis.mobile.resources.Res
import com.jarvis.mobile.resources.confirmation_app
import com.jarvis.mobile.resources.confirmation_recipient
import com.jarvis.mobile.resources.confirmation_text
import org.jetbrains.compose.resources.stringResource

/** Exactly what will leave the Mac if the owner agrees: through which app, to whom, saying what. */
@Composable
internal fun ConfirmationDetails(confirmation: ConfirmationUi, modifier: Modifier = Modifier) {
    Column(modifier, verticalArrangement = Arrangement.spacedBy(JarvisTheme.spacing.xs)) {
        confirmation.app?.let { DetailRow(stringResource(Res.string.confirmation_app), it) }
        confirmation.recipient?.let { DetailRow(stringResource(Res.string.confirmation_recipient), it) }
        confirmation.text?.let { DetailRow(stringResource(Res.string.confirmation_text), it) }
    }
}

@Composable
private fun DetailRow(label: String, value: String) {
    val colors = JarvisTheme.colors
    Row(horizontalArrangement = Arrangement.spacedBy(JarvisTheme.spacing.s)) {
        Text(label, Modifier.width(104.dp), color = colors.textMuted, style = JarvisTheme.typography.ui.bodyMedium)
        Text(value, Modifier.weight(1f), color = colors.text, style = JarvisTheme.typography.ui.bodyMedium)
    }
}
