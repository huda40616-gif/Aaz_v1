package org.agenticai.zero

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.animateColorAsState
import androidx.compose.animation.core.Spring
import androidx.compose.animation.core.spring
import androidx.compose.animation.expandVertically
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.shrinkVertically
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Checkbox
import androidx.compose.material3.CheckboxDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.material3.minimumInteractiveComponentSize
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.window.Dialog
import org.agenticai.zero.ui.theme.JetBrainsMonoFontFamily
import org.agenticai.zero.ui.theme.StudioBlueBright
import org.agenticai.zero.ui.theme.StudioBlueGlow
import org.agenticai.zero.ui.theme.StudioBlueMain
import org.agenticai.zero.ui.theme.StudioDangerBg
import org.agenticai.zero.ui.theme.StudioDangerBorder
import org.agenticai.zero.ui.theme.StudioDangerSoft
import org.agenticai.zero.ui.theme.StudioPanelBg
import org.agenticai.zero.ui.theme.StudioPanelBorder
import org.agenticai.zero.ui.theme.StudioPanelBorderStrong
import org.agenticai.zero.ui.theme.StudioPanelElevated
import org.agenticai.zero.ui.theme.StudioTextPrimary
import org.agenticai.zero.ui.theme.StudioTextSecondary
import org.agenticai.zero.ui.theme.StudioYellowAccent
import org.agenticai.zero.ui.theme.StudioYellowGlow

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun StudioHeaderPanel(
    state: AgenticStudioUiState,
    onSwitchMode: (StudioMode) -> Unit,
    onOpenProviderDialog: () -> Unit = {},
    onSelectTab: (StudioTab) -> Unit = {},
    onProbeAndHeal: () -> Unit = {}
) {
    val statusTextColor = when (state.headerBadgeKind) {
        HeaderBadgeKind.RUNNING -> StudioTextPrimary
        HeaderBadgeKind.ERROR, HeaderBadgeKind.ABORTED -> StudioDangerSoft
        else -> StudioBlueBright
    }
    val statusBg = when (state.headerBadgeKind) {
        HeaderBadgeKind.RUNNING -> StudioBlueMain.copy(alpha = 0.26f)
        HeaderBadgeKind.ERROR, HeaderBadgeKind.ABORTED -> StudioDangerBg
        else -> StudioBlueMain.copy(alpha = 0.12f)
    }
    val statusBorder = when (state.headerBadgeKind) {
        HeaderBadgeKind.RUNNING -> StudioBlueBright
        HeaderBadgeKind.ERROR, HeaderBadgeKind.ABORTED -> StudioDangerBorder
        else -> StudioBlueBright.copy(alpha = 0.28f)
    }

    Column(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(22.dp))
            .background(StudioPanelBg)
            .border(1.dp, StudioPanelBorder, RoundedCornerShape(22.dp))
            .padding(horizontal = 16.dp, vertical = 12.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp)
    ) {
        FlowRow(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalArrangement = Arrangement.spacedBy(10.dp)
        ) {
            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(10.dp)
            ) {
                Canvas(modifier = Modifier.size(18.dp)) {
                    drawCircle(
                        brush = Brush.radialGradient(
                            colors = listOf(StudioYellowAccent, StudioYellowGlow, Color.Transparent)
                        ),
                        radius = size.minDimension / 2f
                    )
                    drawCircle(color = StudioYellowAccent, radius = 5.dp.toPx())
                }
                Text(
                    text = stringResource(R.string.app_name),
                    color = StudioTextPrimary,
                    fontSize = 18.sp,
                    fontWeight = FontWeight.SemiBold
                )
                Box(
                    modifier = Modifier
                        .clip(RoundedCornerShape(999.dp))
                        .background(statusBg)
                        .border(1.dp, statusBorder, RoundedCornerShape(999.dp))
                        .padding(horizontal = 10.dp, vertical = 3.dp)
                ) {
                    Text(
                        text = state.headerStatusText,
                        color = statusTextColor,
                        fontSize = 12.sp,
                        fontWeight = FontWeight.Medium,
                        modifier = Modifier.testTag("header_status_pill")
                    )
                }
            }

            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                OutlinedButton(
                    onClick = onOpenProviderDialog,
                    enabled = !state.isRunning,
                    modifier = Modifier
                        .minimumInteractiveComponentSize()
                        .testTag("open_provider_dialog_button"),
                    shape = RoundedCornerShape(10.dp),
                    border = BorderStroke(1.dp, StudioPanelBorder),
                    colors = ButtonDefaults.outlinedButtonColors(
                        contentColor = StudioBlueBright,
                        disabledContentColor = StudioTextSecondary
                    ),
                    contentPadding = PaddingValues(horizontal = 10.dp, vertical = 6.dp)
                ) {
                    Text(
                        text = stringResource(R.string.action_provider_settings),
                        fontSize = 12.sp,
                        fontWeight = FontWeight.Medium
                    )
                }

                Row(
                    modifier = Modifier
                        .clip(RoundedCornerShape(12.dp))
                        .background(StudioPanelElevated)
                        .border(1.dp, StudioPanelBorder, RoundedCornerShape(12.dp))
                        .padding(3.dp),
                    horizontalArrangement = Arrangement.spacedBy(4.dp)
                ) {
                    StudioMode.entries.forEach { targetMode ->
                        val selected = state.mode == targetMode
                        Box(
                            modifier = Modifier
                                .minimumInteractiveComponentSize()
                                .clip(RoundedCornerShape(9.dp))
                                .background(if (selected) StudioBlueMain else Color.Transparent)
                                .clickable { onSwitchMode(targetMode) }
                                .padding(horizontal = 12.dp, vertical = 7.dp)
                                .testTag("mode_${targetMode.wireValue}_button"),
                            contentAlignment = Alignment.Center
                        ) {
                            Text(
                                text = targetMode.label,
                                color = if (selected) StudioTextPrimary else StudioTextSecondary,
                                fontSize = 13.sp,
                                fontWeight = if (selected) FontWeight.SemiBold else FontWeight.Medium
                            )
                        }
                    }
                }
            }
        }

        Row(
            modifier = Modifier
                .fillMaxWidth()
                .horizontalScroll(rememberScrollState()),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            StudioTab.entries.forEach { tab ->
                val selected = state.activeTab == tab
                val label = if (tab == StudioTab.DELETE_GATE && state.pendingDeleteCount > 0) {
                    "${tab.title} (${state.pendingDeleteCount})"
                } else {
                    tab.title
                }
                Box(
                    modifier = Modifier
                        .minimumInteractiveComponentSize()
                        .clip(RoundedCornerShape(10.dp))
                        .background(if (selected) StudioBlueMain else StudioPanelElevated)
                        .border(
                            1.dp,
                            when {
                                selected -> StudioBlueBright
                                tab == StudioTab.DELETE_GATE && state.pendingDeleteCount > 0 -> StudioDangerBorder
                                else -> StudioPanelBorder
                            },
                            RoundedCornerShape(10.dp)
                        )
                        .clickable { onSelectTab(tab) }
                        .padding(horizontal = 12.dp, vertical = 7.dp)
                        .testTag("nav_tab_${tab.name}"),
                    contentAlignment = Alignment.Center
                ) {
                    Text(
                        text = label,
                        color = when {
                            selected -> StudioTextPrimary
                            tab == StudioTab.DELETE_GATE && state.pendingDeleteCount > 0 -> StudioDangerSoft
                            else -> StudioTextSecondary
                        },
                        fontSize = 12.sp,
                        fontWeight = if (selected) FontWeight.SemiBold else FontWeight.Medium
                    )
                }
            }
            HealthChip(
                state = state.serviceState,
                onClick = onProbeAndHeal
            )
        }

        val feedback = state.headerFeedback
        if (!feedback.isNullOrBlank()) {
            Text(
                text = Endpoint.redact(feedback, state.providerConfig.apiKey),
                color = if (state.headerFeedbackIsError) StudioDangerSoft else StudioBlueBright,
                fontSize = 12.sp,
                fontWeight = FontWeight.Medium,
                modifier = Modifier.testTag("header_feedback_text")
            )
        }
    }
}

