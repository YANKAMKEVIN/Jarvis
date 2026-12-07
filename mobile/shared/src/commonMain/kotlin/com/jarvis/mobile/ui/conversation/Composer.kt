package com.jarvis.mobile.ui.conversation

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.Send
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.IconButtonDefaults
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.unit.dp
import com.jarvis.mobile.designsystem.JarvisTheme
import com.jarvis.mobile.designsystem.icons.MicIcon
import com.jarvis.mobile.resources.Res
import com.jarvis.mobile.resources.composer_answer_hint
import com.jarvis.mobile.resources.composer_hint
import com.jarvis.mobile.resources.composer_mic
import com.jarvis.mobile.resources.composer_send
import org.jetbrains.compose.resources.stringResource

/** Where the owner writes: a new request, or the answer when Jarvis has just asked something. */
@Composable
internal fun Composer(
    draft: String,
    canSend: Boolean,
    isAnswering: Boolean,
    onDraftChange: (String) -> Unit,
    onSend: () -> Unit,
    modifier: Modifier = Modifier,
    onMicClick: (() -> Unit)? = null,
) {
    val colors = JarvisTheme.colors
    val spacing = JarvisTheme.spacing
    val accent = if (isAnswering) colors.question else colors.accent
    Row(
        modifier.fillMaxWidth().padding(horizontal = spacing.m, vertical = spacing.s),
        horizontalArrangement = Arrangement.spacedBy(spacing.s),
        verticalAlignment = Alignment.Bottom,
    ) {
        OutlinedTextField(
            value = draft,
            onValueChange = onDraftChange,
            modifier = Modifier.weight(1f),
            placeholder = { Text(stringResource(if (isAnswering) Res.string.composer_answer_hint else Res.string.composer_hint)) },
            maxLines = MAX_LINES,
            shape = JarvisTheme.shapes.large,
            keyboardOptions = KeyboardOptions(capitalization = KeyboardCapitalization.Sentences, imeAction = ImeAction.Send),
            keyboardActions = KeyboardActions(onSend = { if (canSend) onSend() }),
            colors = OutlinedTextFieldDefaults.colors(
                focusedBorderColor = accent,
                unfocusedBorderColor = colors.outline,
                focusedContainerColor = colors.surface,
                unfocusedContainerColor = colors.surface,
                cursorColor = accent,
                focusedTextColor = colors.text,
                unfocusedTextColor = colors.text,
                focusedPlaceholderColor = colors.textMuted,
                unfocusedPlaceholderColor = colors.textMuted,
            ),
        )
        // With nothing typed the same place offers the microphone, as messaging apps do.
        val speaks = draft.isBlank() && onMicClick != null
        val isEnabled = speaks || canSend
        IconButton(
            onClick = { if (speaks) onMicClick?.invoke() else onSend() },
            modifier = Modifier
                .padding(bottom = 4.dp)
                .size(spacing.touchTarget)
                .background(if (isEnabled) accent else colors.surfaceRaised, JarvisTheme.shapes.pill),
            enabled = isEnabled,
            colors = IconButtonDefaults.iconButtonColors(contentColor = colors.onAccent, disabledContentColor = colors.textMuted),
        ) {
            if (speaks) {
                Icon(MicIcon, contentDescription = stringResource(Res.string.composer_mic))
            } else {
                Icon(Icons.AutoMirrored.Filled.Send, contentDescription = stringResource(Res.string.composer_send))
            }
        }
    }
}

private const val MAX_LINES = 5
