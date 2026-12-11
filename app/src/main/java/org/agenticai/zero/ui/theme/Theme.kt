package org.agenticai.zero.ui.theme

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable

private val StudioDarkColorScheme = darkColorScheme(
    primary = StudioBlueMain,
    onPrimary = StudioTextPrimary,
    primaryContainer = StudioPanelElevated,
    onPrimaryContainer = StudioBlueBright,
    secondary = StudioBlueBright,
    onSecondary = StudioBgBlack,
    secondaryContainer = StudioPanelElevated,
    onSecondaryContainer = StudioTextPrimary,
    tertiary = StudioYellowAccent,
    onTertiary = StudioBgBlack,
    error = StudioDangerSoft,
    onError = StudioBgBlack,
    errorContainer = StudioDangerBg,
    onErrorContainer = StudioDangerSoft,
    background = StudioBgBlack,
    onBackground = StudioTextPrimary,
    surface = StudioPanelBg,
    onSurface = StudioTextPrimary,
    surfaceVariant = StudioPanelElevated,
    onSurfaceVariant = StudioTextSecondary,
    outline = StudioPanelBorder
)

@Composable
fun AazGuidedBridgeTheme(
    content: @Composable () -> Unit
) {
    MaterialTheme(
        colorScheme = StudioDarkColorScheme,
        typography = BridgeTypography,
        content = content
    )
}
