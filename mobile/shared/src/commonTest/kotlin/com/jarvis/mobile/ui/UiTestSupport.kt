package com.jarvis.mobile.ui

import androidx.compose.runtime.Composable
import androidx.compose.ui.test.ComposeUiTest
import androidx.compose.ui.test.ExperimentalTestApi
import androidx.compose.ui.test.SemanticsMatcher
import com.jarvis.mobile.designsystem.JarvisTheme
import com.jarvis.mobile.designsystem.components.JarvisBackground

/** A stateless screen on its real theme and background. */
@OptIn(ExperimentalTestApi::class)
internal fun ComposeUiTest.setScreen(content: @Composable () -> Unit) {
    setContent { JarvisTheme { JarvisBackground { content() } } }
}

/** ViewModels answer on the main dispatcher, outside the test clock: wait for the screen to show it. */
@OptIn(ExperimentalTestApi::class)
internal fun ComposeUiTest.awaitNode(matcher: SemanticsMatcher) {
    waitUntil(timeoutMillis = 10_000) { onAllNodes(matcher).fetchSemanticsNodes().isNotEmpty() }
}

/** While one screen fades into the next both are on stage: wait until [matcher] names a single node. */
@OptIn(ExperimentalTestApi::class)
internal fun ComposeUiTest.awaitSingleNode(matcher: SemanticsMatcher) {
    waitUntil(timeoutMillis = 10_000) { onAllNodes(matcher).fetchSemanticsNodes().size == 1 }
}