@Composable
fun HealthChip(
    state: ServiceState,
    onClick: () -> Unit = {}
) {
    val (dotColor, bgColor, borderColor, textColor) = when (state) {
        ServiceState.ONLINE -> listOf(
            Color(0xFF4CAF50),
            StudioBlueMain.copy(alpha = 0.14f),
            StudioPanelBorderStrong,
            StudioBlueBright
        )
        ServiceState.OFFLINE -> listOf(
            Color(0xFFF44336),
            StudioDangerBg,
            StudioDangerBorder,
            StudioDangerSoft
        )
        ServiceState.RECOVERING -> listOf(
            StudioYellowAccent,
            StudioPanelElevated,
            StudioYellowAccent,
            StudioTextPrimary
        )
        ServiceState.UNKNOWN -> listOf(
            Color.Gray,
            StudioPanelElevated,
            StudioPanelBorder,
            StudioTextSecondary
        )
    }

    Row(
        modifier = Modifier
            .minimumInteractiveComponentSize()
            .clip(RoundedCornerShape(999.dp))
            .background(bgColor)
            .border(1.dp, borderColor, RoundedCornerShape(999.dp))
            .clickable { onClick() }
            .padding(horizontal = 10.dp, vertical = 6.dp)
            .testTag("service_health_chip"),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(6.dp)
    ) {
        Box(
            modifier = Modifier
                .size(8.dp)
                .clip(CircleShape)
                .background(dotColor)
        )
        Text(
            text = state.label,
            color = textColor,
            fontSize = 11.sp,
            fontFamily = JetBrainsMonoFontFamily,
            fontWeight = FontWeight.Medium
        )
    }
}

@Composable
fun StudioPermissionBanner(
    bridgeDirPath: String,
    onOpenSettings: () -> Unit
) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(12.dp))
            .background(StudioDangerBg)
            .border(1.dp, StudioDangerBorder, RoundedCornerShape(12.dp))
            .padding(horizontal = 14.dp, vertical = 10.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(10.dp)
    ) {
        Text(
            text = "Izin akses penyimpanan diperlukan untuk membaca/menulis $bridgeDirPath.",
            color = StudioDangerSoft,
            fontSize = 12.sp,
            fontWeight = FontWeight.Medium,
            modifier = Modifier.weight(1f)
        )
        OutlinedButton(
            onClick = onOpenSettings,
            modifier = Modifier
                .minimumInteractiveComponentSize()
                .testTag("open_permission_settings_button"),
            shape = RoundedCornerShape(10.dp),
            border = BorderStroke(1.dp, StudioDangerBorder),
            colors = ButtonDefaults.outlinedButtonColors(contentColor = StudioDangerSoft),
            contentPadding = PaddingValues(horizontal = 12.dp, vertical = 8.dp)
        ) {
            Text(
                text = stringResource(R.string.action_open_permission),
                fontSize = 12.sp,
                fontWeight = FontWeight.Medium
            )
        }
    }
}

