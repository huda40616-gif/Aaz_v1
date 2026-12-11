package org.agenticai.zero

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.IntrinsicSize
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.minimumInteractiveComponentSize
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import org.agenticai.zero.ui.theme.JetBrainsMonoFontFamily
import org.agenticai.zero.ui.theme.StudioBlueBright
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

internal data class ProgrammingLogItem(
    val id: String,
    val timeLabel: String,
    val stageTag: String,
    val message: String,
    val isActive: Boolean = false,
    val isError: Boolean = false
)

private val FLOWCHART_DEPT_ORDER = listOf(
    "planning",
    "research",
    "development",
    "operations",
    "business",
    "quality"
)

internal fun orderDepartmentsForFlowchart(departments: List<DepartmentInfo>): List<DepartmentInfo> {
    val byId = departments.associateBy { it.id }
    val ordered = FLOWCHART_DEPT_ORDER.mapNotNull { byId[it] }
    val extras = departments.filter { it.id !in FLOWCHART_DEPT_ORDER }
    return ordered + extras
}

internal fun buildDepartmentProgrammingLogs(state: AgenticStudioUiState): List<ProgrammingLogItem> {
    val apiKey = state.providerConfig.apiKey
    val items = mutableListOf<ProgrammingLogItem>()

    val activeModel = state.providerConfig.model.ifBlank { AiProviderConfig.DEFAULT_MODEL }
    val healthyCount = state.services.count { it.healthy }
    items += ProgrammingLogItem(
        id = "runtime-env",
        timeLabel = if (state.isRunning) "LIVE" else "INIT",
        stageTag = "ROUTER · $activeModel",
        message = "Pipeline AAZ v2 siap | Layanan sehat: $healthyCount/${state.services.size} | Integritas: ${if (FastIntegrityBridge.isNativeActive()) "ARM64 NDK" else "JVM SHA-256"}",
        isActive = state.isRunning
    )

    state.departments.forEachIndexed { idx, dept ->
        val working = isDepartmentWorking(dept)
        val hasError = isDepartmentError(dept)
        if (working || hasError) {
            val stepNum = (FLOWCHART_DEPT_ORDER.indexOf(dept.id).takeIf { it >= 0 } ?: idx) + 1
            val stepLabel = stepNum.toString().padStart(2, '0')
            val detail = when {
                hasError && dept.lastError.isNotBlank() -> dept.lastError
                dept.currentTask.isNotBlank() -> dept.currentTask
                else -> "Memproses tugas ${dept.mappedAgents}"
            }
            items += ProgrammingLogItem(
                id = "dept-live-${dept.id}",
                timeLabel = "NODE $stepLabel",
                stageTag = "${dept.displayName} · ${dept.statusLabel.uppercase()}",
                message = Endpoint.redact(detail, apiKey),
                isActive = working,
                isError = hasError
            )
        }
    }

    state.logs.forEachIndexed { idx, entry ->
        val deptId = StudioDefaults.mapAgentNameToDepartmentId(entry.agentLabel)
        val stepIdx = FLOWCHART_DEPT_ORDER.indexOf(deptId)
        val nodeBadge = if (stepIdx >= 0) "N${(stepIdx + 1).toString().padStart(2, '0')}" else "SYS"
        val isLatestRunning = state.isRunning && idx == state.logs.lastIndex && !entry.isError
        items += ProgrammingLogItem(
            id = "log-${entry.id}",
            timeLabel = entry.timeLabel,
            stageTag = "$nodeBadge · ${entry.agentLabel}",
            message = Endpoint.redact(entry.message, apiKey),
            isActive = isLatestRunning,
            isError = entry.isError
        )
    }

    state.stepChips.forEach { chip ->
        items += ProgrammingLogItem(
            id = "chip-${chip.stepIndex}-${chip.agentName}",
            timeLabel = StudioDefaults.formatSecondsMs(chip.durationMs),
            stageTag = "STEP ${chip.stepIndex} · ${chip.agentName}",
            message = Endpoint.redact(chip.task.ifBlank { chip.output.take(120) }, apiKey),
            isActive = false,
            isError = false
        )
    }

    state.auditLogs.take(5).forEach { audit ->
        items += ProgrammingLogItem(
            id = "audit-${audit.id}",
            timeLabel = audit.ts,
            stageTag = "${audit.component} · ${audit.action}",
            message = Endpoint.redact(audit.details, apiKey),
            isActive = false,
            isError = audit.outcome.contains("FAIL", ignoreCase = true) ||
                audit.outcome.contains("BLOCK", ignoreCase = true)
        )
    }

    return items
}

