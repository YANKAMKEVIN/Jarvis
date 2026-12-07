package com.jarvis.mobile.designsystem.components

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxScope
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Brush
import com.jarvis.mobile.designsystem.JarvisTheme

/** The night sky every screen is drawn on: a little lighter at the top, where the orb glows. */
@Composable
fun JarvisBackground(modifier: Modifier = Modifier, content: @Composable BoxScope.() -> Unit) {
    val colors = JarvisTheme.colors
    Box(
        modifier.fillMaxSize().background(Brush.verticalGradient(listOf(colors.backgroundRaised, colors.background))),
        content = content,
    )
}
