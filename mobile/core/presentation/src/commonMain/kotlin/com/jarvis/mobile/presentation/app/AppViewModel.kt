package com.jarvis.mobile.presentation.app

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.jarvis.mobile.domain.usecase.LoadPairedGatewayUseCase
import com.jarvis.mobile.domain.usecase.ObservePairedGatewayUseCase
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.launch

/** Which of the app's two faces is shown. */
sealed interface AppUiState {
    /** The stored pairing is being read: nothing to show yet. */
    data object Loading : AppUiState

    data object Unpaired : AppUiState

    data object Paired : AppUiState
}

class AppViewModel(
    loadPairedGateway: LoadPairedGatewayUseCase,
    observePairedGateway: ObservePairedGatewayUseCase,
) : ViewModel() {
    private val loaded = MutableStateFlow(false)

    val state: StateFlow<AppUiState> = combine(loaded, observePairedGateway()) { isLoaded, gateway ->
        when {
            !isLoaded -> AppUiState.Loading
            gateway == null -> AppUiState.Unpaired
            else -> AppUiState.Paired
        }
    }.stateIn(viewModelScope, SharingStarted.Eagerly, AppUiState.Loading)

    init {
        viewModelScope.launch {
            loadPairedGateway()
            loaded.value = true
        }
    }
}