private fun isDepartmentWorking(dept: DepartmentInfo): Boolean {
    return dept.statusLabel.equals("bekerja", ignoreCase = true) ||
        dept.statusLabel.equals("pemulihan", ignoreCase = true)
}

private fun isDepartmentError(dept: DepartmentInfo): Boolean {
    return dept.lastError.isNotBlank() || dept.statusLabel.equals("gagal", ignoreCase = true)
}

@Composable
fun DepartmentsOverviewPanel(
    state: AgenticStudioUiState,
    isWide: Boolean,
    onProbeAndHeal: () -> Unit = {},
    modifier: Modifier = Modifier
) {
    val orderedDepartments = remember(state.departments) {
        orderDepartmentsForFlowchart(state.departments)
    }
    val programmingLogs = remember(
        state.isRunning,
        state.departments,
        state.logs,
        state.stepChips,
        state.auditLogs,
        state.services,
        state.providerConfig
    ) {
        buildDepartmentProgrammingLogs(state)
    }

    BoxWithConstraints(modifier = modifier.fillMaxWidth()) {
        // Optimasi Samsung Galaxy Tab A9+ 5G (800dp portrait & 1280dp landscape):
        // panel Log Pemrograman selalu tampil berdampingan di samping kotak flowchart.
        val sideBySide = isWide || maxWidth >= 680.dp

        if (sideBySide) {
            Row(
                modifier = Modifier.fillMaxSize(),
                horizontalArrangement = Arrangement.spacedBy(12.dp),
                verticalAlignment = Alignment.Top
            ) {
                DepartmentsFlowchartPane(
                    orderedDepartments = orderedDepartments,
                    twoColumns = true,
                    isRunning = state.isRunning,
                    modifier = Modifier
                        .weight(0.58f)
                        .fillMaxHeight()
                )
                DepartmentProgrammingLogPanel(
                    state = state,
                    entries = programmingLogs,
                    onProbeAndHeal = onProbeAndHeal,
                    modifier = Modifier
                        .weight(0.42f)
                        .fillMaxHeight()
                )
            }
        } else {
            Column(
                modifier = Modifier
                    .fillMaxSize()
                    .verticalScroll(rememberScrollState()),
                verticalArrangement = Arrangement.spacedBy(12.dp)
            ) {
                DepartmentsFlowchartPane(
                    orderedDepartments = orderedDepartments,
                    twoColumns = false,
                    isRunning = state.isRunning,
                    scrollable = false,
                    modifier = Modifier.fillMaxWidth()
                )
                DepartmentProgrammingLogPanel(
                    state = state,
                    entries = programmingLogs,
                    onProbeAndHeal = onProbeAndHeal,
                    boundedListHeight = true,
                    modifier = Modifier.fillMaxWidth()
                )
            }
        }
    }
}

