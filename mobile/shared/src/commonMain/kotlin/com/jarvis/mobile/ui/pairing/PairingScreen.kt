package com.jarvis.mobile.ui.pairing

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.tooling.preview.Preview
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.jarvis.mobile.designsystem.JarvisTheme
import com.jarvis.mobile.designsystem.components.JarvisBackground
import com.jarvis.mobile.designsystem.components.JarvisButton
import com.jarvis.mobile.designsystem.components.JarvisNotice
import com.jarvis.mobile.designsystem.components.JarvisOrb
import com.jarvis.mobile.designsystem.components.JarvisOutlinedButton
import com.jarvis.mobile.platform.IncomingLinks
import com.jarvis.mobile.platform.QrScanResult
import com.jarvis.mobile.platform.rememberQrScanner
import com.jarvis.mobile.presentation.pairing.PairingErrorUi
import com.jarvis.mobile.presentation.pairing.PairingEvent
import com.jarvis.mobile.presentation.pairing.PairingUiState
import com.jarvis.mobile.presentation.pairing.PairingViewModel
import com.jarvis.mobile.resources.Res
import com.jarvis.mobile.resources.app_name
import com.jarvis.mobile.resources.pairing_in_progress
import com.jarvis.mobile.resources.pairing_link_alternative
import com.jarvis.mobile.resources.pairing_scan
import com.jarvis.mobile.resources.pairing_submit
import com.jarvis.mobile.resources.pairing_subtitle
import kotlinx.coroutines.launch
import org.jetbrains.compose.resources.stringResource
import org.koin.compose.koinInject
import org.koin.compose.viewmodel.koinViewModel

@Composable
fun PairingScreen(viewModel: PairingViewModel = koinViewModel(), incomingLinks: IncomingLinks = koinInject()) {
    val state by viewModel.state.collectAsStateWithLifecycle()
    val scanner = rememberQrScanner()
    val scope = rememberCoroutineScope()
    // The Mac's QR code read by the phone's own camera opens the app with the link: pair at once.
    val incoming by incomingLinks.link.collectAsStateWithLifecycle()
    LaunchedEffect(incoming) {
        incoming?.let { link ->
            incomingLinks.consume()
            viewModel.onEvent(PairingEvent.CodeScanned(link))
        }
    }
    PairingScreenContent(
        state = state,
        canScan = scanner != null,
        onScanClick = {
            scope.launch {
                when (val result = scanner?.scan()) {
                    is QrScanResult.Read -> viewModel.onEvent(PairingEvent.CodeScanned(result.content))
                    QrScanResult.Failed -> viewModel.onEvent(PairingEvent.ScanFailed)
                    QrScanResult.Cancelled, null -> Unit
                }
            }
        },
        onEvent = viewModel::onEvent,
    )
}

@Composable
fun PairingScreenContent(
    state: PairingUiState,
    canScan: Boolean,
    onScanClick: () -> Unit,
    onEvent: (PairingEvent) -> Unit,
) {
    val spacing = JarvisTheme.spacing
    Box(Modifier.fillMaxSize().windowInsetsPadding(WindowInsets.safeDrawing), contentAlignment = Alignment.TopCenter) {
        Column(
            Modifier.widthIn(max = spacing.contentMaxWidth).fillMaxWidth().verticalScroll(rememberScrollState()).padding(spacing.l),
            verticalArrangement = Arrangement.spacedBy(spacing.l),
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            PairingHeader(isPairing = state.isPairing)
            PairingSteps(canScan)
            state.error?.let { error -> JarvisNotice(error.message(), onDismiss = { onEvent(PairingEvent.ErrorDismissed) }) }
            PairingActions(state, canScan, onScanClick, onEvent)
        }
    }
}

@Composable
private fun PairingHeader(isPairing: Boolean) {
    val colors = JarvisTheme.colors
    Column(horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(JarvisTheme.spacing.s)) {
        JarvisOrb(Modifier.padding(top = JarvisTheme.spacing.l), isWorking = isPairing)
        Text(
            stringResource(Res.string.app_name),
            Modifier.semantics { heading() },
            color = colors.text,
            style = JarvisTheme.typography.display,
        )
        Text(
            stringResource(if (isPairing) Res.string.pairing_in_progress else Res.string.pairing_subtitle),
            color = colors.textMuted,
            style = JarvisTheme.typography.ui.bodyLarge,
            textAlign = TextAlign.Center,
        )
    }
}

@Composable
private fun PairingActions(
    state: PairingUiState,
    canScan: Boolean,
    onScanClick: () -> Unit,
    onEvent: (PairingEvent) -> Unit,
) {
    val submit = { onEvent(PairingEvent.SubmitClicked) }
    Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(JarvisTheme.spacing.m)) {
        if (canScan) {
            JarvisButton(stringResource(Res.string.pairing_scan), onScanClick, Modifier.fillMaxWidth(), enabled = !state.isPairing)
            Text(
                stringResource(Res.string.pairing_link_alternative),
                Modifier.fillMaxWidth(),
                color = JarvisTheme.colors.textMuted,
                style = JarvisTheme.typography.ui.bodySmall,
                textAlign = TextAlign.Center,
            )
        }
        PairingLinkField(
            link = state.link,
            enabled = !state.isPairing,
            onLinkChange = { onEvent(PairingEvent.LinkChanged(it)) },
            onSubmit = { if (state.canSubmit) submit() },
        )
        val label = stringResource(Res.string.pairing_submit)
        if (canScan) {
            JarvisOutlinedButton(label, submit, Modifier.fillMaxWidth(), enabled = state.canSubmit)
        } else {
            JarvisButton(label, submit, Modifier.fillMaxWidth(), enabled = state.canSubmit)
        }
    }
}

@Preview
@Composable
private fun PairingScreenPreview() {
    JarvisTheme {
        JarvisBackground { PairingScreenContent(PairingUiState(), canScan = true, onScanClick = {}, onEvent = {}) }
    }
}

@Preview
@Composable
private fun PairingScreenErrorPreview() {
    JarvisTheme {
        JarvisBackground {
            PairingScreenContent(
                PairingUiState(link = "jarvis://pair?v=1", error = PairingErrorUi.INVALID_CODE),
                canScan = false,
                onScanClick = {},
                onEvent = {},
            )
        }
    }
}
