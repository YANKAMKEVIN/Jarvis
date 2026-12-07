package com.jarvis.mobile.ui.app

import androidx.compose.animation.Crossfade
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.jarvis.mobile.designsystem.JarvisTheme
import com.jarvis.mobile.designsystem.components.JarvisBackground
import com.jarvis.mobile.presentation.app.AppUiState
import com.jarvis.mobile.presentation.app.AppViewModel
import com.jarvis.mobile.ui.conversation.ConversationScreen
import com.jarvis.mobile.ui.pairing.PairingScreen
import org.koin.compose.viewmodel.koinViewModel

/** Root of the shared UI, hosted by the Android Activity and the iOS UIViewController. */
@Composable
fun JarvisApp(viewModel: AppViewModel = koinViewModel()) {
    JarvisTheme {
        val state by viewModel.state.collectAsStateWithLifecycle()
        JarvisBackground {
            Crossfade(state) { face ->
                when (face) {
                    // The stored pairing is read in a few milliseconds: the night sky alone, no flash of a wrong screen.
                    AppUiState.Loading -> Unit
                    AppUiState.Unpaired -> PairingScreen()
                    AppUiState.Paired -> ConversationScreen()
                }
            }
        }
    }
}
