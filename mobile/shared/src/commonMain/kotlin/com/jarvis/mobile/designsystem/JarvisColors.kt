package com.jarvis.mobile.designsystem

import androidx.compose.material3.ColorScheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Immutable
import androidx.compose.ui.graphics.Color

/**
 * Jarvis lives at night, like its window on the Mac: deep blue paper, pale blue ink, and one colour
 * per meaning (blue: Jarvis and actions, mint: done, pink: refused or failed, violet: Jarvis asks).
 */
@Immutable
data class JarvisColors(
    val background: Color = Color(0xFF081421),
    val backgroundRaised: Color = Color(0xFF0D1C2B),
    val surface: Color = Color(0xFF14273A),
    val surfaceRaised: Color = Color(0xFF1D3449),
    val outline: Color = Color(0xFF304659),
    val text: Color = Color(0xFFEEF7FF),
    val textMuted: Color = Color(0xFFAEBDD0),
    val accent: Color = Color(0xFF83CFFF),
    val onAccent: Color = Color(0xFF081421),
    val success: Color = Color(0xFF8AF0BE),
    val danger: Color = Color(0xFFEE99B9),
    val question: Color = Color(0xFFC5ADFF),
)

internal fun JarvisColors.toMaterialScheme(): ColorScheme = darkColorScheme(
    primary = accent,
    onPrimary = onAccent,
    secondary = success,
    onSecondary = onAccent,
    tertiary = question,
    onTertiary = onAccent,
    background = background,
    onBackground = text,
    surface = surface,
    onSurface = text,
    surfaceVariant = surfaceRaised,
    onSurfaceVariant = textMuted,
    outline = outline,
    error = danger,
    onError = onAccent,
)
