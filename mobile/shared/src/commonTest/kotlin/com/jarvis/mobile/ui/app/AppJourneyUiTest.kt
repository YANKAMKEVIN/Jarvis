package com.jarvis.mobile.ui.app

import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.ui.test.ComposeUiTest
import androidx.compose.ui.test.ExperimentalTestApi
import androidx.compose.ui.test.hasContentDescription
import androidx.compose.ui.test.hasSetTextAction
import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.isEnabled
import androidx.compose.ui.test.onNodeWithContentDescription
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollTo
import androidx.compose.ui.test.performTextInput
import androidx.compose.ui.test.runComposeUiTest
import androidx.lifecycle.ViewModelStore
import androidx.lifecycle.ViewModelStoreOwner
import androidx.lifecycle.viewmodel.compose.LocalViewModelStoreOwner
import com.jarvis.mobile.di.appModule
import com.jarvis.mobile.domain.repository.ConversationRepository
import com.jarvis.mobile.domain.repository.PairingRepository
import com.jarvis.mobile.fakes.FakePairingRepository
import com.jarvis.mobile.fakes.GATEWAY
import com.jarvis.mobile.platform.IncomingLinks
import com.jarvis.mobile.presentation.pairing.DeviceNameProvider
import com.jarvis.mobile.ui.awaitNode
import com.jarvis.mobile.ui.awaitSingleNode
import org.koin.core.context.startKoin
import org.koin.core.context.stopKoin
import org.koin.dsl.module
import org.koin.mp.KoinPlatform
import kotlin.test.AfterTest
import kotlin.test.BeforeTest
import kotlin.test.Test
import kotlin.test.assertEquals

/**
 * The owner's whole first evening with the app, through the real ViewModels and use cases: pair with
 * the Mac, ask for a message to be sent, read exactly what will leave, agree, then unpair. Only the
 * two repositories are fakes; the gateway itself is covered by the contract test of :core:gateway.
 */
@OptIn(ExperimentalTestApi::class)
class AppJourneyUiTest {
    private val pairing = FakePairingRepository()
    private val conversation = ScriptedConversationRepository()
    private val link = "jarvis://pair?v=1&hosts=home&port=8765&fp=${"ab".repeat(32)}&code=abc&name=Mac"

    @BeforeTest
    fun startDi() {
        startKoin {
            modules(
                appModule,
                module {
                    single<PairingRepository> { pairing }
                    single<ConversationRepository> { conversation }
                    single<DeviceNameProvider> { DeviceNameProvider { "Galaxy S24" } }
                },
            )
        }
    }

    @AfterTest
    fun stopDi() = stopKoin()

    private fun ComposeUiTest.launchApp() {
        // A host screen always owns the ViewModels; the bare test scene has no such owner.
        val owner = object : ViewModelStoreOwner {
            override val viewModelStore = ViewModelStore()
        }
        setContent { CompositionLocalProvider(LocalViewModelStoreOwner provides owner) { JarvisApp() } }
    }

    @Test
    fun `relie le Mac puis fait confirmer un message puis delie le telephone`() = runComposeUiTest {
        launchApp()

        // Pairing: the link under the QR code is pasted, the phone introduces itself by its name.
        awaitNode(hasText("Relie ce téléphone au Jarvis de ton Mac."))
        awaitSingleNode(hasSetTextAction())
        onNode(hasSetTextAction()).performTextInput(link)
        onNodeWithText("Relier").performScrollTo().performClick()
        awaitNode(hasText("Que puis-je faire sur ton Mac ?"))
        assertEquals("Galaxy S24", pairing.pairCalls.single().second)
        awaitNode(hasText("Mac de Kevin"))
        awaitNode(hasText("En ligne"))

        // A request that sends something outside: nothing leaves before the owner has read it and agreed.
        awaitSingleNode(hasSetTextAction())
        onNode(hasSetTextAction()).performTextInput("Préviens Paul que j’arrive")
        awaitNode(hasContentDescription("Envoyer") and isEnabled())
        onNodeWithContentDescription("Envoyer").performClick()
        awaitNode(hasText("Je peux envoyer ?"))
        awaitNode(hasText("WhatsApp"))
        awaitNode(hasText("J’arrive."))
        onNodeWithText("Confirmer").performClick()
        awaitNode(hasText("Message envoyé à Paul."))
        awaitNode(hasText("FAIT"))

        // Unpairing forgets the Mac and its conversation: back to the pairing screen.
        onNodeWithContentDescription("Options").performClick()
        onNodeWithText("Délier ce téléphone").performClick()
        onNodeWithText("Délier").performClick()
        awaitNode(hasText("Relie ce téléphone au Jarvis de ton Mac."))
        assertEquals(1, pairing.unpaired)
        assertEquals(emptyList(), conversation.exchanges.value)
    }

    @Test
    fun `ouvre directement la conversation d'un telephone deja relie`() = runComposeUiTest {
        pairing.stored = GATEWAY
        launchApp()

        awaitNode(hasText("Que puis-je faire sur ton Mac ?"))
        awaitNode(hasText("Mac de Kevin"))
    }

    @Test
    fun `relie le Mac des que le systeme ouvre l'app avec le lien du QR code`() = runComposeUiTest {
        KoinPlatform.getKoin().get<IncomingLinks>().offer(link)
        launchApp()

        awaitNode(hasText("Que puis-je faire sur ton Mac ?"))
        assertEquals("abc", pairing.pairCalls.single().first.code)
    }
}
