package com.jarvis.mobile.presentation.pairing

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.jarvis.mobile.domain.model.AppResult
import com.jarvis.mobile.domain.usecase.PairDeviceUseCase
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

/** How this phone introduces itself to the Mac ("Galaxy S24"). */
fun interface DeviceNameProvider {
    fun deviceName(): String
}

class PairingViewModel(
    private val pairDevice: PairDeviceUseCase,
    private val deviceName: DeviceNameProvider,
) : ViewModel() {
    private val _state = MutableStateFlow(PairingUiState())
    val state: StateFlow<PairingUiState> = _state.asStateFlow()

    fun onEvent(event: PairingEvent) {
        when (event) {
            is PairingEvent.LinkChanged -> _state.update { it.copy(link = event.text, error = null) }
            PairingEvent.SubmitClicked -> pair(_state.value.link)
            is PairingEvent.CodeScanned -> pair(event.content)
            PairingEvent.ScanFailed -> _state.update { it.copy(error = PairingErrorUi.SCAN_FAILED) }
            PairingEvent.ErrorDismissed -> _state.update { it.copy(error = null) }
        }
    }

    /** On success there is nothing to do here: the app leaves this screen as soon as a Mac is paired. */
    private fun pair(link: String) {
        if (_state.value.isPairing) return
        _state.update { it.copy(isPairing = true, error = null) }
        viewModelScope.launch {
            val result = pairDevice(link, deviceName.deviceName())
            _state.update {
                when (result) {
                    is AppResult.Success -> it.copy(isPairing = false, link = "")
                    is AppResult.Failure -> it.copy(isPairing = false, error = result.error.toPairingError())
                }
            }
        }
    }
}
