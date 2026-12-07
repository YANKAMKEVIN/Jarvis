package com.jarvis.mobile.presentation.pairing

import com.jarvis.mobile.domain.model.AppError
import com.jarvis.mobile.domain.model.AppResult
import com.jarvis.mobile.domain.usecase.PairDeviceUseCase
import com.jarvis.mobile.domain.usecase.ParsePairingLinkUseCase
import com.jarvis.mobile.fakes.FakePairingRepository
import com.jarvis.mobile.fakes.GATEWAY
import com.jarvis.mobile.presentation.MainDispatcherTest
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.test.advanceUntilIdle
import kotlinx.coroutines.test.runTest
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertNull
import kotlin.test.assertTrue

@OptIn(ExperimentalCoroutinesApi::class)
class PairingViewModelTest : MainDispatcherTest() {
    private val repository = FakePairingRepository()
    private val viewModel = PairingViewModel(PairDeviceUseCase(ParsePairingLinkUseCase(), repository)) { "Galaxy S24" }
    private val link = "jarvis://pair?v=1&hosts=home&port=8765&fp=${"ab".repeat(32)}&code=abc&name=Mac"

    @Test
    fun `n'autorise l'envoi qu'avec un lien saisi`() {
        assertFalse(viewModel.state.value.canSubmit)

        viewModel.onEvent(PairingEvent.LinkChanged(link))

        assertTrue(viewModel.state.value.canSubmit)
    }

    @Test
    fun `appaire avec le lien saisi et le nom du telephone`() = runTest {
        viewModel.onEvent(PairingEvent.LinkChanged(link))
        viewModel.onEvent(PairingEvent.SubmitClicked)

        assertTrue(viewModel.state.value.isPairing)
        assertFalse(viewModel.state.value.canSubmit)
        advanceUntilIdle()

        assertEquals(PairingUiState(), viewModel.state.value)
        assertEquals("Galaxy S24", repository.pairCalls.single().second)
        assertEquals(GATEWAY, repository.gateway.value)
    }

    @Test
    fun `appaire directement avec un QR code lu`() = runTest {
        viewModel.onEvent(PairingEvent.CodeScanned(link))
        advanceUntilIdle()

        assertEquals("abc", repository.pairCalls.single().first.code)
    }

    @Test
    fun `ignore un second envoi pendant l'appairage`() = runTest {
        viewModel.onEvent(PairingEvent.CodeScanned(link))
        viewModel.onEvent(PairingEvent.CodeScanned(link))
        advanceUntilIdle()

        assertEquals(1, repository.pairCalls.size)
    }

    @Test
    fun `garde le lien et montre l'erreur quand l'appairage echoue`() = runTest {
        repository.pairResult = AppResult.Failure(AppError.InvalidCode)
        viewModel.onEvent(PairingEvent.LinkChanged(link))
        viewModel.onEvent(PairingEvent.SubmitClicked)
        advanceUntilIdle()

        assertEquals(PairingUiState(link = link, error = PairingErrorUi.INVALID_CODE), viewModel.state.value)
    }

    @Test
    fun `efface l'erreur quand elle est fermee ou que le lien change`() = runTest {
        viewModel.onEvent(PairingEvent.CodeScanned("pas un lien"))
        advanceUntilIdle()
        assertEquals(PairingErrorUi.INVALID_LINK, viewModel.state.value.error)

        viewModel.onEvent(PairingEvent.ErrorDismissed)
        assertNull(viewModel.state.value.error)

        viewModel.onEvent(PairingEvent.ScanFailed)
        assertEquals(PairingErrorUi.SCAN_FAILED, viewModel.state.value.error)

        viewModel.onEvent(PairingEvent.LinkChanged("j"))
        assertNull(viewModel.state.value.error)
    }

    @Test
    fun `traduit chaque erreur d'appairage`() {
        assertEquals(PairingErrorUi.INVALID_LINK, AppError.InvalidLink.toPairingError())
        assertEquals(PairingErrorUi.INVALID_CODE, AppError.InvalidCode.toPairingError())
        assertEquals(PairingErrorUi.UNREACHABLE, AppError.Unreachable.toPairingError())
        assertEquals(PairingErrorUi.TOO_MANY_ATTEMPTS, AppError.TooManyAttempts.toPairingError())
        assertEquals(PairingErrorUi.UNEXPECTED, AppError.Unexpected.toPairingError())
        assertEquals(PairingErrorUi.UNEXPECTED, AppError.Rejected("x", "y").toPairingError())
    }
}
