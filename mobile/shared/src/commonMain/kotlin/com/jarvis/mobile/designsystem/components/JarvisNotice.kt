package com.jarvis.mobile.designsystem.components

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Close
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import com.jarvis.mobile.designsystem.JarvisTheme
import com.jarvis.mobile.resources.Res
import com.jarvis.mobile.resources.notice_dismiss
import org.jetbrains.compose.resources.stringResource

/** Something went wrong, said in one sentence; announced by screen readers when it appears. */
@Composable
fun JarvisNotice(
    message: String,
    modifier: Modifier = Modifier,
    onDismiss: (() -> Unit)? = null,
) {
    val colors = JarvisTheme.colors
    val shape = JarvisTheme.shapes.small
    Row(
        modifier
            .fillMaxWidth()
            .clip(shape)
            .background(colors.surfaceRaised)
            .border(1.dp, colors.danger.copy(alpha = BORDER_ALPHA), shape)
            .padding(start = JarvisTheme.spacing.m, end = if (onDismiss == null) JarvisTheme.spacing.m else JarvisTheme.spacing.xs)
            .semantics { liveRegion = LiveRegionMode.Polite },
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Text(
            message,
            Modifier.weight(1f).padding(vertical = JarvisTheme.spacing.m),
            color = colors.text,
            style = JarvisTheme.typography.ui.bodyMedium,
        )
        if (onDismiss != null) {
            IconButton(onClick = onDismiss) {
                Icon(Icons.Filled.Close, contentDescription = stringResource(Res.string.notice_dismiss), tint = colors.textMuted)
            }
        }
    }
}

private const val BORDER_ALPHA = 0.7f
