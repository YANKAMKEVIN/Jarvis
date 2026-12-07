package com.jarvis.mobile.designsystem

import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.ReadOnlyComposable
import androidx.compose.runtime.staticCompositionLocalOf

private val LocalJarvisColors = staticCompositionLocalOf { JarvisColors() }
private val LocalJarvisTypography = staticCompositionLocalOf<JarvisTypography> { error("JarvisTheme missing") }
private val LocalJarvisSpacing = staticCompositionLocalOf { JarvisSpacing() }
private val LocalJarvisShapes = staticCompositionLocalOf { JarvisShapes() }

/** The one theme of the app: there is no light variant, Jarvis is drawn at night everywhere. */
@Composable
fun JarvisTheme(content: @Composable () -> Unit) {
    val colors = JarvisColors()
    val typography = jarvisTypography()
    CompositionLocalProvider(
        LocalJarvisColors provides colors,
        LocalJarvisTypography provides typography,
        LocalJarvisSpacing provides JarvisSpacing(),
        LocalJarvisShapes provides JarvisShapes(),
    ) {
        MaterialTheme(
            colorScheme = colors.toMaterialScheme(),
            typography = typography.ui,
            content = content,
        )
    }
}

object JarvisTheme {
    val colors: JarvisColors
        @Composable @ReadOnlyComposable
        get() = LocalJarvisColors.current
    val typography: JarvisTypography
        @Composable @ReadOnlyComposable
        get() = LocalJarvisTypography.current
    val spacing: JarvisSpacing
        @Composable @ReadOnlyComposable
        get() = LocalJarvisSpacing.current
    val shapes: JarvisShapes
        @Composable @ReadOnlyComposable
        get() = LocalJarvisShapes.current
}
