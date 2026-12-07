package com.jarvis.mobile.ui.conversation

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.test.ExperimentalTestApi
import androidx.compose.ui.test.assertHeightIsAtLeast
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.runComposeUiTest
import androidx.compose.ui.unit.dp
import com.jarvis.mobile.ui.setScreen
import kotlin.test.Test
import kotlin.test.assertEquals

@OptIn(ExperimentalTestApi::class)
class ListeningOverlayUiTest {
    @Test
    fun `dit que le micro s'ouvre puis qu'il ecoute puis ecrit la phrase`() = runComposeUiTest {
        var listening by mutableStateOf(ListeningUi())
        setScreen { ListeningOverlay(listening, level = { 0.5f }, onCancel = {}) }

        onNodeWithText("J’ouvre le micro…").assertIsDisplayed()

        listening = ListeningUi(isReady = true)
        onNodeWithText("Je t’écoute").assertIsDisplayed()
        onNodeWithText("Parle, j’envoie dès que tu as fini.").assertIsDisplayed()

        listening = ListeningUi(isReady = true, transcript = "Mets le volume à trente")
        onNodeWithText("Mets le volume à trente").assertIsDisplayed()
        onNodeWithText("Je t’écoute").assertDoesNotExist()
    }

    @Test
    fun `laisse abandonner l'ecoute`() = runComposeUiTest {
        var cancels = 0
        setScreen { ListeningOverlay(ListeningUi(isReady = true), level = { 0f }, onCancel = { cancels++ }) }

        onNodeWithText("Annuler").assertHeightIsAtLeast(48.dp).performClick()

        assertEquals(1, cancels)
    }
}