@Composable
private fun DepartmentsFlowchartPane(
    orderedDepartments: List<DepartmentInfo>,
    twoColumns: Boolean,
    isRunning: Boolean,
    scrollable: Boolean = true,
    modifier: Modifier = Modifier
) {
    val hasActiveNode = orderedDepartments.any { isDepartmentWorking(it) }
    val scrollModifier = if (scrollable) Modifier.verticalScroll(rememberScrollState()) else Modifier

    Column(
        modifier = modifier
            .clip(RoundedCornerShape(22.dp))
            .background(StudioPanelBg)
            .border(1.dp, StudioPanelBorder, RoundedCornerShape(22.dp))
            .padding(14.dp)
            .then(scrollModifier),
        verticalArrangement = Arrangement.spacedBy(10.dp)
    ) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically
        ) {
            Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                Text(
                    text = stringResource(R.string.section_departments),
                    color = StudioTextPrimary,
                    fontSize = 15.sp,
                    fontWeight = FontWeight.SemiBold
                )
                Text(
                    text = "Alur flowchart paralel 6 departemen tersinkron bersama agen Studio.",
                    color = StudioTextSecondary,
                    fontSize = 12.sp,
                    lineHeight = 16.sp
                )
            }
            Row(
                modifier = Modifier
                    .clip(RoundedCornerShape(999.dp))
                    .background(StudioPanelElevated)
                    .border(
                        1.dp,
                        if (isRunning || hasActiveNode) StudioYellowAccent.copy(alpha = 0.65f) else StudioPanelBorder,
                        RoundedCornerShape(999.dp)
                    )
                    .padding(horizontal = 10.dp, vertical = 4.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(6.dp)
            ) {
                Box(
                    modifier = Modifier
                        .size(7.dp)
                        .clip(CircleShape)
                        .background(if (isRunning || hasActiveNode) StudioYellowAccent else StudioBlueBright)
                )
                Text(
                    text = stringResource(R.string.section_departments_flowchart_badge),
                    color = if (isRunning || hasActiveNode) StudioYellowAccent else StudioBlueBright,
                    fontSize = 11.sp,
                    fontFamily = JetBrainsMonoFontFamily,
                    fontWeight = FontWeight.Medium
                )
            }
        }

        if (twoColumns) {
            val rows = orderedDepartments.chunked(2)
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .testTag("departments_flowchart_grid"),
                verticalArrangement = Arrangement.spacedBy(0.dp)
            ) {
                rows.forEachIndexed { rowIndex, pair ->
                    val leftDept = pair.getOrNull(0)
                    val rightDept = pair.getOrNull(1)
                    val pairActive = (leftDept != null && isDepartmentWorking(leftDept)) ||
                        (rightDept != null && isDepartmentWorking(rightDept))

                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .height(IntrinsicSize.Min),
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        if (leftDept != null) {
                            DepartmentFlowNodeCard(
                                stepNumber = rowIndex * 2 + 1,
                                dept = leftDept,
                                modifier = Modifier
                                    .weight(1f)
                                    .fillMaxHeight()
                            )
                        }
                        if (rightDept != null) {
                            HorizontalFlowConnector(
                                active = pairActive,
                                modifier = Modifier.width(26.dp).height(24.dp)
                            )
                            DepartmentFlowNodeCard(
                                stepNumber = rowIndex * 2 + 2,
                                dept = rightDept,
                                modifier = Modifier
                                    .weight(1f)
                                    .fillMaxHeight()
                            )
                        }
                    }

                    if (rowIndex < rows.lastIndex) {
                        val nextFirst = rows[rowIndex + 1].firstOrNull()
                        val turnActive = (rightDept != null && isDepartmentWorking(rightDept)) ||
                            (nextFirst != null && isDepartmentWorking(nextFirst))
                        FlowchartStepReturnConnector(
                            active = turnActive,
                            modifier = Modifier
                                .fillMaxWidth()
                                .height(26.dp)
                        )
                    }
                }
            }
        } else {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .testTag("departments_flowchart_grid"),
                verticalArrangement = Arrangement.spacedBy(0.dp)
            ) {
                orderedDepartments.forEachIndexed { idx, dept ->
                    DepartmentFlowNodeCard(
                        stepNumber = idx + 1,
                        dept = dept,
                        modifier = Modifier.fillMaxWidth()
                    )
                    if (idx < orderedDepartments.lastIndex) {
                        val nextDept = orderedDepartments[idx + 1]
                        VerticalFlowConnector(
                            active = isDepartmentWorking(dept) || isDepartmentWorking(nextDept),
                            modifier = Modifier
                                .fillMaxWidth()
                                .height(22.dp)
                        )
                    }
                }
            }
        }
    }
}

