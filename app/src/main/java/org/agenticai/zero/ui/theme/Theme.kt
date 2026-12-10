package org.agenticai.zero.ui.theme

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

private val BridgeDarkColorScheme = darkColorScheme(
    primary = BridgeCyan,
    onPrimary = Color(0xFF042233),
    primaryContainer = BridgeCyanContainerDark,
    onPrimaryContainer = Color(0xFFBAE6FD),
    secondary = BridgeEmerald,
    onSecondary = Color(0xFF03291E),
    secondaryContainer = BridgeEmeraldContainerDark,
    onSecondaryContainer = Color(0xFFA7F3D0),
    tertiary = BridgeAmber,
    onTertiary = Color(0xFF2D1B02),
    tertiaryContainer = BridgeAmberContainerDark,
    onTertiaryContainer = Color(0xFFFDE68A),
    error = BridgeRose,
    onError = Color(0xFF310A0E),
    errorContainer = BridgeRoseContainerDark,
    onErrorContainer = Color(0xFFFECACA),
    background = BridgeCanvasDark,
    onBackground = BridgeTextPrimaryDark,
    surface = BridgeSurfaceDark,
    onSurface = BridgeTextPrimaryDark,
    surfaceVariant = BridgeSurfaceVariantDark,
    onSurfaceVariant = BridgeTextSecondaryDark,
    outline = BridgeOutlineDark
)

private val BridgeLightColorScheme = lightColorScheme(
    primary = BridgeCyanLight,
    onPrimary = Color.White,
    primaryContainer = BridgeCyanContainerLight,
    onPrimaryContainer = Color(0xFF0C4A6E),
    secondary = BridgeEmeraldLight,
    onSecondary = Color.White,
    secondaryContainer = BridgeEmeraldContainerLight,
    onSecondaryContainer = Color(0xFF064E3B),
    tertiary = BridgeAmberLight,
    onTertiary = Color.White,
    tertiaryContainer = BridgeAmberContainerLight,
    onTertiaryContainer = Color(0xFF78350F),
    error = BridgeRoseLight,
    onError = Color.White,
    errorContainer = BridgeRoseContainerLight,
    onErrorContainer = Color(0xFF7F1D1D),
    background = BridgeCanvasLight,
    onBackground = BridgeTextPrimaryLight,
    surface = BridgeSurfaceLight,
    onSurface = BridgeTextPrimaryLight,
    surfaceVariant = BridgeSurfaceVariantLight,
    onSurfaceVariant = BridgeTextSecondaryLight,
    outline = BridgeOutlineLight
)

@Composable
fun AazGuidedBridgeTheme(
    darkTheme: Boolean = isSystemInDarkTheme(),
    content: @Composable () -> Unit
) {
    val colorScheme = if (darkTheme) BridgeDarkColorScheme else BridgeLightColorScheme
    MaterialTheme(
        colorScheme = colorScheme,
        typography = BridgeTypography,
        content = content
    )
}
