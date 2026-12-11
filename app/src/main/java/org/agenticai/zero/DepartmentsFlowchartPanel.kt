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
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.OutlinedButton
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
import java.util.Locale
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

internal data class RuntimeLangLogItem(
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
    val gateway = state.gatewaySnapshot
    items += ProgrammingLogItem(
        id = "runtime-env",
        timeLabel = if (state.isRunning) "LIVE" else "INIT",
        stageTag = "GATEWAY · ${gateway.activeTarget.shortLabel} · $activeModel",
        message = "${gateway.summaryText()} | Layanan sehat: $healthyCount/${state.services.size} | Integritas: ${if (FastIntegrityBridge.isNativeActive()) "ARM64 NDK" else "JVM SHA-256"}",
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

    state.auditLogs.take(4).forEach { audit ->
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

private fun detectRuntimeLanguageLabel(agentOrComponent: String): String {
    val lower = agentOrComponent.lowercase(Locale.ROOT)
    return when {
        lower.contains("sqlite") || lower.contains("delete") || lower.contains("audit") -> "SQL · SQLite3"
        lower.contains("watchdog") || lower.contains("heal") || lower.contains("control") || lower.contains("termux") -> "PYTHON · asyncio"
        lower.contains("ndk") || lower.contains("arm64") || lower.contains("c++") -> "C++ / ARM64 · NDK"
        lower.contains("model") || lower.contains("router") || lower.contains("proxy") -> "JSON / HTTP · API"
        else -> "KOTLIN · Coroutines"
    }
}

internal fun buildDepartmentRuntimeLanguageLogs(state: AgenticStudioUiState): List<RuntimeLangLogItem> {
    val apiKey = state.providerConfig.apiKey
    val items = mutableListOf<RuntimeLangLogItem>()

    val workingAgent = state.agents.firstOrNull { it.status == AgentStatus.BEKERJA }
    val activeModel = state.providerConfig.model.ifBlank { AiProviderConfig.DEFAULT_MODEL }
    val redactedEndpoint = Endpoint.redact(state.providerConfig.endpoint, apiKey)
    val nativeActive = FastIntegrityBridge.isNativeActive()

    items += RuntimeLangLogItem(
        id = "lang-kotlin",
        timeLabel = if (state.isRunning) "RUNNING" else "IDLE",
        stageTag = "KOTLIN · Coroutines & Compose",
        message = if (state.isRunning) {
            "AgenticOrchestrator.execute(mode=${state.mode.wireValue}) | Agen aktif: ${workingAgent?.name ?: "Router"} (${StudioDefaults.formatSecondsMs(state.totalElapsedMs)})"
        } else {
            "GuidedBridgeViewModel.uiState siap (${state.agents.count { it.active }}/${state.agents.size} agen aktif, mode=${state.mode.label})"
        },
        isActive = state.isRunning
    )

    items += RuntimeLangLogItem(
        id = "lang-cpp-asm",
        timeLabel = if (nativeActive) "NDK" else "JVM",
        stageTag = if (nativeActive) "C++ / ARM64 ASM · NDK" else "KOTLIN / JVM · SHA-256",
        message = if (nativeActive) {
            "FastIntegrityBridge native ARM64 aktif untuk hashing buffer & verifikasi integritas cepat."
        } else {
            "FastIntegrityBridge memakai fallback JVM SHA-256 (C++ ARM64 NDK aktif pada perangkat ARM64)."
        },
        isActive = false
    )

    val opsDept = state.departments.firstOrNull { it.id == "operations" }
    val opsWorking = opsDept != null && isDepartmentWorking(opsDept)
    items += RuntimeLangLogItem(
        id = "lang-python",
        timeLabel = if (state.controlServerReachable) "ONLINE" else "TERMUX",
        stageTag = "PYTHON · asyncio & self_management",
        message = if (state.controlServerReachable) {
            "self_management.control_server & Watchdog aktif di 127.0.0.1:3002 (auto-heal loop)."
        } else {
            "Watchdog Android aktif; jalankan python3 -m self_management.control_server di Termux untuk daemon penuh."
        },
        isActive = opsWorking || state.watchdogRunning
    )

    items += RuntimeLangLogItem(
        id = "lang-sql",
        timeLabel = "${state.pendingDeleteCount} GATE",
        stageTag = "SQL · SQLite3 (ApprovalRepository)",
        message = "SELECT delete_requests WHERE status='PENDING_OWNER_APPROVAL' -> ${state.pendingDeleteCount} antrean | audit_log: ${state.auditLogs.size} baris [REDACTED].",
        isActive = state.pendingDeleteCount > 0
    )

    val healthyServices = state.services.count { it.healthy }
    val crushWorker = state.gatewaySnapshot.workers.firstOrNull { it.workerId == "aaz_crush" }
    val openCodeWorker = state.gatewaySnapshot.workers.firstOrNull { it.workerId == "aaz_opencode" }
    items += RuntimeLangLogItem(
        id = "lang-http-json",
        timeLabel = "$healthyServices/${state.services.size} UP",
        stageTag = "JSON / HTTP · Runtime Gateway ($activeModel)",
        message = "Route ${state.gatewaySnapshot.activeTarget.shortLabel} -> $redactedEndpoint | CRUSH=${crushWorker?.availability?.label ?: "OFFLINE"}, OpenCode=${openCodeWorker?.availability?.label ?: "STANDBY"}.",
        isActive = state.isProbingServices || state.isRunning
    )

    state.departments.filter { isDepartmentWorking(it) }.forEach { dept ->
        val runtimeLang = when (dept.id) {
            "operations" -> "PYTHON · asyncio"
            "business" -> "JSON / HTTP · Router"
            "quality" -> "SQL · SQLite3"
            else -> "KOTLIN · Coroutines"
        }
        val detail = Endpoint.redact(dept.currentTask.ifBlank { dept.mappedAgents }, apiKey)
        items += RuntimeLangLogItem(
            id = "lang-dept-${dept.id}",
            timeLabel = "AKTIF",
            stageTag = "$runtimeLang (${dept.displayName})",
            message = detail,
            isActive = true
        )
    }

    state.logs.takeLast(4).forEachIndexed { idx, entry ->
        val langTag = detectRuntimeLanguageLabel(entry.agentLabel)
        val isLatest = state.isRunning && idx == state.logs.takeLast(4).lastIndex && !entry.isError
        items += RuntimeLangLogItem(
            id = "lang-stream-${entry.id}",
            timeLabel = entry.timeLabel,
            stageTag = "$langTag · ${entry.agentLabel}",
            message = Endpoint.redact(entry.message, apiKey),
            isActive = isLatest,
            isError = entry.isError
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
        state.gatewaySnapshot,
        state.providerConfig
    ) {
        buildDepartmentProgrammingLogs(state)
    }
    val runtimeLangLogs = remember(
        state.isRunning,
        state.mode,
        state.agents,
        state.departments,
        state.logs,
        state.services,
        state.auditLogs,
        state.deleteApprovals,
        state.controlServerReachable,
        state.watchdogRunning,
        state.isProbingServices,
        state.totalElapsedMs,
        state.gatewaySnapshot,
        state.providerConfig
    ) {
        buildDepartmentRuntimeLanguageLogs(state)
    }

    BoxWithConstraints(modifier = modifier.fillMaxWidth()) {
        // Samsung Galaxy Tab A9+ 5G:
        // - Kotak 6 Departemen terhubung seperti flowchart di bagian atas (3 kolom pada lanskap, 2 kolom pada potret).
        // - Log Pemrograman Berjalan + Log Bahasa Pemrograman yang Sedang Dijalankan tampil di bawah kotak flowchart.
        val flowchartColumns = when {
            isWide || maxWidth >= 980.dp -> 3
            maxWidth >= 660.dp -> 2
            else -> 1
        }
        val logsSideBySide = isWide || maxWidth >= 680.dp

        Column(
            modifier = Modifier
                .fillMaxSize()
                .verticalScroll(rememberScrollState()),
            verticalArrangement = Arrangement.spacedBy(12.dp)
        ) {
            DepartmentsFlowchartPane(
                orderedDepartments = orderedDepartments,
                columns = flowchartColumns,
                isRunning = state.isRunning,
                modifier = Modifier.fillMaxWidth()
            )

            if (logsSideBySide) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(12.dp),
                    verticalAlignment = Alignment.Top
                ) {
                    DepartmentProgrammingLogPanel(
                        state = state,
                        entries = programmingLogs,
                        onProbeAndHeal = onProbeAndHeal,
                        modifier = Modifier.weight(1f)
                    )
                    DepartmentRuntimeLanguageLogPanel(
                        state = state,
                        entries = runtimeLangLogs,
                        modifier = Modifier.weight(1f)
                    )
                }
            } else {
                DepartmentProgrammingLogPanel(
                    state = state,
                    entries = programmingLogs,
                    onProbeAndHeal = onProbeAndHeal,
                    modifier = Modifier.fillMaxWidth()
                )
                DepartmentRuntimeLanguageLogPanel(
                    state = state,
                    entries = runtimeLangLogs,
                    modifier = Modifier.fillMaxWidth()
                )
            }
        }
    }
}

@Composable
private fun DepartmentsFlowchartPane(
    orderedDepartments: List<DepartmentInfo>,
    columns: Int,
    isRunning: Boolean,
    modifier: Modifier = Modifier
) {
    val hasActiveNode = orderedDepartments.any { isDepartmentWorking(it) }

    Column(
        modifier = modifier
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
            Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                Text(
                    text = stringResource(R.string.section_departments),
                    color = StudioTextPrimary,
                    fontSize = 15.sp,
                    fontWeight = FontWeight.SemiBold
                )
                Text(
                    text = "Alur flowchart paralel 6 departemen tersinkron bersama agen Studio; log eksekusi & bahasa pemrograman tampil di bawah kotak.",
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

        if (columns > 1) {
            val rows = orderedDepartments.chunked(columns)
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .testTag("departments_flowchart_grid"),
                verticalArrangement = Arrangement.spacedBy(0.dp)
            ) {
                rows.forEachIndexed { rowIndex, rowItems ->
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .height(IntrinsicSize.Min),
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        rowItems.forEachIndexed { colIndex, dept ->
                            val globalIdx = rowIndex * columns + colIndex
                            DepartmentFlowNodeCard(
                                stepNumber = globalIdx + 1,
                                dept = dept,
                                modifier = Modifier
                                    .weight(1f)
                                    .fillMaxHeight()
                            )
                            if (colIndex < rowItems.lastIndex) {
                                val nextDept = rowItems[colIndex + 1]
                                HorizontalFlowConnector(
                                    active = isDepartmentWorking(dept) || isDepartmentWorking(nextDept),
                                    modifier = Modifier
                                        .width(24.dp)
                                        .height(24.dp)
                                )
                            }
                        }
                    }

                    if (rowIndex < rows.lastIndex) {
                        val lastInRow = rowItems.lastOrNull()
                        val firstInNextRow = rows[rowIndex + 1].firstOrNull()
                        val turnActive = (lastInRow != null && isDepartmentWorking(lastInRow)) ||
                            (firstInNextRow != null && isDepartmentWorking(firstInNextRow))
                        FlowchartStepReturnConnector(
                            columns = columns,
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
        val arrowLen = 5.5.dp.toPx()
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
            drawCircle(color = StudioYellowGlow, radius = 5.dp.toPx(), center = Offset(size.width * 0.42f, y))
            drawCircle(color = StudioYellowAccent, radius = 3.dp.toPx(), center = Offset(size.width * 0.42f, y))
        }
    }
}

@Composable
private fun FlowchartStepReturnConnector(
    columns: Int,
    active: Boolean,
    modifier: Modifier = Modifier
) {
    Canvas(modifier = modifier) {
        val lineColor = if (active) StudioYellowAccent else StudioBlueBright.copy(alpha = 0.58f)
        val strokePx = if (active) 2.2.dp.toPx() else 1.5.dp.toPx()
        val rightX = if (columns >= 3) size.width * 0.84f else size.width * 0.77f
        val leftX = if (columns >= 3) size.width * 0.16f else size.width * 0.23f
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
                .heightIn(min = 240.dp, max = 360.dp)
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
                    StreamTimelineRow(
                        timeLabel = entry.timeLabel,
                        stageTag = entry.stageTag,
                        message = entry.message,
                        isActive = entry.isActive,
                        isError = entry.isError,
                        isLast = idx == entries.lastIndex
                    )
                }
            }
        }
    }
}

@Composable
private fun DepartmentRuntimeLanguageLogPanel(
    state: AgenticStudioUiState,
    entries: List<RuntimeLangLogItem>,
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
            .testTag("department_runtime_lang_log_panel"),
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
                        .background(StudioYellowAccent)
                )
                Column(verticalArrangement = Arrangement.spacedBy(1.dp)) {
                    Text(
                        text = stringResource(R.string.section_runtime_lang_log),
                        color = StudioTextPrimary,
                        fontSize = 14.5.sp,
                        fontWeight = FontWeight.SemiBold
                    )
                    Text(
                        text = if (state.isRunning) {
                            "KOTLIN · PYTHON · SQL · HTTP (BERJALAN)"
                        } else {
                            "KOTLIN · PYTHON · SQL · C++/ARM64"
                        },
                        color = StudioYellowAccent,
                        fontSize = 11.sp,
                        fontFamily = JetBrainsMonoFontFamily
                    )
                }
            }

            Box(
                modifier = Modifier
                    .clip(RoundedCornerShape(999.dp))
                    .background(StudioPanelElevated)
                    .border(1.dp, StudioYellowAccent.copy(alpha = 0.55f), RoundedCornerShape(999.dp))
                    .padding(horizontal = 9.dp, vertical = 4.dp)
            ) {
                Text(
                    text = "${entries.size} runtime",
                    color = StudioYellowAccent,
                    fontSize = 10.5.sp,
                    fontFamily = JetBrainsMonoFontFamily,
                    fontWeight = FontWeight.Medium
                )
            }
        }

        Box(
            modifier = Modifier
                .fillMaxWidth()
                .heightIn(min = 240.dp, max = 360.dp)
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
                    StreamTimelineRow(
                        timeLabel = entry.timeLabel,
                        stageTag = entry.stageTag,
                        message = entry.message,
                        isActive = entry.isActive,
                        isError = entry.isError,
                        isLast = idx == entries.lastIndex
                    )
                }
            }
        }
    }
}

@Composable
private fun StreamTimelineRow(
    timeLabel: String,
    stageTag: String,
    message: String,
    isActive: Boolean,
    isError: Boolean,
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
                            isError -> StudioDangerSoft
                            isActive -> StudioYellowAccent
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
                .background(if (isError) StudioDangerBg else StudioPanelElevated)
                .border(
                    1.dp,
                    when {
                        isError -> StudioDangerBorder
                        isActive -> StudioYellowAccent.copy(alpha = 0.65f)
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
                    text = stageTag,
                    color = when {
                        isError -> StudioDangerSoft
                        isActive -> StudioYellowAccent
                        else -> StudioBlueBright
                    },
                    fontSize = 10.5.sp,
                    fontFamily = JetBrainsMonoFontFamily,
                    fontWeight = FontWeight.SemiBold,
                    modifier = Modifier.weight(1f)
                )
                Text(
                    text = timeLabel,
                    color = StudioTextSecondary,
                    fontSize = 10.sp,
                    fontFamily = JetBrainsMonoFontFamily
                )
            }
            Text(
                text = message,
                color = StudioTextPrimary,
                fontSize = 12.sp,
                fontFamily = JetBrainsMonoFontFamily,
                lineHeight = 16.sp
            )
        }
    }
}
