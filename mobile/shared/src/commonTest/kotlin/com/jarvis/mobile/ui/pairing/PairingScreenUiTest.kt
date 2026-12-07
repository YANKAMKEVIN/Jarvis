package com.jarvis.mobile.ui.pairing

import androidx.compose.ui.test.ExperimentalTestApi
import androidx.compose.ui.test.assertHasClickAction
import androidx.compose.ui.test.assertHeightIsAtLeast
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.assertIsEnabled
import androidx.compose.ui.test.assertIsNotEnabled
import androidx.compose.ui.test.hasSetTextAction
import androidx.compose.ui.test.onNodeWithContentDescription
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollTo
import androidx.compose.ui.test.performTextInput
import androidx.compose.ui.test.runComposeUiTest
import androidx.compose.ui.unit.dp
import com.jarvis.mobile.presentation.pairing.PairingErrorUi
import com.jarvis.mobile.presentation.pairing.PairingEvent
import com.jarvis.mobile.presentation.pairing.PairingUiState
import com.jarvis.mobile.ui.setScreen
import kotlin.test.Test
import kotlin.test.assertEquals

@OptIn(ExperimentalTestApi::class)
class PairingScreenUiTest {
    private val events = mutableListOf<PairingEvent>()
    private var scans = 0

    @Test
    fun `propose de scanner le QR code quand le telephone sait le faire`() = runComposeUiTest {
        setScreen { PairingScreenContent(PairingUiState(), canScan = true, onScanClick = { scans++ }, onEvent = events::add) }

        onNodeWithText("Relie ce téléphone au Jarvis de ton Mac.").assertIsDisplayed()
        onNodeWithText("Scanne le QR code qui s’affiche.").assertIsDisplayed()
        onNodeWithText("Scanner le QR code").assertHasClickAction().assertHeightIsAtLeast(48.dp).performClick()

        assertEquals(1, scans)
    }

    @Test
    fun `fait coller le lien quand il n'y a pas de scanner`() = runComposeUiTest {
        setScreen { PairingScreenContent(PairingUiState(), canScan = false, onScanClick = {}, onEvent = events::add) }

        onNodeWithText("Colle ici le lien écrit sous le QR code.").assertIsDisplayed()
        onNodeWithText("Scanner le QR code").assertDoesNotExist()
        onNodeWithText("Relier").performScrollTo().assertIsNotEnabled()

        onNode(hasSetTextAction()).performTextInput("jarvis://pair")
        assertEquals(listOf<PairingEvent>(PairingEvent.LinkChanged("jarvis://pair")), events)
    }

    @Test
    fun `envoie le lien saisi`() = runComposeUiTest {
        setScreen {
            PairingScreenContent(PairingUiState(link = "jarvis://pair?v=1"), canScan = false, onScanClick = {}, onEvent = events::add)
        }

        onNodeWithText("Relier").performScrollTo().assertIsEnabled().assertHeightIsAtLeast(48.dp).performClick()

        assertEquals(listOf<PairingEvent>(PairingEvent.SubmitClicked), events)
    }

    @Test
    fun `bloque les actions pendant l'appairage`() = runComposeUiTest {
        setScreen {
            PairingScreenContent(
                PairingUiState(link = "jarvis://pair?v=1", isPairing = true),
                canScan = true,
                onScanClick = {},
                onEvent = events::add,
            )
        }

        onNodeWithText("Connexion au Mac…").assertIsDisplayed()
        onNodeWithText("Scanner le QR code").assertIsNotEnabled()
        onNodeWithText("Relier").performScrollTo().assertIsNotEnabled()
    }

    @Test
    fun `explique l'erreur et la laisse fermer`() = runComposeUiTest {
        setScreen {
            PairingScreenContent(PairingUiState(error = PairingErrorUi.INVALID_LINK), canScan = true, onScanClick = {}, onEvent = events::add)
        }

        onNodeWithText("Ce n’est pas un lien d’appairage Jarvis.").assertIsDisplayed()
        onNodeWithContentDescription("Fermer").performClick()

        assertEquals(listOf<PairingEvent>(PairingEvent.ErrorDismissed), events)
    }
}
