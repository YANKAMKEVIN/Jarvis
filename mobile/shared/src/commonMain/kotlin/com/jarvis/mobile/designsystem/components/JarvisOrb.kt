package com.jarvis.mobile.designsystem.components

import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.size
import androidx.compose.runtime.Composable
import androidx.compose.runtime.State
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import com.jarvis.mobile.designsystem.JarvisTheme
import com.jarvis.mobile.platform.rememberReducedMotion

/**
 * Jarvis' face: a core of light inside two orbiting arcs. It breathes slowly at rest and spins
 * faster while Jarvis [isWorking]; it holds still when the system asks for less motion.
 * While it listens, [level] (the loudness of the voice, 0 to 1) makes its core and halo swell:
 * that is feedback, not decor, so it stays even with less motion.
 * Screen readers skip it: the text beside it says the same.
 */
@Composable
fun JarvisOrb(
    modifier: Modifier = Modifier,
    diameter: Dp = 120.dp,
    isWorking: Boolean = false,
    level: (() -> Float)? = null,
) {
    val colors = JarvisTheme.colors
    val motion = if (rememberReducedMotion()) null else rememberOrbMotion(isWorking)
    Canvas(modifier.size(diameter).clearAndSetSemantics {}) {
        // Read while drawing: a frame of the animation redraws the orb without recomposing anything.
        val turn = motion?.turn?.value ?: STILL_TURN
        val breath = motion?.breath?.value ?: 1f
        val voice = level?.invoke()?.coerceIn(0f, 1f) ?: 0f
        val radius = size.minDimension / 2
        val halo = (HALO_ALPHA * breath + HALO_VOICE * voice).coerceAtMost(1f)
        drawCircle(Brush.radialGradient(listOf(colors.accent.copy(alpha = halo), Color.Transparent), radius = radius), radius)
        val core = radius * CORE_RATIO * (CORE_REST + CORE_SWELL * breath + CORE_VOICE * voice)
        drawCircle(Brush.radialGradient(listOf(Color.White, colors.accent, colors.accent.copy(alpha = 0f)), radius = core), core)
        orbit(colors.accent, radius * OUTER_RATIO, turn, OUTER_SWEEP)
        orbit(colors.question, radius * INNER_RATIO, -turn * INNER_SPEED, INNER_SWEEP)
    }
}

private class OrbMotion(val turn: State<Float>, val breath: State<Float>)

// Infinite transitions, not coroutine loops: UI tests pause them instead of waiting for them forever.
@Composable
private fun rememberOrbMotion(isWorking: Boolean): OrbMotion {
    val transition = rememberInfiniteTransition()
    val turn = transition.animateFloat(
        initialValue = 0f,
        targetValue = FULL_TURN,
        animationSpec = infiniteRepeatable(tween(if (isWorking) WORKING_TURN_MS else RESTING_TURN_MS, easing = LinearEasing)),
    )
    val breath = transition.animateFloat(
        initialValue = BREATH_LOW,
        targetValue = 1f,
        animationSpec = infiniteRepeatable(tween(BREATH_MS), RepeatMode.Reverse),
    )
    return remember(turn, breath) { OrbMotion(turn, breath) }
}

private fun DrawScope.orbit(color: Color, radius: Float, startAngle: Float, sweep: Float) {
    val stroke = size.minDimension * STROKE_RATIO
    drawArc(
        color = color,
        startAngle = startAngle,
        sweepAngle = sweep,
        useCenter = false,
        topLeft = Offset(center.x - radius, center.y - radius),
        size = Size(radius * 2, radius * 2),
        style = Stroke(stroke, cap = StrokeCap.Round),
    )
    drawArc(
        color = color.copy(alpha = TRAIL_ALPHA),
        startAngle = startAngle + HALF_TURN,
        sweepAngle = sweep / 2,
        useCenter = false,
        topLeft = Offset(center.x - radius, center.y - radius),
        size = Size(radius * 2, radius * 2),
        style = Stroke(stroke, cap = StrokeCap.Round),
    )
}

private const val FULL_TURN = 360f
private const val HALF_TURN = 180f
private const val STILL_TURN = 300f
private const val RESTING_TURN_MS = 14_000
private const val WORKING_TURN_MS = 2_800
private const val BREATH_MS = 2_600
private const val BREATH_LOW = 0.55f
private const val HALO_ALPHA = 0.30f
private const val HALO_VOICE = 0.40f
private const val CORE_VOICE = 0.45f
private const val CORE_RATIO = 0.46f
private const val CORE_REST = 0.86f
private const val CORE_SWELL = 0.14f
private const val OUTER_RATIO = 0.82f
private const val INNER_RATIO = 0.64f
private const val OUTER_SWEEP = 110f
private const val INNER_SWEEP = 70f
private const val INNER_SPEED = 1.6f
private const val STROKE_RATIO = 0.028f
private const val TRAIL_ALPHA = 0.35f