@Composable
fun StudioAgentsPanel(
    state: AgenticStudioUiState,
    maxPanelHeight: Dp,
    onToggleActive: (String) -> Unit,
    onNewAgentNameChange: (String) -> Unit,
    onNewAgentRoleChange: (String) -> Unit,
    onAddAgent: () -> Unit,
    onDeleteAgent: (String) -> Unit,
    modifier: Modifier = Modifier
) {
    val isZero = state.mode == StudioMode.ZERO
    val scrollState = rememberScrollState()
    val hasBoundedHeight = maxPanelHeight != Dp.Unspecified

    Column(
        modifier = modifier
            .then(if (hasBoundedHeight) Modifier.heightIn(max = maxPanelHeight) else Modifier)
            .clip(RoundedCornerShape(22.dp))
            .background(StudioPanelBg)
            .border(1.dp, StudioPanelBorder, RoundedCornerShape(22.dp))
            .padding(14.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp)
    ) {
        Text(
            text = stringResource(R.string.section_agents),
            color = StudioTextPrimary,
            fontSize = 15.sp,
            fontWeight = FontWeight.SemiBold
        )

        if (isZero) {
            Box(
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(12.dp))
                    .background(StudioBlueMain.copy(alpha = 0.08f))
                    .border(1.dp, StudioBlueBright.copy(alpha = 0.35f), RoundedCornerShape(12.dp))
                    .padding(10.dp)
            ) {
                Text(
                    text = "Mode Zero agent aktif: agen tidak dipakai. Tujuan akan dikirim langsung ke bridge tanpa agen perantara.",
                    color = StudioTextSecondary,
                    fontSize = 12.sp,
                    fontWeight = FontWeight.Normal,
                    modifier = Modifier.testTag("zero_mode_notice")
                )
            }
        }

        Column(
            modifier = Modifier
                .fillMaxWidth()
                .then(if (!hasBoundedHeight) Modifier.weight(1f) else Modifier)
                .verticalScroll(scrollState)
                .alpha(if (isZero) 0.45f else 1f),
            verticalArrangement = Arrangement.spacedBy(10.dp)
        ) {
            val nowMs = if (state.isRunning) System.currentTimeMillis() else 0L
            state.agents.forEach { agent ->
                AgentItemCard(
                    agent = agent,
                    liveElapsedMs = if (agent.status == AgentStatus.BEKERJA && nowMs > 0L) {
                        agent.currentElapsedMs(nowMs)
                    } else {
                        agent.elapsedMs
                    },
                    isRunning = state.isRunning,
                    isZeroMode = isZero,
                    onToggleActive = { onToggleActive(agent.id) },
                    onDelete = { onDeleteAgent(agent.id) }
                )
            }

            if (!isZero) {
                AddAgentFormCard(
                    nameValue = state.newAgentNameInput,
                    roleValue = state.newAgentRoleInput,
                    enabled = !state.isRunning,
                    onNameChange = onNewAgentNameChange,
                    onRoleChange = onNewAgentRoleChange,
                    onSubmit = onAddAgent
                )
            }
        }
    }
}

@Composable
private fun AgentItemCard(
    agent: AgentProfile,
    liveElapsedMs: Long,
    isRunning: Boolean,
    isZeroMode: Boolean,
    onToggleActive: () -> Unit,
    onDelete: () -> Unit
) {
    val isWorking = agent.status == AgentStatus.BEKERJA
    val isDimmed = !agent.active || agent.status == AgentStatus.NONAKTIF
    val borderColor by animateColorAsState(
        targetValue = if (isWorking) StudioYellowAccent.copy(alpha = 0.72f) else StudioPanelBorder,
        animationSpec = spring(stiffness = Spring.StiffnessMediumLow),
        label = "agentBorder"
    )
    val statusColor = when (agent.status) {
        AgentStatus.BEKERJA -> StudioYellowAccent
        AgentStatus.SELESAI -> StudioTextPrimary
        AgentStatus.GAGAL -> StudioDangerSoft
        else -> StudioTextSecondary
    }

    Column(
        modifier = Modifier
            .fillMaxWidth()
            .alpha(if (isDimmed) 0.48f else 1f)
            .clip(RoundedCornerShape(18.dp))
            .background(StudioPanelElevated)
            .border(if (isWorking) 1.5.dp else 1.dp, borderColor, RoundedCornerShape(18.dp))
            .padding(12.dp),
        verticalArrangement = Arrangement.spacedBy(6.dp)
    ) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically
        ) {
            Row(
                modifier = Modifier.weight(1f),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(7.dp)
            ) {
                if (isWorking) {
                    Box(
                        modifier = Modifier
                            .size(8.dp)
                            .clip(CircleShape)
                            .background(StudioYellowAccent)
                    )
                }
                Text(
                    text = agent.name,
                    color = if (isDimmed) StudioTextSecondary else StudioTextPrimary,
                    fontSize = 14.sp,
                    fontWeight = FontWeight.SemiBold
                )
            }
            Text(
                text = StudioDefaults.formatSecondsMs(liveElapsedMs),
                color = if (isDimmed) StudioTextSecondary else StudioBlueBright,
                fontSize = 12.sp,
                fontFamily = JetBrainsMonoFontFamily,
                fontWeight = FontWeight.Medium
            )
        }

        Text(
            text = "Status: ${agent.status.label}",
            color = statusColor,
            fontSize = 12.sp,
            fontWeight = FontWeight.Medium
        )

        Text(
            text = agent.role,
            color = StudioTextSecondary,
            fontSize = 13.sp,
            fontWeight = FontWeight.Normal,
            lineHeight = 18.sp
        )

        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(top = 4.dp),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically
        ) {
            Row(
                verticalAlignment = Alignment.CenterVertically,
                modifier = Modifier
                    .minimumInteractiveComponentSize()
                    .clickable(enabled = !isRunning && !isZeroMode) { onToggleActive() }
            ) {
                Checkbox(
                    checked = agent.active,
                    onCheckedChange = { onToggleActive() },
                    enabled = !isRunning && !isZeroMode,
                    colors = CheckboxDefaults.colors(
                        checkedColor = StudioBlueMain,
                        uncheckedColor = StudioTextSecondary,
                        checkmarkColor = StudioTextPrimary
                    ),
                    modifier = Modifier.testTag("agent_active_checkbox_${agent.id}")
                )
                Text(
                    text = "Aktif",
                    color = if (isDimmed) StudioTextSecondary else StudioTextPrimary,
                    fontSize = 12.sp,
                    fontWeight = FontWeight.Medium
                )
            }

            if (!agent.builtin) {
                OutlinedButton(
                    onClick = onDelete,
                    enabled = !isRunning,
                    modifier = Modifier
                        .minimumInteractiveComponentSize()
                        .testTag("delete_agent_${agent.id}"),
                    shape = RoundedCornerShape(10.dp),
                    border = BorderStroke(1.dp, StudioDangerBorder),
                    colors = ButtonDefaults.outlinedButtonColors(contentColor = StudioDangerSoft),
                    contentPadding = PaddingValues(horizontal = 10.dp, vertical = 4.dp)
                ) {
                    Text(
                        text = stringResource(R.string.action_delete_agent),
                        fontSize = 12.sp,
                        fontWeight = FontWeight.Medium
                    )
                }
            }
        }
    }
}

