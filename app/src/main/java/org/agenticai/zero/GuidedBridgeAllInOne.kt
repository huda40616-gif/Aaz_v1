package org.agenticai.zero

import androidx.activity.compose.BackHandler
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.Spring
import androidx.compose.animation.core.spring
import androidx.compose.animation.expandHorizontally
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.shrinkHorizontally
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
import androidx.compose.foundation.layout.fillMaxHeight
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
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.input.key.Key
import androidx.compose.ui.input.key.KeyEventType
import androidx.compose.ui.input.key.isShiftPressed
import androidx.compose.ui.input.key.key
import androidx.compose.ui.input.key.onPreviewKeyEvent
import androidx.compose.ui.input.key.type
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.repeatOnLifecycle
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import org.agenticai.zero.ui.theme.AazGuidedBridgeTheme
import org.agenticai.zero.ui.theme.StudioBgBlack
import org.agenticai.zero.ui.theme.StudioBlueBright
import org.agenticai.zero.ui.theme.StudioBlueGlow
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
    val context = LocalContext.current

    BackHandler(enabled = state.activeTab != StudioTab.STUDIO) {
        viewModel.selectTab(StudioTab.STUDIO)
    }

    LaunchedEffect(hasStoragePermission, lifecycleOwner) {
        lifecycleOwner.repeatOnLifecycle(Lifecycle.State.RESUMED) {
            viewModel.probeAndAutoHealNow(context = context, forceAutoHeal = false)
            var tick = 0
            while (isActive) {
                delay(GuidedBridgeConstants.IDLE_POLL_INTERVAL_MS)
                tick++
                if (!viewModel.uiState.value.isRunning) {
                    viewModel.refresh(hasStoragePermission, isAutoRefresh = true)
                }
                if (tick % 4 == 0) {
                    viewModel.probeAndAutoHealNow(context = context, forceAutoHeal = false)
                }
            }
        }
    }

    AgenticStudioScreen(
        state = state,
        onSelectTab = { viewModel.selectTab(it) },
        onSwitchMode = { viewModel.switchMode(it) },
        onOpenProviderDialog = { viewModel.openProviderDialog() },
        onDismissProviderDialog = { viewModel.dismissProviderDialog() },
        onSaveProviderConfig = { viewModel.updateProviderConfig(it) },
        onSelectGatewayTarget = { viewModel.selectGatewayTarget(it) },
        onRefresh = { viewModel.refresh(hasStoragePermission, isAutoRefresh = false) },
        onProbeAndHeal = { viewModel.probeAndAutoHealNow(context = context, forceAutoHeal = true) },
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
        onDeletePathChange = { viewModel.updateDeletePathInput(it) },
        onDeleteReasonChange = { viewModel.updateDeleteReasonInput(it) },
        onProposeDelete = { viewModel.proposeDeleteRequest() },
        onApproveDelete = { viewModel.decideDeleteRequest(it, approve = true) },
        onRejectDelete = { viewModel.decideDeleteRequest(it, approve = false) },
        onExecuteApprovedDelete = { viewModel.executeDeleteRequest(it) },
        onDecideGatewayApproval = { id, approve -> viewModel.decideGatewayApproval(id, approve) },
        modifier = modifier
    )
}

