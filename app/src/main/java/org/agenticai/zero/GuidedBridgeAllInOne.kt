package org.agenticai.zero

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.material3.minimumInteractiveComponentSize
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.input.key.Key
import androidx.compose.ui.input.key.KeyEventType
import androidx.compose.ui.input.key.isShiftPressed
import androidx.compose.ui.input.key.key
import androidx.compose.ui.input.key.onPreviewKeyEvent
import androidx.compose.ui.input.key.type
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.repeatOnLifecycle
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import org.agenticai.zero.ui.theme.StudioBgBlack
import org.agenticai.zero.ui.theme.StudioBlueBright
import org.agenticai.zero.ui.theme.StudioBlueMain
import org.agenticai.zero.ui.theme.StudioDangerBg
import org.agenticai.zero.ui.theme.StudioDangerBorder
import org.agenticai.zero.ui.theme.StudioDangerSoft
import org.agenticai.zero.ui.theme.StudioGridLine
import org.agenticai.zero.ui.theme.StudioPanelBg
import org.agenticai.zero.ui.theme.StudioPanelBorder
import org.agenticai.zero.ui.theme.StudioPanelBorderStrong
import org.agenticai.zero.ui.theme.StudioPanelElevated
import org.agenticai.zero.ui.theme.StudioTextPrimary
import org.agenticai.zero.ui.theme.StudioTextSecondary

@Composable
fun GuidedBridgeAllInOne(
    viewModel: GuidedBridgeViewModel,
    hasStoragePermission: Boolean,
    onRequestStoragePermission: () -> Unit,
    onOpenPermissionSettings: () -> Unit = onRequestStoragePermission,
    modifier: Modifier = Modifier
) {
    val state by viewModel.uiState.collectAsStateWithLifecycle()
    val lifecycleOwner = LocalLifecycleOwner.current

    LaunchedEffect(hasStoragePermission, lifecycleOwner) {
        lifecycleOwner.repeatOnLifecycle(Lifecycle.State.RESUMED) {
            while (isActive) {
                delay(GuidedBridgeConstants.IDLE_POLL_INTERVAL_MS)
                if (!viewModel.uiState.value.isRunning) {
                    viewModel.refresh(hasStoragePermission, isAutoRefresh = true)
                }
            }
        }
    }

    AgenticStudioScreen(
        state = state,
        hasStoragePermission = hasStoragePermission,
        onOpenPermissionSettings = onOpenPermissionSettings,
        onSwitchMode = { viewModel.switchMode(it) },
        onRefresh = { viewModel.refresh(hasStoragePermission, isAutoRefresh = false) },
        onToggleAgentActive = { viewModel.toggleAgentActive(it) },
        onNewAgentNameChange = { viewModel.updateNewAgentName(it) },
        onNewAgentRoleChange = { viewModel.updateNewAgentRole(it) },
        onAddAgent = { viewModel.addCustomAgent() },
        onDeleteAgent = { viewModel.deleteCustomAgent(it) },
        onCopyResult = { viewModel.notifyResultCopied(it) },
        onGoalChange = { viewModel.updateGoalInput(it) },
        onRun = { viewModel.runGoal(hasStoragePermission) },
        onStop = { viewModel.stopExecution(hasStoragePermission) },
        onClear = { viewModel.clearAll() },
        modifier = modifier
    )
}

