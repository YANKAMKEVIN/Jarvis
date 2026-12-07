package com.jarvis.mobile.ui.conversation

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.unit.dp
import com.jarvis.mobile.designsystem.JarvisTheme

/** What the owner asked, on the right, with the time it was sent. */
@Composable
internal fun RequestBubble(text: String, time: String, modifier: Modifier = Modifier) {
    val colors = JarvisTheme.colors
    Column(modifier.fillMaxWidth().padding(start = 56.dp), horizontalAlignment = Alignment.End) {
        Text(
            text,
            Modifier.clip(BUBBLE).background(colors.accent).padding(horizontal = 14.dp, vertical = 10.dp),
            color = colors.onAccent,
            style = JarvisTheme.typography.ui.bodyLarge,
        )
        Text(time, Modifier.padding(top = JarvisTheme.spacing.xs), color = colors.textMuted, style = JarvisTheme.typography.ui.labelSmall)
    }
}

// The corner nearest to the sender is tighter: the bubble points at them.
private val BUBBLE = RoundedCornerShape(topStart = 18.dp, topEnd = 18.dp, bottomEnd = 6.dp, bottomStart = 18.dp)