@Composable
private fun DepartmentFlowNodeCard(
    stepNumber: Int,
    dept: DepartmentInfo,
    modifier: Modifier = Modifier
) {
    val isError = isDepartmentError(dept)
    val isWorking = isDepartmentWorking(dept)
    val stepBadge = stepNumber.toString().padStart(2, '0')

    Column(
        modifier = modifier
            .clip(RoundedCornerShape(18.dp))
            .background(StudioPanelElevated)
            .border(
                width = if (isWorking) 1.5.dp else 1.dp,
                color = when {
                    isError -> StudioDangerBorder
                    isWorking -> StudioYellowAccent.copy(alpha = 0.72f)
                    else -> StudioPanelBorder
                },
                shape = RoundedCornerShape(18.dp)
            )
            .padding(12.dp)
            .testTag("department_card_${dept.id}"),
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
                Box(
                    modifier = Modifier
                        .size(22.dp)
                        .clip(CircleShape)
                        .background(
                            if (isWorking) StudioYellowAccent
                            else StudioBlueMain.copy(alpha = 0.35f)
                        )
                        .border(
                            1.dp,
                            if (isWorking) StudioYellowAccent else StudioPanelBorderStrong,
                            CircleShape
                        ),
                    contentAlignment = Alignment.Center
                ) {
                    Text(
                        text = stepBadge,
                        color = if (isWorking) Color(0xFF061428) else StudioTextPrimary,
                        fontSize = 10.sp,
                        fontFamily = JetBrainsMonoFontFamily,
                        fontWeight = FontWeight.Bold
                    )
                }
                Text(
                    text = dept.displayName,
                    color = StudioTextPrimary,
                    fontSize = 13.5.sp,
                    fontWeight = FontWeight.SemiBold,
                    lineHeight = 17.sp
                )
            }
            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(5.dp)
            ) {
                if (isWorking) {
                    Box(
                        modifier = Modifier
                            .size(7.dp)
                            .clip(CircleShape)
                            .background(StudioYellowAccent)
                    )
                }
                Text(
                    text = dept.statusLabel.uppercase(),
                    color = when {
                        isError -> StudioDangerSoft
                        isWorking -> StudioYellowAccent
                        else -> StudioBlueBright
                    },
                    fontSize = 10.5.sp,
                    fontFamily = JetBrainsMonoFontFamily,
                    fontWeight = FontWeight.Medium
                )
            }
        }
        Text(
            text = "Agen: ${dept.mappedAgents}",
            color = StudioTextSecondary,
            fontSize = 11.5.sp,
            lineHeight = 15.sp
        )
        if (dept.currentTask.isNotBlank()) {
            Text(
                text = "Aktif: ${SecretRedactor.redact(dept.currentTask)}",
                color = StudioTextPrimary,
                fontSize = 11.5.sp,
                lineHeight = 16.sp
            )
        }
        if (dept.lastError.isNotBlank()) {
            Text(
                text = "Galat: ${SecretRedactor.redact(dept.lastError)}",
                color = StudioDangerSoft,
                fontSize = 11.5.sp,
                lineHeight = 16.sp
            )
        }
    }
}

@Composable
private fun HorizontalFlowConnector(
    active: Boolean,
    modifier: Modifier = Modifier
) {
    Canvas(modifier = modifier) {
        val lineColor = if (active) StudioYellowAccent else StudioBlueBright.copy(alpha = 0.65f)
        val y = size.height / 2f
        val startX = 2.dp.toPx()
        val tipX = size.width - 2.dp.toPx()
        val arrowLen = 6.dp.toPx()
        val strokePx = if (active) 2.2.dp.toPx() else 1.6.dp.toPx()

        drawLine(
            color = lineColor,
            start = Offset(startX, y),
            end = Offset(tipX - arrowLen * 0.6f, y),
            strokeWidth = strokePx,
            cap = StrokeCap.Round
        )

        val arrowPath = Path().apply {
            moveTo(tipX, y)
            lineTo(tipX - arrowLen, y - arrowLen * 0.65f)
            lineTo(tipX - arrowLen, y + arrowLen * 0.65f)
            close()
        }
        drawPath(path = arrowPath, color = lineColor)

        if (active) {
            drawCircle(color = StudioYellowGlow, radius = 5.5.dp.toPx(), center = Offset(size.width * 0.42f, y))
            drawCircle(color = StudioYellowAccent, radius = 3.2.dp.toPx(), center = Offset(size.width * 0.42f, y))
        }
    }
}