@Composable
fun AgenticStudioScreen(
    state: AgenticStudioUiState,
    hasStoragePermission: Boolean,
    onOpenPermissionSettings: () -> Unit,
    onSwitchMode: (StudioMode) -> Unit,
    onRefresh: () -> Unit,
    onToggleAgentActive: (String) -> Unit,
    onNewAgentNameChange: (String) -> Unit,
    onNewAgentRoleChange: (String) -> Unit,
    onAddAgent: () -> Unit,
    onDeleteAgent: (String) -> Unit,
    onCopyResult: (Boolean) -> Unit,
    onGoalChange: (String) -> Unit,
    onRun: () -> Unit,
    onStop: () -> Unit,
    onClear: () -> Unit,
    modifier: Modifier = Modifier
) {
    BoxWithConstraints(
        modifier = modifier
            .fillMaxSize()
            .background(StudioBgBlack)
            .drawBehind {
                val step = 40.dp.toPx()
                var x = 0f
                while (x <= size.width) {
                    drawLine(StudioGridLine, Offset(x, 0f), Offset(x, size.height), strokeWidth = 1f)
                    x += step
                }
                var y = 0f
                while (y <= size.height) {
                    drawLine(StudioGridLine, Offset(0f, y), Offset(size.width, y), strokeWidth = 1f)
                    y += step
                }
            }
            .windowInsetsPadding(WindowInsets.safeDrawing)
            .navigationBarsPadding()
            .imePadding()
            .padding(14.dp),
        contentAlignment = Alignment.TopCenter
    ) {
        val isWide = maxWidth > 820.dp
        val isLandscapeShort = maxWidth > maxHeight && maxHeight <= 540.dp
        val isShortScreen = maxHeight <= 700.dp

        val agentsMaxHeight = when {
            isLandscapeShort -> 180.dp
            isShortScreen -> 240.dp
            isWide -> 540.dp
            else -> 320.dp
        }
        val paneScrollHeight = when {
            isLandscapeShort -> 130.dp
            isShortScreen -> 180.dp
            else -> 280.dp
        }

        Column(
            modifier = Modifier
                .widthIn(max = 1320.dp)
                .fillMaxSize(),
            verticalArrangement = Arrangement.spacedBy(12.dp)
        ) {
            StudioHeaderPanel(
                state = state,
                onSwitchMode = onSwitchMode
            )

            if (!hasStoragePermission) {
                StudioPermissionBanner(
                    bridgeDirPath = state.bridgeDirPath,
                    onOpenSettings = onOpenPermissionSettings
                )
            }

            if (isWide) {
                Row(
                    modifier = Modifier
                        .weight(1f)
                        .fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(14.dp),
                    verticalAlignment = Alignment.Top
                ) {
                    StudioAgentsPanel(
                        state = state,
                        maxPanelHeight = agentsMaxHeight,
                        onToggleActive = onToggleAgentActive,
                        onNewAgentNameChange = onNewAgentNameChange,
                        onNewAgentRoleChange = onNewAgentRoleChange,
                        onAddAgent = onAddAgent,
                        onDeleteAgent = onDeleteAgent,
                        modifier = Modifier.width(290.dp)
                    )
                    Column(
                        modifier = Modifier
                            .weight(1f)
                            .verticalScroll(rememberScrollState()),
                        verticalArrangement = Arrangement.spacedBy(14.dp)
                    ) {
                        StudioLogsPanel(
                            state = state,
                            maxScrollHeight = paneScrollHeight,
                            onRefresh = onRefresh
                        )
                        StudioResultPanel(
                            state = state,
                            maxScrollHeight = paneScrollHeight,
                            onCopyResult = onCopyResult
                        )
                    }
                }
            } else {
                Column(
                    modifier = Modifier
                        .weight(1f)
                        .fillMaxWidth()
                        .verticalScroll(rememberScrollState()),
                    verticalArrangement = Arrangement.spacedBy(12.dp)
                ) {
                    StudioAgentsPanel(
                        state = state,
                        maxPanelHeight = agentsMaxHeight,
                        onToggleActive = onToggleAgentActive,
                        onNewAgentNameChange = onNewAgentNameChange,
                        onNewAgentRoleChange = onNewAgentRoleChange,
                        onAddAgent = onAddAgent,
                        onDeleteAgent = onDeleteAgent,
                        modifier = Modifier.fillMaxWidth()
                    )
                    StudioLogsPanel(
                        state = state,
                        maxScrollHeight = paneScrollHeight,
                        onRefresh = onRefresh
                    )
                    StudioResultPanel(
                        state = state,
                        maxScrollHeight = paneScrollHeight,
                        onCopyResult = onCopyResult
                    )
                }
            }

            StudioGoalBar(
                goalInput = state.goalInput,
                isRunning = state.isRunning,
                onGoalChange = onGoalChange,
                onRun = onRun,
                onStop = onStop,
                onClear = onClear
            )
        }
    }
}