@Composable
fun AgenticStudioScreen(
    state: AgenticStudioUiState,
    onSelectTab: (StudioTab) -> Unit = {},
    onSwitchMode: (StudioMode) -> Unit,
    onOpenProviderDialog: () -> Unit,
    onDismissProviderDialog: () -> Unit,
    onSaveProviderConfig: (AiProviderConfig) -> Unit,
    onSelectGatewayTarget: (GatewayRouteTarget) -> Unit = {},
    onRefresh: () -> Unit,
    onProbeAndHeal: () -> Unit = {},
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
    onDeletePathChange: (String) -> Unit = {},
    onDeleteReasonChange: (String) -> Unit = {},
    onProposeDelete: () -> Unit = {},
    onApproveDelete: (String) -> Unit = {},
    onRejectDelete: (String) -> Unit = {},
    onExecuteApprovedDelete: (String) -> Unit = {},
    onDecideGatewayApproval: (String, Boolean) -> Unit = { _, _ -> },
    modifier: Modifier = Modifier
) {
    BoxWithConstraints(
        modifier = modifier
            .fillMaxSize()
            .background(
                Brush.verticalGradient(
                    colors = listOf(Color(0xFF0A2146), StudioBgBlack, Color(0xFF081B38))
                )
            )
            .drawBehind {
                drawCircle(
                    brush = Brush.radialGradient(
                        colors = listOf(StudioBlueGlow, Color.Transparent),
                        center = Offset(size.width * 0.25f, 0f),
                        radius = size.maxDimension * 0.65f
                    ),
                    center = Offset(size.width * 0.25f, 0f),
                    radius = size.maxDimension * 0.65f
                )
                val step = 40.dp.toPx()
                val lineStroke = 1.dp.toPx()
                var x = 0f
                while (x <= size.width) {
                    drawLine(StudioGridLine, Offset(x, 0f), Offset(x, size.height), strokeWidth = lineStroke)
                    x += step
                }
                var y = 0f
                while (y <= size.height) {
                    drawLine(StudioGridLine, Offset(0f, y), Offset(size.width, y), strokeWidth = lineStroke)
                    y += step
                }
            }
            .windowInsetsPadding(WindowInsets.safeDrawing)
            .navigationBarsPadding()
            .imePadding(),
        contentAlignment = Alignment.TopCenter
    ) {
        val metrics = StudioLayoutMetrics.fromBounds(maxWidth, maxHeight)

        if (state.showProviderDialog) {
            StudioProviderDialog(
                initialConfig = state.providerConfig,
                onDismiss = onDismissProviderDialog,
                onSave = onSaveProviderConfig
            )
        }

        Column(
            modifier = Modifier
                .widthIn(max = 1440.dp)
                .fillMaxSize()
                .padding(metrics.outerPadding),
            verticalArrangement = Arrangement.spacedBy(12.dp)
        ) {
            StudioHeaderPanel(
                state = state,
                onSwitchMode = onSwitchMode,
                onOpenProviderDialog = onOpenProviderDialog,
                onSelectTab = onSelectTab,
                onProbeAndHeal = onProbeAndHeal
            )

            when (state.activeTab) {
                StudioTab.DEPARTMENTS -> {
                    DepartmentsOverviewPanel(
                        state = state,
                        isWide = metrics.isWide,
                        onProbeAndHeal = onProbeAndHeal,
                        modifier = Modifier.weight(1f)
                    )
                }
                StudioTab.SERVICES_HEAL -> {
                    ServicesAndAutoHealPanel(
                        state = state,
                        onProbeAndHeal = onProbeAndHeal,
                        onSelectGatewayTarget = onSelectGatewayTarget,
                        modifier = Modifier.weight(1f)
                    )
                }
                StudioTab.DELETE_GATE -> {
                    DeleteApprovalGatePanel(
                        state = state,
                        onPathChange = onDeletePathChange,
                        onReasonChange = onDeleteReasonChange,
                        onProposeDelete = onProposeDelete,
                        onApprove = onApproveDelete,
                        onReject = onRejectDelete,
                        onExecuteApproved = onExecuteApprovedDelete,
                        onDecideGatewayApproval = onDecideGatewayApproval,
                        modifier = Modifier.weight(1f)
                    )
                }
                StudioTab.STUDIO -> {
                    if (metrics.isWide && metrics.isFullHeightTwoPane) {
                        Row(
                            modifier = Modifier
                                .weight(1f)
                                .fillMaxWidth(),
                            horizontalArrangement = Arrangement.spacedBy(metrics.horizontalGap),
                            verticalAlignment = Alignment.Top
                        ) {
                            StudioAgentsPanel(
                                state = state,
                                maxPanelHeight = Dp.Unspecified,
                                onToggleActive = onToggleAgentActive,
                                onNewAgentNameChange = onNewAgentNameChange,
                                onNewAgentRoleChange = onNewAgentRoleChange,
                                onAddAgent = onAddAgent,
                                onDeleteAgent = onDeleteAgent,
                                modifier = Modifier
                                    .width(metrics.agentsColumnWidth)
                                    .fillMaxHeight()
                            )
                            Column(
                                modifier = Modifier
                                    .weight(1f)
                                    .fillMaxHeight(),
                                verticalArrangement = Arrangement.spacedBy(metrics.horizontalGap)
                            ) {
                                StudioLogsPanel(
                                    state = state,
                                    maxScrollHeight = Dp.Unspecified,
                                    onRefresh = onRefresh,
                                    modifier = Modifier.weight(0.46f)
                                )
                                StudioResultPanel(
                                    state = state,
                                    maxScrollHeight = Dp.Unspecified,
                                    onCopyResult = onCopyResult,
                                    modifier = Modifier.weight(0.54f)
                                )
                            }
                        }
                    } else if (metrics.isWide) {
                        Row(
                            modifier = Modifier
                                .weight(1f)
                                .fillMaxWidth(),
                            horizontalArrangement = Arrangement.spacedBy(metrics.horizontalGap),
                            verticalAlignment = Alignment.Top
                        ) {
                            StudioAgentsPanel(
                                state = state,
                                maxPanelHeight = metrics.agentsMaxHeight,
                                onToggleActive = onToggleAgentActive,
                                onNewAgentNameChange = onNewAgentNameChange,
                                onNewAgentRoleChange = onNewAgentRoleChange,
                                onAddAgent = onAddAgent,
                                onDeleteAgent = onDeleteAgent,
                                modifier = Modifier.width(metrics.agentsColumnWidth)
                            )
                            Column(
                                modifier = Modifier
                                    .weight(1f)
                                    .verticalScroll(rememberScrollState()),
                                verticalArrangement = Arrangement.spacedBy(metrics.horizontalGap)
                            ) {
                                StudioLogsPanel(
                                    state = state,
                                    maxScrollHeight = metrics.paneScrollHeight,
                                    onRefresh = onRefresh
                                )
                                StudioResultPanel(
                                    state = state,
                                    maxScrollHeight = metrics.paneScrollHeight,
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
                                maxPanelHeight = metrics.agentsMaxHeight,
                                onToggleActive = onToggleAgentActive,
                                onNewAgentNameChange = onNewAgentNameChange,
                                onNewAgentRoleChange = onNewAgentRoleChange,
                                onAddAgent = onAddAgent,
                                onDeleteAgent = onDeleteAgent,
                                modifier = Modifier.fillMaxWidth()
                            )
                            StudioLogsPanel(
                                state = state,
                                maxScrollHeight = metrics.paneScrollHeight,
                                onRefresh = onRefresh
                            )
                            StudioResultPanel(
                                state = state,
                                maxScrollHeight = metrics.paneScrollHeight,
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
            .clip(RoundedCornerShape(22.dp))
            .background(StudioPanelBg)
            .border(1.dp, StudioPanelBorder, RoundedCornerShape(22.dp))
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
                .clip(RoundedCornerShape(16.dp))
                .background(StudioPanelElevated)
                .border(1.dp, StudioPanelBorder, RoundedCornerShape(16.dp))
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
            AnimatedVisibility(
                visible = isRunning,
                enter = fadeIn(spring(stiffness = Spring.StiffnessMediumLow)) +
                    expandHorizontally(spring(stiffness = Spring.StiffnessMediumLow)),
                exit = fadeOut(spring(stiffness = Spring.StiffnessMediumLow)) +
                    shrinkHorizontally(spring(stiffness = Spring.StiffnessMediumLow))
            ) {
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

@Preview(
    name = "Galaxy Tab A9+ 5G Landscape (11.0\" WUXGA 1920x1200 16:10)",
    widthDp = 1280,
    heightDp = 800,
    showBackground = true,
    backgroundColor = 0xFF000000
)
@Composable
private fun PreviewTabA9PlusLandscape() {
    AazGuidedBridgeTheme {
        AgenticStudioScreen(
            state = AgenticStudioUiState(
                hasStoragePermission = true,
                headerStatusText = "Siap",
                totalElapsedMs = 4200L,
                logs = listOf(
                    TimelineLogEntry("1", "12:00:01", "perencana", "Menyusun rencana maksimal 5 langkah...", false),
                    TimelineLogEntry("2", "12:00:04", "penulis", "Langkah 2/3 selesai (2.1 dtk).", false)
                ),
                resultText = "Ringkasan hasil siap ditampilkan pada layar tablet WUXGA 11,0 inci."
            ),
            onSwitchMode = {},
            onOpenProviderDialog = {},
            onDismissProviderDialog = {},
            onSaveProviderConfig = {},
            onRefresh = {},
            onToggleAgentActive = {},
            onNewAgentNameChange = {},
            onNewAgentRoleChange = {},
            onAddAgent = {},
            onDeleteAgent = {},
            onCopyResult = {},
            onGoalChange = {},
            onRun = {},
            onStop = {},
            onClear = {}
        )
    }
}

@Preview(
    name = "Galaxy Tab A9+ 5G Portrait (11.0\" WUXGA 1200x1920 10:16)",
    widthDp = 800,
    heightDp = 1280,
    showBackground = true,
    backgroundColor = 0xFF000000
)
@Composable
private fun PreviewTabA9PlusPortrait() {
    AazGuidedBridgeTheme {
        AgenticStudioScreen(
            state = AgenticStudioUiState(hasStoragePermission = true),
            onSwitchMode = {},
            onOpenProviderDialog = {},
            onDismissProviderDialog = {},
            onSaveProviderConfig = {},
            onRefresh = {},
            onToggleAgentActive = {},
            onNewAgentNameChange = {},
            onNewAgentRoleChange = {},
            onAddAgent = {},
            onDeleteAgent = {},
            onCopyResult = {},
            onGoalChange = {},
            onRun = {},
            onStop = {},
            onClear = {}
        )
    }
}
