package com.jarvis.mobile.ui.conversation

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import com.jarvis.mobile.designsystem.JarvisTheme
import com.jarvis.mobile.designsystem.components.JarvisOrb
import com.jarvis.mobile.designsystem.components.JarvisOutlinedButton
import com.jarvis.mobile.resources.Res
import com.jarvis.mobile.resources.listening_cancel
import com.jarvis.mobile.resources.listening_hint
import com.jarvis.mobile.resources.listening_starting
import com.jarvis.mobile.resources.listening_title
import org.jetbrains.compose.resources.stringResource

/**
 * Jarvis listening, over the whole screen: its orb swells with the voice and the sentence writes
 * itself as it is understood. Going back or the button gives up without sending anything.
 */
@Composable
internal fun ListeningOverlay(listening: ListeningUi, level: () -> Float, onCancel: () -> Unit) {
    Dialog(onDismissRequest = onCancel, properties = DialogProperties(usePlatformDefaultWidth = false)) {
        ListeningContent(listening, level, onCancel)
    }
}

@Composable
private fun ListeningContent(listening: ListeningUi, level: () -> Float, onCancel: () -> Unit) {
    val colors = JarvisTheme.colors
    val spacing = JarvisTheme.spacing
    Column(
        Modifier
            .fillMaxSize()
            .background(colors.background.copy(alpha = SCRIM_ALPHA))
            .windowInsetsPadding(WindowInsets.safeDrawing)
            .padding(spacing.l),
        verticalArrangement = Arrangement.spacedBy(spacing.l, Alignment.CenterVertically),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        JarvisOrb(diameter = 208.dp, level = level)
        Text(
            text = listening.transcript.ifEmpty {
                stringResource(if (listening.isReady) Res.string.listening_title else Res.string.listening_starting)
            },
            modifier = Modifier.widthIn(max = spacing.contentMaxWidth).semantics { liveRegion = LiveRegionMode.Polite },
            color = colors.text,
            style = JarvisTheme.typography.ui.headlineSmall,
            fontWeight = FontWeight.SemiBold,
            textAlign = TextAlign.Center,
        )
        Text(
            stringResource(Res.string.listening_hint),
            color = colors.textMuted,
            style = JarvisTheme.typography.ui.bodyMedium,
            textAlign = TextAlign.Center,
        )
        JarvisOutlinedButton(stringResource(Res.string.listening_cancel), onClick = onCancel)
    }
}

@Preview
@Composable
private fun ListeningStartingPreview() {
    JarvisTheme { ListeningContent(ListeningUi(), level = { 0f }, onCancel = {}) }
}

@Preview
@Composable
private fun ListeningTranscriptPreview() {
    JarvisTheme { ListeningContent(ListeningUi(isReady = true, transcript = "Mets le volume à trente"), level = { 0.7f }, onCancel = {}) }
}

private const val SCRIM_ALPHA = 0.96f