@Composable
private fun FlowchartStepReturnConnector(
    active: Boolean,
    modifier: Modifier = Modifier
) {
    Canvas(modifier = modifier) {
        val lineColor = if (active) StudioYellowAccent else StudioBlueBright.copy(alpha = 0.58f)
        val strokePx = if (active) 2.2.dp.toPx() else 1.5.dp.toPx()
        val rightX = size.width * 0.77f
        val leftX = size.width * 0.23f
        val midY = size.height / 2f
        val topY = 0f
        val tipY = size.height - 2.dp.toPx()
        val arrowSize = 5.5.dp.toPx()

        val path = Path().apply {
            moveTo(rightX, topY)
            lineTo(rightX, midY)
            lineTo(leftX, midY)
            lineTo(leftX, tipY - arrowSize * 0.6f)
        }
        drawPath(
            path = path,
            color = lineColor,
            style = Stroke(width = strokePx, cap = StrokeCap.Round, join = StrokeJoin.Round)
        )

        val arrowPath = Path().apply {
            moveTo(leftX, tipY)
            lineTo(leftX - arrowSize * 0.7f, tipY - arrowSize)
            lineTo(leftX + arrowSize * 0.7f, tipY - arrowSize)
            close()
        }
        drawPath(path = arrowPath, color = lineColor)

        if (active) {
            drawCircle(color = StudioYellowGlow, radius = 5.5.dp.toPx(), center = Offset(size.width * 0.5f, midY))
            drawCircle(color = StudioYellowAccent, radius = 3.2.dp.toPx(), center = Offset(size.width * 0.5f, midY))
        }
    }
}

@Composable
private fun VerticalFlowConnector(
    active: Boolean,
    modifier: Modifier = Modifier
) {
    Canvas(modifier = modifier) {
        val lineColor = if (active) StudioYellowAccent else StudioBlueBright.copy(alpha = 0.65f)
        val x = size.width / 2f
        val tipY = size.height - 2.dp.toPx()
        val arrowSize = 5.5.dp.toPx()
        val strokePx = if (active) 2.2.dp.toPx() else 1.6.dp.toPx()

        drawLine(
            color = lineColor,
            start = Offset(x, 0f),
            end = Offset(x, tipY - arrowSize * 0.6f),
            strokeWidth = strokePx,
            cap = StrokeCap.Round
        )

        val arrowPath = Path().apply {
            moveTo(x, tipY)
            lineTo(x - arrowSize * 0.7f, tipY - arrowSize)
            lineTo(x + arrowSize * 0.7f, tipY - arrowSize)
            close()
        }
        drawPath(path = arrowPath, color = lineColor)

        if (active) {
            drawCircle(color = StudioYellowGlow, radius = 5.dp.toPx(), center = Offset(x, size.height * 0.4f))
            drawCircle(color = StudioYellowAccent, radius = 3.dp.toPx(), center = Offset(x, size.height * 0.4f))
        }
    }
}