@Composable
private fun AddAgentFormCard(
    nameValue: String,
    roleValue: String,
    enabled: Boolean,
    onNameChange: (String) -> Unit,
    onRoleChange: (String) -> Unit,
    onSubmit: () -> Unit
) {
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(12.dp))
            .background(StudioPanelElevated)
            .border(1.dp, StudioPanelBorder, RoundedCornerShape(12.dp))
            .padding(12.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp)
    ) {
        Text(
            text = stringResource(R.string.action_add_agent),
            color = StudioBlueBright,
            fontSize = 13.sp,
            fontWeight = FontWeight.SemiBold
        )
        StudioCompactField(
            value = nameValue,
            onValueChange = onNameChange,
            placeholder = "Nama agen (contoh: Penganalisis)",
            enabled = enabled,
            tag = "new_agent_name_input"
        )
        StudioCompactField(
            value = roleValue,
            onValueChange = onRoleChange,
            placeholder = "Peran satu kalimat",
            enabled = enabled,
            tag = "new_agent_role_input"
        )
        OutlinedButton(
            onClick = onSubmit,
            enabled = enabled,
            modifier = Modifier
                .fillMaxWidth()
                .minimumInteractiveComponentSize()
                .testTag("add_agent_submit_button"),
            shape = RoundedCornerShape(10.dp),
            border = BorderStroke(1.dp, StudioPanelBorderStrong),
            colors = ButtonDefaults.outlinedButtonColors(contentColor = StudioBlueBright)
        ) {
            Text(
                text = stringResource(R.string.action_add_agent),
                fontSize = 13.sp,
                fontWeight = FontWeight.Medium
            )
        }
    }
}

@Composable
internal fun StudioCompactField(
    value: String,
    onValueChange: (String) -> Unit,
    placeholder: String,
    enabled: Boolean,
    tag: String
) {
    BasicTextField(
        value = value,
        onValueChange = onValueChange,
        enabled = enabled,
        singleLine = true,
        textStyle = TextStyle(color = StudioTextPrimary, fontSize = 13.sp, fontWeight = FontWeight.Normal),
        cursorBrush = SolidColor(StudioBlueBright),
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(10.dp))
            .background(StudioPanelBg)
            .border(1.dp, StudioPanelBorder, RoundedCornerShape(10.dp))
            .padding(horizontal = 10.dp, vertical = 9.dp)
            .testTag(tag),
        decorationBox = { inner ->
            if (value.isEmpty()) {
                Text(text = placeholder, color = StudioTextSecondary, fontSize = 13.sp)
            }
            inner()
        }
    )
}

@Composable
fun StudioLogsPanel(
    state: AgenticStudioUiState,
    maxScrollHeight: Dp,
    onRefresh: () -> Unit,
    modifier: Modifier = Modifier
) {
    val logListState = rememberLazyListState()
    val hasBoundedHeight = maxScrollHeight != Dp.Unspecified

    LaunchedEffect(state.logs.size) {
        if (state.logs.isNotEmpty()) {
            logListState.animateScrollToItem(state.logs.lastIndex)
        }
    }

    Column(
        modifier = modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(22.dp))
            .background(StudioPanelBg)
            .border(1.dp, StudioPanelBorder, RoundedCornerShape(22.dp))
            .padding(14.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp)
    ) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically
        ) {
            Text(
                text = stringResource(R.string.section_logs),
                color = StudioTextPrimary,
                fontSize = 15.sp,
                fontWeight = FontWeight.SemiBold,
                modifier = Modifier.weight(1f)
            )
            Text(
                text = StudioDefaults.formatSecondsMs(state.totalElapsedMs),
                color = StudioBlueBright,
                fontSize = 13.sp,
                fontFamily = JetBrainsMonoFontFamily,
                fontWeight = FontWeight.Medium,
                modifier = Modifier.testTag("total_timer_label")
            )
            IconButton(
                onClick = onRefresh,
                enabled = !state.isRefreshing,
                modifier = Modifier
                    .minimumInteractiveComponentSize()
                    .testTag("refresh_bridge_button")
            ) {
                Icon(
                    imageVector = Icons.Filled.Refresh,
                    contentDescription = stringResource(R.string.action_refresh),
                    tint = StudioBlueBright,
                    modifier = Modifier.size(18.dp)
                )
            }
        }

        Box(
            modifier = Modifier
                .fillMaxWidth()
                .then(
                    if (hasBoundedHeight) {
                        Modifier.heightIn(min = 120.dp, max = maxScrollHeight)
                    } else {
                        Modifier.weight(1f)
                    }
                )
        ) {
            if (state.logs.isEmpty()) {
                Text(
                    text = "Belum ada log kerja. Masukkan tujuan di bawah lalu tekan Jalankan.",
                    color = StudioTextSecondary,
                    fontSize = 13.sp,
                    modifier = Modifier.align(Alignment.CenterStart)
                )
            } else {
                LazyColumn(
                    state = logListState,
                    modifier = Modifier.fillMaxSize(),
                    verticalArrangement = Arrangement.spacedBy(10.dp)
                ) {
                    itemsIndexed(
                        items = state.logs,
                        key = { _, entry -> entry.id }
                    ) { idx, entry ->
                        TimelineLogRow(
                            entry = entry,
                            isLast = idx == state.logs.lastIndex,
                            modifier = Modifier.animateItem(
                                fadeInSpec = spring(stiffness = Spring.StiffnessMediumLow),
                                placementSpec = spring(stiffness = Spring.StiffnessMediumLow)
                            )
                        )
                    }
                }
            }
        }
    }
}

