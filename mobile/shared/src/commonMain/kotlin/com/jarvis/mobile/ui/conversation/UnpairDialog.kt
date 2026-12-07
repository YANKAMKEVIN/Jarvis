package com.jarvis.mobile.ui.conversation

import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import com.jarvis.mobile.designsystem.JarvisTheme
import com.jarvis.mobile.resources.Res
import com.jarvis.mobile.resources.unpair_body
import com.jarvis.mobile.resources.unpair_cancel
import com.jarvis.mobile.resources.unpair_confirm
import com.jarvis.mobile.resources.unpair_title
import org.jetbrains.compose.resources.stringResource

/** Unpairing forgets the Mac: asked twice, since coming back takes a new QR code. */
@Composable
internal fun UnpairDialog(onConfirm: () -> Unit, onDismiss: () -> Unit) {
    val colors = JarvisTheme.colors
    AlertDialog(
        onDismissRequest = onDismiss,
        confirmButton = { TextButton(onClick = onConfirm) { Text(stringResource(Res.string.unpair_confirm), color = colors.danger) } },
        dismissButton = { TextButton(onClick = onDismiss) { Text(stringResource(Res.string.unpair_cancel), color = colors.text) } },
        title = { Text(stringResource(Res.string.unpair_title)) },
        text = { Text(stringResource(Res.string.unpair_body)) },
        containerColor = colors.surfaceRaised,
        titleContentColor = colors.text,
        textContentColor = colors.textMuted,
    )
}
