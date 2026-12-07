package com.jarvis.mobile.presentation.app

import app.cash.turbine.test
import com.jarvis.mobile.domain.usecase.LoadPairedGatewayUseCase
import com.jarvis.mobile.domain.usecase.ObservePairedGatewayUseCase
import com.jarvis.mobile.fakes.FakePairingRepository
import com.jarvis.mobile.fakes.GATEWAY
import com.jarvis.mobile.presentation.MainDispatcherTest
import kotlinx.coroutines.test.runTest
import kotlin.test.Test
import kotlin.test.assertEquals

class AppViewModelTest : MainDispatcherTest() {
    private val repository = FakePairingRepository()

    private fun viewModel() = AppViewModel(LoadPairedGatewayUseCase(repository), ObservePairedGatewayUseCase(repository))

    @Test
    fun `attend la lecture de l'appairage puis montre l'ecran d'appairage`() = runTest {
        viewModel().state.test {
            assertEquals(AppUiState.Loading, awaitItem())
            assertEquals(AppUiState.Unpaired, awaitItem())
        }
    }

    @Test
    fun `ouvre la conversation quand un Mac est deja appaire`() = runTest {
        repository.stored = GATEWAY

        viewModel().state.test {
            assertEquals(AppUiState.Loading, awaitItem())
            assertEquals(AppUiState.Paired, awaitItem())
        }
    }

    @Test
    fun `suit l'appairage et son retrait`() = runTest {
        viewModel().state.test {
            assertEquals(AppUiState.Loading, awaitItem())
            assertEquals(AppUiState.Unpaired, awaitItem())

            repository.gateway.value = GATEWAY
            assertEquals(AppUiState.Paired, awaitItem())

            repository.unpair()
            assertEquals(AppUiState.Unpaired, awaitItem())
        }
    }
}