@Composable
private fun TimelineLogRow(
    entry: TimelineLogEntry,
    isLast: Boolean,
    modifier: Modifier = Modifier
) {
    Row(
        modifier = modifier
            .fillMaxWidth()
            .drawBehind {
                if (!isLast) {
                    val lineX = 9.dp.toPx()
                    drawLine(
                        color = StudioBlueBright.copy(alpha = 0.45f),
                        start = Offset(lineX, 16.dp.toPx()),
                        end = Offset(lineX, size.height + 10.dp.toPx()),
                        strokeWidth = 2.dp.toPx(),
                        pathEffect = PathEffect.dashPathEffect(floatArrayOf(8f, 8f))
                    )
                }
            },
        horizontalArrangement = Arrangement.spacedBy(10.dp),
        verticalAlignment = Alignment.Top
    ) {
        Box(
            modifier = Modifier
                .width(18.dp)
                .padding(top = 6.dp),
            contentAlignment = Alignment.Center
        ) {
            Canvas(modifier = Modifier.size(14.dp)) {
                if (entry.isError) {
                    drawCircle(color = StudioDangerSoft, radius = 5.dp.toPx())
                } else {
                    drawCircle(color = StudioYellowGlow, radius = 7.dp.toPx())
                    drawCircle(color = StudioYellowAccent, radius = 5.dp.toPx())
                }
            }
        }

        Column(
            modifier = Modifier
                .weight(1f)
                .clip(RoundedCornerShape(16.dp))
                .background(if (entry.isError) StudioDangerBg else StudioPanelElevated)
                .border(
                    1.dp,
                    if (entry.isError) StudioDangerBorder else StudioPanelBorder,
                    RoundedCornerShape(16.dp)
                )
                .padding(horizontal = 12.dp, vertical = 8.dp),
            verticalArrangement = Arrangement.spacedBy(4.dp)
        ) {
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Text(
                    text = entry.timeLabel,
                    color = StudioTextSecondary,
                    fontSize = 11.sp,
                    fontFamily = JetBrainsMonoFontFamily,
                    fontWeight = FontWeight.Medium
                )
                Text(
                    text = entry.agentLabel,
                    color = if (entry.isError) StudioDangerSoft else StudioBlueBright,
                    fontSize = 11.sp,
                    fontFamily = JetBrainsMonoFontFamily,
                    fontWeight = FontWeight.Medium
                )
            }
            Text(
                text = entry.message,
                color = StudioTextPrimary,
                fontSize = 13.sp,
                fontWeight = FontWeight.Normal,
                lineHeight = 18.sp
            )
        }
    }
}

