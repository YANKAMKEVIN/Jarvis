package com.jarvis.mobile.ui.pairing

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.size
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.jarvis.mobile.designsystem.JarvisTheme
import com.jarvis.mobile.designsystem.components.JarvisPanel
import com.jarvis.mobile.resources.Res
import com.jarvis.mobile.resources.pairing_step_command
import com.jarvis.mobile.resources.pairing_step_paste
import com.jarvis.mobile.resources.pairing_step_private
import com.jarvis.mobile.resources.pairing_step_scan
import org.jetbrains.compose.resources.stringResource

/** The three things to know before pairing; the second depends on whether this phone can scan. */
@Composable
internal fun PairingSteps(canScan: Boolean, modifier: Modifier = Modifier) {
    JarvisPanel(modifier) {
        val steps = listOf(
            Res.string.pairing_step_command,
            if (canScan) Res.string.pairing_step_scan else Res.string.pairing_step_paste,
            Res.string.pairing_step_private,
        )
        steps.forEachIndexed { index, step -> PairingStep(index + 1, stringResource(step)) }
    }
}

@Composable
private fun PairingStep(number: Int, text: String) {
    val colors = JarvisTheme.colors
    Row(horizontalArrangement = Arrangement.spacedBy(JarvisTheme.spacing.m), verticalAlignment = Alignment.CenterVertically) {
        Box(
            Modifier.size(28.dp).clip(JarvisTheme.shapes.pill).background(colors.surfaceRaised).clearAndSetSemantics {},
            contentAlignment = Alignment.Center,
        ) {
            Text("$number", color = colors.accent, style = JarvisTheme.typography.ui.labelLarge, fontWeight = FontWeight.Bold)
        }
        Text(text, Modifier.weight(1f), color = colors.text, style = JarvisTheme.typography.ui.bodyMedium)
    }
}
