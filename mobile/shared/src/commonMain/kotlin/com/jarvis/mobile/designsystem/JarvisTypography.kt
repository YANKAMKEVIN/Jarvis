package com.jarvis.mobile.designsystem

import androidx.compose.material3.Typography
import androidx.compose.runtime.Composable
import androidx.compose.runtime.Immutable
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.em
import androidx.compose.ui.unit.sp
import com.jarvis.mobile.resources.Res
import com.jarvis.mobile.resources.inter_bold
import com.jarvis.mobile.resources.inter_medium
import com.jarvis.mobile.resources.inter_regular
import com.jarvis.mobile.resources.inter_semibold
import org.jetbrains.compose.resources.Font

/** One voice, Inter (SIL OFL, licence in docs/licenses): the same on Android and iOS. */
@Immutable
data class JarvisTypography(
    val ui: Typography,
    /** The name on the pairing screen. */
    val display: TextStyle,
    /** Small spaced capitals: section and status labels. */
    val caps: TextStyle,
)

@Composable
internal fun jarvisTypography(): JarvisTypography {
    val inter = FontFamily(
        Font(Res.font.inter_regular, FontWeight.Normal),
        Font(Res.font.inter_medium, FontWeight.Medium),
        Font(Res.font.inter_semibold, FontWeight.SemiBold),
        Font(Res.font.inter_bold, FontWeight.Bold),
    )
    val base = Typography()

    fun TextStyle.inter() = copy(fontFamily = inter)
    return JarvisTypography(
        ui = Typography(
            displayLarge = base.displayLarge.inter(),
            displayMedium = base.displayMedium.inter(),
            displaySmall = base.displaySmall.inter(),
            headlineLarge = base.headlineLarge.inter(),
            headlineMedium = base.headlineMedium.inter(),
            headlineSmall = base.headlineSmall.inter(),
            titleLarge = base.titleLarge.inter(),
            titleMedium = base.titleMedium.inter(),
            titleSmall = base.titleSmall.inter(),
            bodyLarge = base.bodyLarge.inter(),
            bodyMedium = base.bodyMedium.inter(),
            bodySmall = base.bodySmall.inter(),
            labelLarge = base.labelLarge.inter(),
            labelMedium = base.labelMedium.inter(),
            labelSmall = base.labelSmall.inter(),
        ),
        display = TextStyle(
            fontFamily = inter,
            fontWeight = FontWeight.Bold,
            fontSize = 34.sp,
            lineHeight = 40.sp,
            letterSpacing = (-0.01).em,
        ),
        caps = TextStyle(
            fontFamily = inter,
            fontWeight = FontWeight.SemiBold,
            fontSize = 12.sp,
            lineHeight = 16.sp,
            letterSpacing = 0.08.em,
        ),
    )
}