@Composable
fun StudioResultPanel(
    state: AgenticStudioUiState,
    maxScrollHeight: Dp,
    onCopyResult: (Boolean) -> Unit,
    modifier: Modifier = Modifier
) {
    val clipboard = androidx.compose.ui.platform.LocalClipboardManager.current
    val resultScrollState = rememberScrollState()
    val hasBoundedHeight = maxScrollHeight != Dp.Unspecified

    Column(
        modifier = modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(22.dp))
            .background(StudioPanelBg)
            .border(1.dp, StudioPanelBorder, RoundedCornerShape(22.dp))
            .padding(14.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp)
    ) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically
        ) {
            Text(
                text = stringResource(R.string.section_result),
                color = StudioTextPrimary,
                fontSize = 15.sp,
                fontWeight = FontWeight.SemiBold,
                modifier = Modifier.weight(1f)
            )
            val copyFeedback = state.copyFeedback
            if (!copyFeedback.isNullOrBlank()) {
                Text(
                    text = copyFeedback,
                    color = if (state.copyFeedbackIsError) StudioDangerSoft else StudioBlueBright,
                    fontSize = 12.sp,
                    fontWeight = FontWeight.Medium,
                    modifier = Modifier.padding(end = 8.dp)
                )
            }
            OutlinedButton(
                onClick = {
                    val text = state.resultText
                    if (text.isBlank()) {
                        onCopyResult(false)
                    } else {
                        val sanitized = Endpoint.redact(text, state.providerConfig.apiKey)
                        clipboard.setText(androidx.compose.ui.text.AnnotatedString(sanitized))
                        onCopyResult(true)
                    }
                },
                modifier = Modifier
                    .minimumInteractiveComponentSize()
                    .testTag("copy_result_button"),
                shape = RoundedCornerShape(10.dp),
                border = BorderStroke(1.dp, StudioPanelBorderStrong),
                colors = ButtonDefaults.outlinedButtonColors(contentColor = StudioBlueBright),
                contentPadding = PaddingValues(horizontal = 12.dp, vertical = 6.dp)
            ) {
                Text(
                    text = stringResource(R.string.action_copy_result),
                    fontSize = 12.sp,
                    fontWeight = FontWeight.Medium
                )
            }
        }

        AnimatedVisibility(
            visible = state.stepChips.isNotEmpty(),
            enter = fadeIn(spring(stiffness = Spring.StiffnessMediumLow)) +
                expandVertically(spring(stiffness = Spring.StiffnessMediumLow)),
            exit = fadeOut(spring(stiffness = Spring.StiffnessMediumLow)) +
                shrinkVertically(spring(stiffness = Spring.StiffnessMediumLow))
        ) {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .horizontalScroll(rememberScrollState()),
                horizontalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                state.stepChips.forEach { chip ->
                    Column(
                        modifier = Modifier
                            .widthIn(min = 180.dp, max = 260.dp)
                            .clip(RoundedCornerShape(12.dp))
                            .background(StudioPanelElevated)
                            .border(1.dp, StudioPanelBorder, RoundedCornerShape(12.dp))
                            .padding(10.dp),
                        verticalArrangement = Arrangement.spacedBy(4.dp)
                    ) {
                        Text(
                            text = "Langkah ${chip.stepIndex} - ${chip.agentName} (${StudioDefaults.formatSecondsMs(chip.durationMs)})",
                            color = StudioBlueBright,
                            fontSize = 11.sp,
                            fontFamily = JetBrainsMonoFontFamily,
                            fontWeight = FontWeight.Medium
                        )
                        Text(
                            text = chip.output,
                            color = StudioTextPrimary,
                            fontSize = 12.sp,
                            maxLines = 3,
                            overflow = TextOverflow.Ellipsis
                        )
                    }
                }
            }
        }

        val fallbackNotice = state.usedFallbackNotice
        if (!fallbackNotice.isNullOrBlank()) {
            Box(
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(10.dp))
                    .background(StudioDangerBg)
                    .border(1.dp, StudioDangerBorder, RoundedCornerShape(10.dp))
                    .padding(horizontal = 10.dp, vertical = 7.dp)
            ) {
                Text(
                    text = fallbackNotice,
                    color = StudioDangerSoft,
                    fontSize = 12.sp,
                    fontWeight = FontWeight.Normal,
                    modifier = Modifier.testTag("provider_fallback_notice")
                )
            }
        }

        Box(
            modifier = Modifier
                .fillMaxWidth()
                .then(
                    if (hasBoundedHeight) {
                        Modifier.heightIn(min = 110.dp, max = maxScrollHeight)
                    } else {
                        Modifier.weight(1f)
                    }
                )
                .clip(RoundedCornerShape(12.dp))
                .background(StudioPanelElevated)
                .border(1.dp, StudioPanelBorder, RoundedCornerShape(12.dp))
                .padding(12.dp)
                .verticalScroll(resultScrollState)
        ) {
            if (state.resultText.isNotBlank()) {
                SelectionContainer {
                    Text(
                        text = state.resultText,
                        color = StudioTextPrimary,
                        fontSize = 14.sp,
                        fontWeight = FontWeight.Normal,
                        lineHeight = 20.sp,
                        modifier = Modifier.testTag("result_output_text")
                    )
                }
            } else {
                Text(
                    text = "Belum ada hasil. Masukkan tujuan di bawah lalu tekan Jalankan.",
                    color = StudioTextSecondary,
                    fontSize = 13.sp,
                    fontWeight = FontWeight.Normal
                )
            }
        }
    }
}

