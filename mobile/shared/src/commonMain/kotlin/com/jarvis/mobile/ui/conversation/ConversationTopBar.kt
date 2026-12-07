package com.jarvis.mobile.ui.conversation

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.MoreVert
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.jarvis.mobile.designsystem.JarvisTheme
import com.jarvis.mobile.designsystem.components.JarvisOrb
import com.jarvis.mobile.presentation.conversation.ConnectionUi
import com.jarvis.mobile.resources.Res
import com.jarvis.mobile.resources.app_name
import com.jarvis.mobile.resources.conversation_menu
import com.jarvis.mobile.resources.conversation_unpair
import org.jetbrains.compose.resources.stringResource

/** Who is on the other end (Jarvis, on which Mac), whether it listens, and the way out. */
@Composable
internal fun ConversationTopBar(
    gatewayName: String,
    connection: ConnectionUi,
    isWorking: Boolean,
    onUnpairClick: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val colors = JarvisTheme.colors
    val spacing = JarvisTheme.spacing
    Row(
        modifier.fillMaxWidth().padding(start = spacing.m, end = spacing.xs, top = spacing.s, bottom = spacing.s),
        horizontalArrangement = Arrangement.spacedBy(spacing.s),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        JarvisOrb(diameter = 40.dp, isWorking = isWorking)
        Column(Modifier.weight(1f)) {
            Text(
                stringResource(Res.string.app_name),
                Modifier.semantics { heading() },
                color = colors.text,
                style = JarvisTheme.typography.ui.titleMedium,
                fontWeight = FontWeight.SemiBold,
            )
            if (gatewayName.isNotBlank()) {
                Text(
                    gatewayName,
                    color = colors.textMuted,
                    style = JarvisTheme.typography.ui.bodySmall,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
            }
        }
        ConnectionBadge(connection)
        ConversationMenu(onUnpairClick)
    }
}

@Composable
private fun ConversationMenu(onUnpairClick: () -> Unit) {
    var isOpen by rememberSaveable { mutableStateOf(false) }
    Box {
        IconButton(onClick = { isOpen = true }) {
            Icon(Icons.Filled.MoreVert, contentDescription = stringResource(Res.string.conversation_menu), tint = JarvisTheme.colors.textMuted)
        }
        DropdownMenu(expanded = isOpen, onDismissRequest = { isOpen = false }) {
            DropdownMenuItem(
                text = { Text(stringResource(Res.string.conversation_unpair)) },
                onClick = {
                    isOpen = false
                    onUnpairClick()
                },
            )
        }
    }
}
