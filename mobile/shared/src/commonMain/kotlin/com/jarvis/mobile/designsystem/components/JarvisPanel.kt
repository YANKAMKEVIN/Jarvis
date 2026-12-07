package com.jarvis.mobile.designsystem.components

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.padding
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp
import com.jarvis.mobile.designsystem.JarvisTheme

/** A raised sheet with a hairline in [tint]: what Jarvis says, asks or wants confirmed. */
@Composable
fun JarvisPanel(
    modifier: Modifier = Modifier,
    tint: Color = JarvisTheme.colors.outline,
    content: @Composable ColumnScope.() -> Unit,
) {
    val shape = JarvisTheme.shapes.medium
    Column(
        modifier
            .clip(shape)
            .background(JarvisTheme.colors.surface)
            .border(1.dp, tint, shape)
            .padding(JarvisTheme.spacing.m),
        verticalArrangement = Arrangement.spacedBy(JarvisTheme.spacing.s),
        content = content,
    )
}