@Composable
private fun DepartmentProgrammingLogPanel(
    state: AgenticStudioUiState,
    entries: List<ProgrammingLogItem>,
    onProbeAndHeal: () -> Unit,
    boundedListHeight: Boolean = false,
    modifier: Modifier = Modifier
) {
    val listState = rememberLazyListState()

    LaunchedEffect(entries.size) {
        if (entries.isNotEmpty()) {
            listState.animateScrollToItem(entries.lastIndex)
        }
    }

    Column(
        modifier = modifier
            .clip(RoundedCornerShape(22.dp))
            .background(StudioPanelBg)
            .border(1.dp, StudioPanelBorder, RoundedCornerShape(22.dp))
            .padding(14.dp)
            .testTag("department_programming_log_panel"),
        verticalArrangement = Arrangement.spacedBy(10.dp)
    ) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically
        ) {
            Row(
                modifier = Modifier.weight(1f),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                Box(
                    modifier = Modifier
                        .size(9.dp)
                        .clip(CircleShape)
                        .background(if (state.isRunning) StudioYellowAccent else StudioBlueBright)
                )
                Column(verticalArrangement = Arrangement.spacedBy(1.dp)) {
                    Text(
                        text = stringResource(R.string.section_programming_log),
                        color = StudioTextPrimary,
                        fontSize = 14.5.sp,
                        fontWeight = FontWeight.SemiBold
                    )
                    Text(
                        text = "${if (state.isRunning) "BERJALAN" else "SIAGA"} · ${StudioDefaults.formatSecondsMs(state.totalElapsedMs)}",
                        color = if (state.isRunning) StudioYellowAccent else StudioBlueBright,
                        fontSize = 11.sp,
                        fontFamily = JetBrainsMonoFontFamily
                    )
                }
            }

            OutlinedButton(
                onClick = onProbeAndHeal,
                enabled = !state.isProbingServices,
                modifier = Modifier
                    .minimumInteractiveComponentSize()
                    .testTag("departments_probe_button"),
                shape = RoundedCornerShape(10.dp),
                border = BorderStroke(1.dp, StudioPanelBorderStrong),
                colors = ButtonDefaults.outlinedButtonColors(contentColor = StudioBlueBright),
                contentPadding = PaddingValues(horizontal = 10.dp, vertical = 6.dp)
            ) {
                Text(
                    text = if (state.isProbingServices) "..." else stringResource(R.string.action_refresh),
                    fontSize = 11.5.sp,
                    fontWeight = FontWeight.Medium
                )
            }
        }

        Box(
            modifier = Modifier
                .fillMaxWidth()
                .then(
                    if (boundedListHeight) Modifier.heightIn(min = 220.dp, max = 360.dp)
                    else Modifier.weight(1f)
                )
                .clip(RoundedCornerShape(16.dp))
                .background(Color(0x66061326))
                .border(1.dp, StudioPanelBorder, RoundedCornerShape(16.dp))
                .padding(10.dp)
        ) {
            LazyColumn(
                state = listState,
                modifier = Modifier.fillMaxSize(),
                verticalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                itemsIndexed(
                    items = entries,
                    key = { _, entry -> entry.id }
                ) { idx, entry ->
                    ProgrammingLogRow(
                        item = entry,
                        isLast = idx == entries.lastIndex
                    )
                }
            }
        }
    }
}

@Composable
private fun ProgrammingLogRow(
    item: ProgrammingLogItem,
    isLast: Boolean
) {
    Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.spacedBy(8.dp),
        verticalAlignment = Alignment.Top
    ) {
        Column(
            horizontalAlignment = Alignment.CenterHorizontally,
            modifier = Modifier.padding(top = 5.dp)
        ) {
            Box(
                modifier = Modifier
                    .size(8.dp)
                    .clip(CircleShape)
                    .background(
                        when {
                            item.isError -> StudioDangerSoft
                            item.isActive -> StudioYellowAccent
                            else -> StudioBlueBright
                        }
                    )
            )
            if (!isLast) {
                Box(
                    modifier = Modifier
                        .width(1.dp)
                        .height(26.dp)
                        .background(StudioPanelBorder)
                )
            }
        }

        Column(
            modifier = Modifier
                .weight(1f)
                .clip(RoundedCornerShape(12.dp))
                .background(if (item.isError) StudioDangerBg else StudioPanelElevated)
                .border(
                    1.dp,
                    when {
                        item.isError -> StudioDangerBorder
                        item.isActive -> StudioYellowAccent.copy(alpha = 0.65f)
                        else -> StudioPanelBorder
                    },
                    RoundedCornerShape(12.dp)
                )
                .padding(horizontal = 10.dp, vertical = 7.dp),
            verticalArrangement = Arrangement.spacedBy(3.dp)
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Text(
                    text = item.stageTag,
                    color = when {
                        item.isError -> StudioDangerSoft
                        item.isActive -> StudioYellowAccent
                        else -> StudioBlueBright
                    },
                    fontSize = 10.5.sp,
                    fontFamily = JetBrainsMonoFontFamily,
                    fontWeight = FontWeight.SemiBold,
                    modifier = Modifier.weight(1f)
                )
                Text(
                    text = item.timeLabel,
                    color = StudioTextSecondary,
                    fontSize = 10.sp,
                    fontFamily = JetBrainsMonoFontFamily
                )
            }
            Text(
                text = item.message,
                color = StudioTextPrimary,
                fontSize = 12.sp,
                fontFamily = JetBrainsMonoFontFamily,
                lineHeight = 16.sp
            )
        }
    }
}