@Composable
fun StudioProviderDialog(
    initialConfig: AiProviderConfig,
    onDismiss: () -> Unit,
    onSave: (AiProviderConfig) -> Unit
) {
    var selectedKind by remember(initialConfig) { mutableStateOf(initialConfig.kind) }
    var endpointInput by remember(initialConfig) { mutableStateOf(initialConfig.endpoint) }
    var llamaEndpointInput by remember(initialConfig) { mutableStateOf(initialConfig.llamaFallbackEndpoint) }
    var enableLlamaFallback by remember(initialConfig) { mutableStateOf(initialConfig.enableOfflineLlamaFallback) }
    var crushEndpointInput by remember(initialConfig) { mutableStateOf(initialConfig.crushEndpoint) }
    var enableCrushWorker by remember(initialConfig) { mutableStateOf(initialConfig.enableCrushWorker) }
    var openCodeEndpointInput by remember(initialConfig) { mutableStateOf(initialConfig.openCodeEndpoint) }
    var enableOpenCodeWorker by remember(initialConfig) { mutableStateOf(initialConfig.enableOpenCodeWorker) }
    var selectedGatewayTarget by remember(initialConfig) { mutableStateOf(initialConfig.gatewayRouteTarget) }
    var modelInput by remember(initialConfig) { mutableStateOf(initialConfig.model) }
    var apiKeyInput by remember(initialConfig) { mutableStateOf(initialConfig.apiKey) }
    var headersInput by remember(initialConfig) { mutableStateOf(initialConfig.customHeadersRaw) }

    Dialog(onDismissRequest = onDismiss) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .widthIn(max = 520.dp)
                .clip(RoundedCornerShape(22.dp))
                .background(StudioPanelBg)
                .border(1.dp, StudioPanelBorderStrong, RoundedCornerShape(22.dp))
                .padding(16.dp)
                .verticalScroll(rememberScrollState()),
            verticalArrangement = Arrangement.spacedBy(12.dp)
        ) {
            Text(
                text = stringResource(R.string.provider_dialog_title),
                color = StudioTextPrimary,
                fontSize = 15.sp,
                fontWeight = FontWeight.SemiBold
            )

            Column(
                modifier = Modifier.fillMaxWidth(),
                verticalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                AiProviderKind.entries.forEach { kind ->
                    val active = selectedKind == kind
                    Box(
                        modifier = Modifier
                            .fillMaxWidth()
                            .minimumInteractiveComponentSize()
                            .clip(RoundedCornerShape(10.dp))
                            .background(if (active) StudioBlueMain else StudioPanelElevated)
                            .border(1.dp, if (active) StudioBlueBright else StudioPanelBorder, RoundedCornerShape(10.dp))
                            .clickable { selectedKind = kind }
                            .padding(horizontal = 12.dp, vertical = 10.dp)
                            .testTag("provider_kind_${kind.name}"),
                        contentAlignment = Alignment.CenterStart
                    ) {
                        Text(
                            text = kind.label,
                            color = if (active) StudioTextPrimary else StudioTextSecondary,
                            fontSize = 12.sp,
                            fontWeight = if (active) FontWeight.SemiBold else FontWeight.Medium
                        )
                    }
                }
            }

            if (selectedKind == AiProviderKind.FIREBASE_REQUIRED_PLACEHOLDER) {
                Text(
                    text = "Penyiapan Firebase belum aktif. Mode ini hanya mengembalikan respons contoh berlabel untuk simulasi alur kerja tanpa menghubungi endpoint HTTP.",
                    color = StudioTextSecondary,
                    fontSize = 12.sp,
                    lineHeight = 18.sp
                )
            } else {
                StudioCompactField(
                    value = endpointInput,
                    onValueChange = { endpointInput = it },
                    placeholder = "Endpoint utama (http://127.0.0.1:3001/v1/chat/completions)",
                    enabled = true,
                    tag = "provider_endpoint_input"
                )
                StudioCompactField(
                    value = modelInput,
                    onValueChange = { modelInput = it },
                    placeholder = "Nama model (auto atau nvidia/nemotron-3.5-lightning:free)",
                    enabled = true,
                    tag = "provider_model_input"
                )
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    OutlinedButton(
                        onClick = { modelInput = AiProviderConfig.DEFAULT_MODEL },
                        modifier = Modifier
                            .weight(1f)
                            .minimumInteractiveComponentSize()
                            .testTag("preset_model_auto_button"),
                        shape = RoundedCornerShape(8.dp),
                        border = BorderStroke(1.dp, StudioPanelBorder)
                    ) {
                        Text(text = "auto (Router)", fontSize = 11.sp, color = StudioBlueBright)
                    }
                    OutlinedButton(
                        onClick = { modelInput = AiProviderConfig.LEGACY_FREE_MODEL },
                        modifier = Modifier
                            .weight(1f)
                            .minimumInteractiveComponentSize()
                            .testTag("preset_model_nemotron_button"),
                        shape = RoundedCornerShape(8.dp),
                        border = BorderStroke(1.dp, StudioPanelBorder)
                    ) {
                        Text(text = "nemotron-3.5:free", fontSize = 11.sp, color = StudioBlueBright)
                    }
                }
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .minimumInteractiveComponentSize()
                        .clickable { enableLlamaFallback = !enableLlamaFallback },
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Checkbox(
                        checked = enableLlamaFallback,
                        onCheckedChange = { enableLlamaFallback = it },
                        colors = CheckboxDefaults.colors(
                            checkedColor = StudioBlueMain,
                            uncheckedColor = StudioTextSecondary,
                            checkmarkColor = StudioTextPrimary
                        ),
                        modifier = Modifier.testTag("enable_llama_fallback_checkbox")
                    )
                    Text(
                        text = "Aktifkan fallback offline llama.cpp saat primary gagal",
                        color = StudioTextPrimary,
                        fontSize = 12.sp
                    )
                }
                if (enableLlamaFallback) {
                    StudioCompactField(
                        value = llamaEndpointInput,
                        onValueChange = { llamaEndpointInput = it },
                        placeholder = "Endpoint llama.cpp (http://127.0.0.1:8080/v1/chat/completions)",
                        enabled = true,
                        tag = "provider_llama_endpoint_input"
                    )
                }
                Text(
                    text = "Rute Runtime Gateway & Adapter Worker",
                    color = StudioBlueBright,
                    fontSize = 12.sp,
                    fontWeight = FontWeight.SemiBold
                )
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .horizontalScroll(rememberScrollState()),
                    horizontalArrangement = Arrangement.spacedBy(6.dp)
                ) {
                    GatewayRouteTarget.entries.forEach { target ->
                        val active = selectedGatewayTarget == target
                        Box(
                            modifier = Modifier
                                .minimumInteractiveComponentSize()
                                .clip(RoundedCornerShape(8.dp))
                                .background(if (active) StudioBlueMain else StudioPanelElevated)
                                .border(
                                    1.dp,
                                    if (active) StudioYellowAccent else StudioPanelBorder,
                                    RoundedCornerShape(8.dp)
                                )
                                .clickable { selectedGatewayTarget = target }
                                .padding(horizontal = 10.dp, vertical = 6.dp)
                                .testTag("dialog_gateway_${target.wireId}"),
                            contentAlignment = Alignment.Center
                        ) {
                            Text(
                                text = target.shortLabel,
                                color = if (active) StudioTextPrimary else StudioTextSecondary,
                                fontSize = 11.sp,
                                fontWeight = if (active) FontWeight.SemiBold else FontWeight.Medium
                            )
                        }
                    }
                }
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .minimumInteractiveComponentSize()
                        .clickable { enableCrushWorker = !enableCrushWorker },
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Checkbox(
                        checked = enableCrushWorker,
                        onCheckedChange = { enableCrushWorker = it },
                        colors = CheckboxDefaults.colors(
                            checkedColor = StudioBlueMain,
                            uncheckedColor = StudioTextSecondary,
                            checkmarkColor = StudioTextPrimary
                        ),
                        modifier = Modifier.testTag("enable_crush_worker_checkbox")
                    )
                    Text(
                        text = "Aktifkan Adapter AAZ-CRUSH (tahan-offline)",
                        color = StudioTextPrimary,
                        fontSize = 12.sp
                    )
                }
                if (enableCrushWorker) {
                    StudioCompactField(
                        value = crushEndpointInput,
                        onValueChange = { crushEndpointInput = it },
                        placeholder = "Endpoint AAZ-CRUSH (http://127.0.0.1:3003/v1/chat/completions)",
                        enabled = true,
                        tag = "provider_crush_endpoint_input"
                    )
                }
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .minimumInteractiveComponentSize()
                        .clickable { enableOpenCodeWorker = !enableOpenCodeWorker },
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Checkbox(
                        checked = enableOpenCodeWorker,
                        onCheckedChange = { enableOpenCodeWorker = it },
                        colors = CheckboxDefaults.colors(
                            checkedColor = StudioBlueMain,
                            uncheckedColor = StudioTextSecondary,
                            checkmarkColor = StudioTextPrimary
                        ),
                        modifier = Modifier.testTag("enable_opencode_worker_checkbox")
                    )
                    Text(
                        text = "Aktifkan Adapter AAZ-OpenCode (HTTP + Termux IPC)",
                        color = StudioTextPrimary,
                        fontSize = 12.sp
                    )
                }
                if (enableOpenCodeWorker) {
                    StudioCompactField(
                        value = openCodeEndpointInput,
                        onValueChange = { openCodeEndpointInput = it },
                        placeholder = "Endpoint AAZ-OpenCode (http://127.0.0.1:4096/v1/chat/completions)",
                        enabled = true,
                        tag = "provider_opencode_endpoint_input"
                    )
                }
                BasicTextField(
                    value = apiKeyInput,
                    onValueChange = { apiKeyInput = it },
                    singleLine = true,
                    visualTransformation = PasswordVisualTransformation(),
                    textStyle = TextStyle(color = StudioTextPrimary, fontSize = 13.sp, fontWeight = FontWeight.Normal),
                    cursorBrush = SolidColor(StudioBlueBright),
                    modifier = Modifier
                        .fillMaxWidth()
                        .clip(RoundedCornerShape(10.dp))
                        .background(StudioPanelBg)
                        .border(1.dp, StudioPanelBorder, RoundedCornerShape(10.dp))
                        .padding(horizontal = 10.dp, vertical = 9.dp)
                        .testTag("provider_apikey_input"),
                    decorationBox = { inner ->
                        if (apiKeyInput.isEmpty()) {
                            Text(
                                text = "Kunci API / Bearer token (disimpan di SecretVault terenkripsi)",
                                color = StudioTextSecondary,
                                fontSize = 13.sp
                            )
                        }
                        inner()
                    }
                )
                BasicTextField(
                    value = headersInput,
                    onValueChange = { headersInput = it },
                    textStyle = TextStyle(color = StudioTextPrimary, fontSize = 13.sp, fontWeight = FontWeight.Normal),
                    cursorBrush = SolidColor(StudioBlueBright),
                    modifier = Modifier
                        .fillMaxWidth()
                        .heightIn(min = 54.dp, max = 96.dp)
                        .clip(RoundedCornerShape(10.dp))
                        .background(StudioPanelBg)
                        .border(1.dp, StudioPanelBorder, RoundedCornerShape(10.dp))
                        .padding(horizontal = 10.dp, vertical = 9.dp)
                        .testTag("provider_headers_input"),
                    decorationBox = { inner ->
                        if (headersInput.isEmpty()) {
                            Text(
                                text = "Header tambahan (baris per header, mis. X-Org: nilai)",
                                color = StudioTextSecondary,
                                fontSize = 13.sp
                            )
                        }
                        inner()
                    }
                )
            }

            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(10.dp, Alignment.End)
            ) {
                OutlinedButton(
                    onClick = onDismiss,
                    modifier = Modifier.minimumInteractiveComponentSize(),
                    shape = RoundedCornerShape(10.dp),
                    border = BorderStroke(1.dp, StudioPanelBorder),
                    colors = ButtonDefaults.outlinedButtonColors(contentColor = StudioTextSecondary)
                ) {
                    Text(text = "Batal", fontSize = 13.sp, fontWeight = FontWeight.Medium)
                }
                Button(
                    onClick = {
                        onSave(
                            initialConfig.copy(
                                kind = selectedKind,
                                endpoint = endpointInput.trim(),
                                llamaFallbackEndpoint = llamaEndpointInput.trim(),
                                enableOfflineLlamaFallback = enableLlamaFallback,
                                gatewayRouteTarget = selectedGatewayTarget,
                                crushEndpoint = crushEndpointInput.trim().ifEmpty { AiProviderConfig.DEFAULT_CRUSH_ENDPOINT },
                                openCodeEndpoint = openCodeEndpointInput.trim().ifEmpty { AiProviderConfig.DEFAULT_OPENCODE_ENDPOINT },
                                enableCrushWorker = enableCrushWorker,
                                enableOpenCodeWorker = enableOpenCodeWorker,
                                model = modelInput.trim(),
                                apiKey = apiKeyInput,
                                customHeadersRaw = headersInput
                            )
                        )
                    },
                    modifier = Modifier
                        .minimumInteractiveComponentSize()
                        .testTag("save_provider_config_button"),
                    shape = RoundedCornerShape(10.dp),
                    colors = ButtonDefaults.buttonColors(
                        containerColor = StudioBlueMain,
                        contentColor = StudioTextPrimary
                    )
                ) {
                    Text(text = "Simpan", fontSize = 13.sp, fontWeight = FontWeight.SemiBold)
                }
            }
        }
    }
}
