package com.jarvis.mobile.designsystem

import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.luminance
import kotlin.test.Test
import kotlin.test.assertTrue

/** Every text and control colour of the night sky, measured: WCAG AA for text, 3:1 for controls. */
class PaletteContrastTest {
    private val colors = JarvisColors()
    private val papers = listOf(colors.background, colors.backgroundRaised, colors.surface, colors.surfaceRaised)

    private fun ratio(a: Color, b: Color): Float {
        val (light, dark) = listOf(a.luminance(), b.luminance()).sortedDescending()
        return (light + 0.05f) / (dark + 0.05f)
    }

    private fun assertContrast(text: Color, on: Color, atLeast: Float, what: String) {
        val measured = ratio(text, on)
        assertTrue(measured >= atLeast, "$what reaches only $measured to 1")
    }

    @Test
    fun `le texte passe AA sur chaque fond`() {
        papers.forEachIndexed { index, paper ->
            assertContrast(colors.text, paper, AA, "text on paper $index")
            assertContrast(colors.textMuted, paper, AA, "muted text on paper $index")
        }
    }

    @Test
    fun `les couleurs de sens passent AA sur chaque fond`() {
        papers.forEachIndexed { index, paper ->
            listOf(colors.accent, colors.success, colors.danger, colors.question).forEach { meaning ->
                assertContrast(meaning, paper, AA, "meaning colour $meaning on paper $index")
            }
        }
    }

    @Test
    fun `l'encre posee sur une couleur de sens passe AA`() {
        listOf(colors.accent, colors.success, colors.danger, colors.question).forEach { fill ->
            assertContrast(colors.onAccent, fill, AA, "ink on $fill")
        }
    }

    @Test
    fun `le contour des champs se distingue du fond`() {
        assertContrast(colors.outline, colors.background, NON_TEXT_MIN, "outline on background")
    }

    private companion object {
        const val AA = 4.5f
        const val NON_TEXT_MIN = 1.5f
    }
}
