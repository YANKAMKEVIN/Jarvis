package com.jarvis.mobile.designsystem

import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.runtime.Immutable
import androidx.compose.ui.graphics.Shape
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp

@Immutable
data class JarvisSpacing(
    val xs: Dp = 4.dp,
    val s: Dp = 8.dp,
    val m: Dp = 16.dp,
    val l: Dp = 24.dp,
    val xl: Dp = 32.dp,
    /** Minimum touch target everywhere (accessibility). */
    val touchTarget: Dp = 48.dp,
    /** Widest a column of text grows on a tablet or an unfolded phone. */
    val contentMaxWidth: Dp = 560.dp,
)

@Immutable
data class JarvisShapes(
    val small: Shape = RoundedCornerShape(12.dp),
    val medium: Shape = RoundedCornerShape(18.dp),
    val large: Shape = RoundedCornerShape(26.dp),
    val pill: Shape = CircleShape,
)
