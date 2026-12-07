package com.jarvis.mobile.designsystem.components

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.heightIn
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import com.jarvis.mobile.designsystem.JarvisTheme

/** The main action of a screen or a card: filled with Jarvis' blue. */
@Composable
fun JarvisButton(
    text: String,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
    enabled: Boolean = true,
) {
    val colors = JarvisTheme.colors
    Button(
        onClick = onClick,
        modifier = modifier.heightIn(min = JarvisTheme.spacing.touchTarget),
        enabled = enabled,
        shape = JarvisTheme.shapes.pill,
        colors = ButtonDefaults.buttonColors(
            containerColor = colors.accent,
            contentColor = colors.onAccent,
            disabledContainerColor = colors.surfaceRaised,
            disabledContentColor = colors.textMuted,
        ),
        contentPadding = CONTENT_PADDING,
    ) {
        ButtonLabel(text)
    }
}

/** The quieter choice next to a [JarvisButton] (refuse, cancel): outlined, in [tint]. */
@Composable
fun JarvisOutlinedButton(
    text: String,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
    enabled: Boolean = true,
    tint: Color = JarvisTheme.colors.text,
) {
    val colors = JarvisTheme.colors
    OutlinedButton(
        onClick = onClick,
        modifier = modifier.heightIn(min = JarvisTheme.spacing.touchTarget),
        enabled = enabled,
        shape = JarvisTheme.shapes.pill,
        colors = ButtonDefaults.outlinedButtonColors(contentColor = tint, disabledContentColor = colors.textMuted),
        border = BorderStroke(1.dp, if (enabled) tint.copy(alpha = BORDER_ALPHA) else colors.outline),
        contentPadding = CONTENT_PADDING,
    ) {
        ButtonLabel(text)
    }
}

@Composable
private fun ButtonLabel(text: String) {
    Text(text, style = JarvisTheme.typography.ui.labelLarge, fontWeight = FontWeight.SemiBold, textAlign = TextAlign.Center)
}

private val CONTENT_PADDING = PaddingValues(horizontal = 22.dp, vertical = 12.dp)
private const val BORDER_ALPHA = 0.6f
