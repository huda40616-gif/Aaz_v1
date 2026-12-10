package org.agenticai.zero

import android.app.Activity
import android.os.Build
import android.view.Display
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp

/**
 * Spesifikasi layar patokan perangkat:
 * Samsung Galaxy Tab A9+ 5G (11,0 inci, TFT PLS/IPS LCD, WUXGA 1920 x 1200, 16:10, ~206 ppi, 90Hz).
 */
object ReferenceDisplaySpec {
    const val DEVICE_NAME: String = "Samsung Galaxy Tab A9+ 5G"
    const val SCREEN_SIZE_INCHES: Float = 11.0f
    const val PANEL_TYPE: String = "TFT LCD (PLS/IPS)"
    const val RESOLUTION_WIDTH_PX: Int = 1920
    const val RESOLUTION_HEIGHT_PX: Int = 1200
    const val ASPECT_RATIO: String = "16:10"
    const val APPROX_PPI: Int = 206
    const val TARGET_REFRESH_RATE_HZ: Float = 90f
}

data class DisplayModeCandidate(
    val modeId: Int,
    val physicalWidth: Int,
    val physicalHeight: Int,
    val refreshRate: Float
)

data class StudioLayoutMetrics(
    val isWide: Boolean,
    val isFullHeightTwoPane: Boolean,
    val isLandscapeShort: Boolean,
    val isShortScreen: Boolean,
    val agentsColumnWidth: Dp,
    val agentsMaxHeight: Dp,
    val paneScrollHeight: Dp,
    val horizontalGap: Dp,
    val outerPadding: Dp
) {
    companion object {
        fun fromBounds(maxWidth: Dp, maxHeight: Dp): StudioLayoutMetrics {
            val isWide = maxWidth > 820.dp
            val isLandscapeShort = maxWidth > maxHeight && maxHeight <= 540.dp
            val isShortScreen = maxHeight <= 700.dp
            val isTallTablet = maxHeight >= 960.dp
            val isFullHeightTwoPane = isWide && maxHeight >= 560.dp

            val agentsColumnWidth = when {
                maxWidth >= 1120.dp -> 324.dp
                isWide -> 290.dp
                else -> maxWidth
            }

            val agentsMaxHeight = when {
                isFullHeightTwoPane -> Dp.Unspecified
                isLandscapeShort -> 180.dp
                isShortScreen -> 240.dp
                isTallTablet -> 380.dp
                else -> 320.dp
            }

            val paneScrollHeight = when {
                isFullHeightTwoPane -> Dp.Unspecified
                isLandscapeShort -> 130.dp
                isShortScreen -> 180.dp
                isTallTablet -> 340.dp
                else -> 280.dp
            }

            return StudioLayoutMetrics(
                isWide = isWide,
                isFullHeightTwoPane = isFullHeightTwoPane,
                isLandscapeShort = isLandscapeShort,
                isShortScreen = isShortScreen,
                agentsColumnWidth = agentsColumnWidth,
                agentsMaxHeight = agentsMaxHeight,
                paneScrollHeight = paneScrollHeight,
                horizontalGap = if (maxWidth >= 1120.dp) 16.dp else 14.dp,
                outerPadding = if (maxWidth >= 1120.dp) 18.dp else 14.dp
            )
        }
    }
}

object DisplayRefreshHelper {

    fun selectBestHighRefreshMode(
        activeWidth: Int,
        activeHeight: Int,
        candidates: List<DisplayModeCandidate>,
        targetHz: Float = ReferenceDisplaySpec.TARGET_REFRESH_RATE_HZ
    ): DisplayModeCandidate? {
        if (candidates.isEmpty()) return null
        val sameResolution = candidates.filter {
            it.physicalWidth == activeWidth && it.physicalHeight == activeHeight
        }.ifEmpty { candidates }

        val nearestTarget = sameResolution
            .filter { it.refreshRate >= targetHz - 1.5f }
            .minByOrNull { kotlin.math.abs(it.refreshRate - targetHz) }

        return nearestTarget ?: sameResolution.maxByOrNull { it.refreshRate }
    }

    @Suppress("DEPRECATION")
    fun applyPreferredRefreshRate(activity: Activity) {
        runCatching {
            val display: Display? = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
                activity.display
            } else {
                activity.windowManager?.defaultDisplay
            }
            val activeMode = display?.mode ?: return@runCatching
            val supported = display.supportedModes?.map { mode ->
                DisplayModeCandidate(
                    modeId = mode.modeId,
                    physicalWidth = mode.physicalWidth,
                    physicalHeight = mode.physicalHeight,
                    refreshRate = mode.refreshRate
                )
            }.orEmpty()

            val chosen = selectBestHighRefreshMode(
                activeWidth = activeMode.physicalWidth,
                activeHeight = activeMode.physicalHeight,
                candidates = supported
            )

            val attrs = activity.window.attributes
            if (chosen != null) {
                attrs.preferredDisplayModeId = chosen.modeId
                attrs.preferredRefreshRate = chosen.refreshRate
            } else {
                attrs.preferredRefreshRate = ReferenceDisplaySpec.TARGET_REFRESH_RATE_HZ
            }
            activity.window.attributes = attrs
        }
    }
}
