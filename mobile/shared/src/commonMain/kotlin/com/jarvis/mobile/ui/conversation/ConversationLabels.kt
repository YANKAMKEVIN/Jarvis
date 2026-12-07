package com.jarvis.mobile.ui.conversation

import androidx.compose.runtime.Composable
import com.jarvis.mobile.presentation.conversation.ConnectionUi
import com.jarvis.mobile.presentation.conversation.ConversationErrorUi
import com.jarvis.mobile.presentation.conversation.StepUi
import com.jarvis.mobile.resources.Res
import com.jarvis.mobile.resources.connection_connecting
import com.jarvis.mobile.resources.connection_offline
import com.jarvis.mobile.resources.connection_online
import com.jarvis.mobile.resources.error_listening_failed
import com.jarvis.mobile.resources.error_microphone_denied
import com.jarvis.mobile.resources.error_no_dictation
import com.jarvis.mobile.resources.error_text_too_long
import com.jarvis.mobile.resources.error_unexpected
import com.jarvis.mobile.resources.error_unreachable
import com.jarvis.mobile.resources.step_apps
import com.jarvis.mobile.resources.step_calendar
import com.jarvis.mobile.resources.step_files
import com.jarvis.mobile.resources.step_media
import com.jarvis.mobile.resources.step_memory
import com.jarvis.mobile.resources.step_message
import com.jarvis.mobile.resources.step_notes
import com.jarvis.mobile.resources.step_other
import com.jarvis.mobile.resources.step_screen
import com.jarvis.mobile.resources.step_thinking
import com.jarvis.mobile.resources.step_web
import org.jetbrains.compose.resources.stringResource

@Composable
internal fun ConnectionUi.label(): String = stringResource(
    when (this) {
        ConnectionUi.ONLINE -> Res.string.connection_online
        ConnectionUi.CONNECTING -> Res.string.connection_connecting
        ConnectionUi.OFFLINE -> Res.string.connection_offline
    },
)

/** What Jarvis is doing right now, in its own voice. */
@Composable
internal fun StepUi.label(): String = stringResource(
    when (this) {
        StepUi.THINKING -> Res.string.step_thinking
        StepUi.MEMORY -> Res.string.step_memory
        StepUi.APPS -> Res.string.step_apps
        StepUi.WEB -> Res.string.step_web
        StepUi.FILES -> Res.string.step_files
        StepUi.SCREEN -> Res.string.step_screen
        StepUi.MESSAGE -> Res.string.step_message
        StepUi.MEDIA -> Res.string.step_media
        StepUi.CALENDAR -> Res.string.step_calendar
        StepUi.NOTES -> Res.string.step_notes
        StepUi.OTHER -> Res.string.step_other
    },
)

@Composable
internal fun ConversationErrorUi.message(): String = when (this) {
    ConversationErrorUi.Unreachable -> stringResource(Res.string.error_unreachable)
    ConversationErrorUi.TextTooLong -> stringResource(Res.string.error_text_too_long)
    ConversationErrorUi.NoDictation -> stringResource(Res.string.error_no_dictation)
    ConversationErrorUi.MicrophoneDenied -> stringResource(Res.string.error_microphone_denied)
    ConversationErrorUi.ListeningFailed -> stringResource(Res.string.error_listening_failed)
    ConversationErrorUi.Unexpected -> stringResource(Res.string.error_unexpected)
    is ConversationErrorUi.Refused -> message
}
