package com.jarvis.mobile.ui.conversation

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import com.jarvis.mobile.designsystem.JarvisTheme
import com.jarvis.mobile.designsystem.components.JarvisOrb
import com.jarvis.mobile.resources.Res
import com.jarvis.mobile.resources.empty_body
import com.jarvis.mobile.resources.empty_title
import com.jarvis.mobile.resources.suggestion_agenda
import com.jarvis.mobile.resources.suggestion_music
import com.jarvis.mobile.resources.suggestion_open
import org.jetbrains.compose.resources.stringResource

/** Before the first request: what Jarvis can do from here, and three requests ready to try. */
@Composable
internal fun EmptyConversation(onSuggestionClick: (String) -> Unit, modifier: Modifier = Modifier) {
    val colors = JarvisTheme.colors
    val spacing = JarvisTheme.spacing
    Column(
        modifier.fillMaxWidth().verticalScroll(rememberScrollState()).padding(spacing.l),
        verticalArrangement = Arrangement.spacedBy(spacing.m, Alignment.CenterVertically),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        JarvisOrb(diameter = 132.dp)
        Text(
            stringResource(Res.string.empty_title),
            color = colors.text,
            style = JarvisTheme.typography.ui.headlineSmall,
            fontWeight = FontWeight.SemiBold,
            textAlign = TextAlign.Center,
        )
        Text(
            stringResource(Res.string.empty_body),
            color = colors.textMuted,
            style = JarvisTheme.typography.ui.bodyMedium,
            textAlign = TextAlign.Center,
        )
        listOf(Res.string.suggestion_open, Res.string.suggestion_music, Res.string.suggestion_agenda).forEach { suggestion ->
            val text = stringResource(suggestion)
            Suggestion(text, onClick = { onSuggestionClick(text) })
        }
    }
}

@Composable
private fun Suggestion(text: String, onClick: () -> Unit) {
    val colors = JarvisTheme.colors
    OutlinedButton(
        onClick = onClick,
        modifier = Modifier.heightIn(min = JarvisTheme.spacing.touchTarget),
        shape = JarvisTheme.shapes.pill,
        colors = ButtonDefaults.outlinedButtonColors(contentColor = colors.accent),
        border = BorderStroke(1.dp, colors.outline),
    ) {
        Text(text, style = JarvisTheme.typography.ui.bodyMedium, textAlign = TextAlign.Center)
    }
}