@Composable
private fun StudioGoalBar(
    goalInput: String,
    isRunning: Boolean,
    onGoalChange: (String) -> Unit,
    onRun: () -> Unit,
    onStop: () -> Unit,
    onClear: () -> Unit
) {
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(16.dp))
            .background(StudioPanelBg)
            .border(1.dp, StudioPanelBorder, RoundedCornerShape(16.dp))
            .padding(14.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp)
    ) {
        Text(
            text = stringResource(R.string.section_goal),
            color = StudioTextPrimary,
            fontSize = 15.sp,
            fontWeight = FontWeight.SemiBold
        )

        BasicTextField(
            value = goalInput,
            onValueChange = onGoalChange,
            enabled = !isRunning,
            textStyle = TextStyle(
                color = StudioTextPrimary,
                fontSize = 14.sp,
                fontWeight = FontWeight.Normal,
                lineHeight = 20.sp
            ),
            cursorBrush = SolidColor(StudioBlueBright),
            keyboardOptions = KeyboardOptions(imeAction = ImeAction.Send),
            keyboardActions = KeyboardActions(onSend = { if (!isRunning) onRun() }),
            modifier = Modifier
                .fillMaxWidth()
                .heightIn(min = 68.dp, max = 140.dp)
                .clip(RoundedCornerShape(10.dp))
                .background(StudioPanelElevated)
                .border(1.dp, StudioPanelBorder, RoundedCornerShape(10.dp))
                .padding(horizontal = 12.dp, vertical = 10.dp)
                .onPreviewKeyEvent { keyEvent ->
                    if (keyEvent.type == KeyEventType.KeyDown && keyEvent.key == Key.Enter) {
                        if (keyEvent.isShiftPressed) {
                            onGoalChange("$goalInput\n")
                        } else if (!isRunning) {
                            onRun()
                        }
                        true
                    } else {
                        false
                    }
                }
                .testTag("goal_input_field"),
            decorationBox = { inner ->
                Box(contentAlignment = Alignment.TopStart) {
                    if (goalInput.isEmpty()) {
                        Text(
                            text = stringResource(R.string.hint_goal),
                            color = StudioTextSecondary,
                            fontSize = 14.sp,
                            fontWeight = FontWeight.Normal
                        )
                    }
                    inner()
                }
            }
        )

        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(10.dp, Alignment.End),
            verticalAlignment = Alignment.CenterVertically
        ) {
            if (isRunning) {
                OutlinedButton(
                    onClick = onStop,
                    modifier = Modifier
                        .minimumInteractiveComponentSize()
                        .testTag("stop_run_button"),
                    shape = RoundedCornerShape(10.dp),
                    border = BorderStroke(1.dp, StudioDangerBorder),
                    colors = ButtonDefaults.outlinedButtonColors(
                        containerColor = StudioDangerBg,
                        contentColor = StudioDangerSoft
                    ),
                    contentPadding = PaddingValues(horizontal = 14.dp, vertical = 8.dp)
                ) {
                    Text(
                        text = stringResource(R.string.action_stop),
                        fontSize = 13.sp,
                        fontWeight = FontWeight.Medium
                    )
                }
            }

            OutlinedButton(
                onClick = onClear,
                enabled = !isRunning,
                modifier = Modifier
                    .minimumInteractiveComponentSize()
                    .testTag("clear_all_button"),
                shape = RoundedCornerShape(10.dp),
                border = BorderStroke(1.dp, if (isRunning) StudioPanelBorder else StudioPanelBorderStrong),
                colors = ButtonDefaults.outlinedButtonColors(
                    contentColor = StudioBlueBright,
                    disabledContentColor = StudioTextSecondary
                ),
                contentPadding = PaddingValues(horizontal = 14.dp, vertical = 8.dp)
            ) {
                Text(
                    text = stringResource(R.string.action_clear),
                    fontSize = 13.sp,
                    fontWeight = FontWeight.Medium
                )
            }

            Button(
                onClick = onRun,
                enabled = !isRunning,
                modifier = Modifier
                    .minimumInteractiveComponentSize()
                    .testTag("run_goal_button"),
                shape = RoundedCornerShape(10.dp),
                colors = ButtonDefaults.buttonColors(
                    containerColor = StudioBlueMain,
                    contentColor = StudioTextPrimary,
                    disabledContainerColor = StudioBlueMain.copy(alpha = 0.38f),
                    disabledContentColor = StudioTextPrimary.copy(alpha = 0.58f)
                ),
                contentPadding = PaddingValues(horizontal = 16.dp, vertical = 8.dp)
            ) {
                Text(
                    text = if (isRunning) {
                        stringResource(R.string.action_running)
                    } else {
                        stringResource(R.string.action_run)
                    },
                    fontSize = 13.sp,
                    fontWeight = FontWeight.SemiBold
                )
            }
        }
    }
}
