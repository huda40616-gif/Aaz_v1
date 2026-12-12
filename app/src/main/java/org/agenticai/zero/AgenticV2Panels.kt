package org.agenticai.zero

import android.content.Intent
import android.net.Uri

import androidx.compose.foundation.BorderStroke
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
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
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
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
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

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun ServicesAndAutoHealPanel(
    state: AgenticStudioUiState,
    onProbeAndHeal: () -> Unit,
    onSelectGatewayTarget: (GatewayRouteTarget) -> Unit = {},
    modifier: Modifier = Modifier
) {
    Column(
        modifier = modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(22.dp))
            .background(StudioPanelBg)
            .border(1.dp, StudioPanelBorder, RoundedCornerShape(22.dp))
            .padding(14.dp)
            .verticalScroll(rememberScrollState()),
        verticalArrangement = Arrangement.spacedBy(12.dp)
    ) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically
        ) {
            Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                Text(
                    text = stringResource(R.string.section_services),
                    color = StudioTextPrimary,
                    fontSize = 15.sp,
                    fontWeight = FontWeight.SemiBold
                )
                Text(
                    text = "Layanan: ${state.serviceState.label} | Watchdog: ${if (state.watchdogRunning) "AKTIF" else "SIAGA"} | Integritas: ${if (FastIntegrityBridge.isNativeActive()) "ARM64 NDK" else "JVM SHA-256"}",
                    color = StudioBlueBright,
                    fontSize = 11.sp,
                    fontFamily = JetBrainsMonoFontFamily
                )
            }
            Button(
                onClick = onProbeAndHeal,
                enabled = !state.isProbingServices,
                modifier = Modifier
                    .minimumInteractiveComponentSize()
                    .testTag("probe_and_heal_button"),
                shape = RoundedCornerShape(10.dp),
                colors = ButtonDefaults.buttonColors(
                    containerColor = StudioBlueMain,
                    contentColor = StudioTextPrimary
                ),
                contentPadding = PaddingValues(horizontal = 12.dp, vertical = 8.dp)
            ) {
                Text(
                    text = if (state.isProbingServices) "Memeriksa..." else stringResource(R.string.action_probe_heal),
                    fontSize = 12.sp,
                    fontWeight = FontWeight.SemiBold
                )
            }
        }

        Box(
            modifier = Modifier
                .fillMaxWidth()
                .clip(RoundedCornerShape(12.dp))
                .background(StudioPanelElevated)
                .border(1.dp, StudioPanelBorder, RoundedCornerShape(12.dp))
                .padding(12.dp)
        ) {
            Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                Text(
                    text = "Status nyata dari probe: Gateway v1 (3002) · FreeLLMAPI (3001) · llama.cpp (8080). Pemulihan layanan oleh Owner di Termux.",
                    color = StudioBlueBright,
                    fontSize = 11.sp,
                    fontFamily = JetBrainsMonoFontFamily,
                    lineHeight = 16.sp
                )
                Text(
                    text = Endpoint.redact(state.lastHealSummary, state.providerConfig.apiKey),
                    color = StudioTextPrimary,
                    fontSize = 12.sp,
                    lineHeight = 17.sp,
                    modifier = Modifier.testTag("auto_heal_summary_text")
                )
            }
        }

        GatewayStatusCard(state = state)

        RuntimeGatewayCard(
            state = state,
            onSelectTarget = onSelectGatewayTarget
        )

        FreeLlmSetupPanel()

        state.services.forEach { svc ->
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(12.dp))
                    .background(if (svc.healthy) StudioPanelElevated else StudioDangerBg)
                    .border(
                        1.dp,
                        if (svc.healthy) StudioPanelBorderStrong else StudioDangerBorder,
                        RoundedCornerShape(12.dp)
                    )
                    .padding(12.dp)
                    .testTag("service_card_${svc.serviceId}"),
                verticalArrangement = Arrangement.spacedBy(4.dp)
            ) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Text(
                        text = svc.label,
                        color = StudioTextPrimary,
                        fontSize = 14.sp,
                        fontWeight = FontWeight.SemiBold,
                        modifier = Modifier.weight(1f)
                    )
                    Text(
                        text = "${svc.statusLabel} (${svc.latencyMs} md | Heal: ${svc.autoHealCount})",
                        color = if (svc.healthy) StudioBlueBright else StudioDangerSoft,
                        fontSize = 11.sp,
                        fontFamily = JetBrainsMonoFontFamily
                    )
                }
                Text(
                    text = svc.endpoint,
                    color = StudioTextSecondary,
                    fontSize = 11.sp,
                    fontFamily = JetBrainsMonoFontFamily
                )
                if (svc.detail.isNotBlank()) {
                    Text(
                        text = SecretRedactor.redact(svc.detail),
                        color = StudioTextPrimary,
                        fontSize = 12.sp
                    )
                }
            }
        }

        Text(
            text = "Riwayat Tugas Gateway",
            color = StudioTextPrimary,
            fontSize = 14.sp,
            fontWeight = FontWeight.SemiBold
        )
        if (state.taskHistory.isEmpty()) {
            Text(
                text = "Belum ada tugas gateway tercatat. Jalankan tujuan di Studio; tugas Zero/Multi didaftarkan ke gateway dan riwayatnya tersimpan di perangkat.",
                color = StudioTextSecondary,
                fontSize = 12.sp
            )
        } else {
            state.taskHistory.take(15).forEach { item ->
                Column(
                    modifier = Modifier
                        .fillMaxWidth()
                        .clip(RoundedCornerShape(10.dp))
                        .background(StudioPanelElevated)
                        .border(1.dp, StudioPanelBorder, RoundedCornerShape(10.dp))
                        .padding(10.dp)
                        .testTag("gateway_task_history_${item.taskId.take(8)}"),
                    verticalArrangement = Arrangement.spacedBy(3.dp)
                ) {
                    Text(
                        text = "${item.status} · ${item.department} · ${item.mode} · ${item.taskId.take(8)}",
                        color = StudioBlueBright,
                        fontSize = 11.sp,
                        fontFamily = JetBrainsMonoFontFamily
                    )
                    Text(
                        text = SecretRedactor.redact(item.goal),
                        color = StudioTextPrimary,
                        fontSize = 12.sp
                    )
                    if (item.summary.isNotBlank()) {
                        Text(
                            text = SecretRedactor.redact(item.summary),
                            color = StudioTextSecondary,
                            fontSize = 12.sp
                        )
                    }
                }
            }
        }

        Text(
            text = stringResource(R.string.section_redacted_audit),
            color = StudioTextPrimary,
            fontSize = 14.sp,
            fontWeight = FontWeight.SemiBold
        )
        if (state.auditLogs.isEmpty()) {
            Text(
                text = "Belum ada entri audit di sesi ini. Semua kredensial otomatis disamarkan menjadi [REDACTED].",
                color = StudioTextSecondary,
                fontSize = 12.sp
            )
        } else {
            state.auditLogs.take(15).forEach { entry ->
                Column(
                    modifier = Modifier
                        .fillMaxWidth()
                        .clip(RoundedCornerShape(10.dp))
                        .background(StudioPanelElevated)
                        .border(1.dp, StudioPanelBorder, RoundedCornerShape(10.dp))
                        .padding(10.dp),
                    verticalArrangement = Arrangement.spacedBy(3.dp)
                ) {
                    Text(
                        text = "${entry.ts} | ${entry.component} | ${entry.action} -> ${entry.outcome}",
                        color = StudioBlueBright,
                        fontSize = 11.sp,
                        fontFamily = JetBrainsMonoFontFamily
                    )
                    Text(
                        text = Endpoint.redact(entry.details, state.providerConfig.apiKey),
                        color = StudioTextPrimary,
                        fontSize = 12.sp
                    )
                }
            }
        }
    }
}


/**
 * Panel setup AI di Studio: jalan pintas ke dashboard FreeLLMAPI lokal
 * untuk menambah API key provider gratis, plus cek status sederhana.
 * Tanpa key itu chat gagal error 503; panel ini tidak menyimpan key.
 */
@Composable
fun FreeLlmSetupPanel(modifier: Modifier = Modifier) {
    val context = LocalContext.current
    var aiStatus by remember {
        mutableStateOf("Status AI: belum dicek. Ketuk \"Cek Status AI\".")
    }
    var checking by remember { mutableStateOf(false) }
    var checkRequest by remember { mutableStateOf(0) }
    LaunchedEffect(checkRequest) {
        if (checkRequest > 0) {
            aiStatus = withContext(Dispatchers.IO) {
                FreeLlmSetup.checkStatusBlocking()
            }
            checking = false
        }
    }
    Column(
        modifier = modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(12.dp))
            .background(StudioPanelElevated)
            .border(1.dp, StudioPanelBorder, RoundedCornerShape(12.dp))
            .padding(12.dp)
            .testTag("freellm_setup_panel"),
        verticalArrangement = Arrangement.spacedBy(8.dp)
    ) {
        Text(
            text = "Setup AI (FreeLLMAPI)",
            color = StudioTextPrimary,
            fontSize = 14.sp,
            fontWeight = FontWeight.SemiBold
        )
        Text(
            text = FreeLlmSetup.INSTRUCTIONS,
            color = StudioTextSecondary,
            fontSize = 12.sp,
            lineHeight = 17.sp
        )
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Button(
                onClick = {
                    runCatching {
                        context.startActivity(
                            Intent(
                                Intent.ACTION_VIEW,
                                Uri.parse(FreeLlmSetup.DASHBOARD_URL)
                            ).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                        )
                    }.onFailure {
                        aiStatus = "Browser tidak bisa dibuka. Buka manual: " +
                            FreeLlmSetup.DASHBOARD_URL
                    }
                },
                modifier = Modifier
                    .minimumInteractiveComponentSize()
                    .testTag("open_freellm_dashboard_button"),
                shape = RoundedCornerShape(10.dp),
                colors = ButtonDefaults.buttonColors(
                    containerColor = StudioBlueMain,
                    contentColor = StudioTextPrimary
                ),
                contentPadding = PaddingValues(horizontal = 12.dp, vertical = 8.dp)
            ) {
                Text(
                    text = "Buka Dashboard FreeLLMAPI",
                    fontSize = 12.sp,
                    fontWeight = FontWeight.SemiBold
                )
            }
            OutlinedButton(
                onClick = {
                    checking = true
                    aiStatus = "Status AI: sedang memeriksa FreeLLMAPI..."
                    checkRequest += 1
                },
                enabled = !checking,
                modifier = Modifier
                    .minimumInteractiveComponentSize()
                    .testTag("check_ai_status_button"),
                shape = RoundedCornerShape(10.dp),
                contentPadding = PaddingValues(horizontal = 12.dp, vertical = 8.dp)
            ) {
                Text(
                    text = if (checking) "Memeriksa..." else "Cek Status AI",
                    fontSize = 12.sp,
                    fontWeight = FontWeight.SemiBold
                )
            }
        }
        Text(
            text = aiStatus,
            color = StudioTextPrimary,
            fontSize = 12.sp,
            lineHeight = 17.sp,
            modifier = Modifier.testTag("ai_status_text")
        )
    }
}

/** Panel status Gateway/FreeLLMAPI/llama/model/perangkat dari probe nyata. */
@Composable
private fun GatewayStatusCard(
    state: AgenticStudioUiState,
    modifier: Modifier = Modifier
) {
    val panel = state.gatewayPanel
    Column(
        modifier = modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(12.dp))
            .background(StudioPanelElevated)
            .border(1.dp, StudioPanelBorder, RoundedCornerShape(12.dp))
            .padding(12.dp)
            .testTag("gateway_status_card"),
        verticalArrangement = Arrangement.spacedBy(5.dp)
    ) {
        Text(
            text = "Gateway & Perangkat",
            color = StudioTextPrimary,
            fontSize = 14.sp,
            fontWeight = FontWeight.SemiBold
        )
        Text(
            text = "Gateway v1 (3002): ${panel.gatewayLabel} · FreeLLMAPI (3001): " +
                "${panel.freeLlmLabel} · llama.cpp (8080): ${panel.llamaLabel}",
            color = StudioBlueBright,
            fontSize = 12.sp,
            fontFamily = JetBrainsMonoFontFamily,
            lineHeight = 17.sp
        )
        Text(
            text = "Model: ${panel.modelLabel} · Approval menunggu: ${panel.pendingApprovals}" +
                if (panel.lastTaskLabel.isNotBlank()) " · ${panel.lastTaskLabel}" else "",
            color = StudioTextPrimary,
            fontSize = 12.sp
        )
        Text(
            text = SecretRedactor.redact(panel.gatewayDetail),
            color = StudioTextSecondary,
            fontSize = 12.sp
        )
        Text(
            text = (if (panel.deviceRegistered) "Perangkat: TERDAFTAR. " else "Perangkat: BELUM terdaftar. ") +
                SecretRedactor.redact(panel.deviceDetail),
            color = if (panel.deviceRegistered) StudioTextPrimary else StudioDangerSoft,
            fontSize = 12.sp,
            modifier = Modifier.testTag("gateway_device_status_text")
        )
        val notice = state.gatewayNotice
        if (!notice.isNullOrBlank()) {
            Text(
                text = SecretRedactor.redact(notice),
                color = StudioDangerSoft,
                fontSize = 12.sp,
                modifier = Modifier.testTag("gateway_notice_text")
            )
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun RuntimeGatewayCard(
    state: AgenticStudioUiState,
    onSelectTarget: (GatewayRouteTarget) -> Unit
) {
    val snapshot = state.gatewaySnapshot
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(16.dp))
            .background(StudioPanelElevated)
            .border(1.dp, StudioPanelBorderStrong, RoundedCornerShape(16.dp))
            .padding(12.dp)
            .testTag("runtime_gateway_card"),
        verticalArrangement = Arrangement.spacedBy(8.dp)
    ) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically
        ) {
            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                modifier = Modifier.weight(1f)
            ) {
                Box(
                    modifier = Modifier
                        .size(8.dp)
                        .clip(CircleShape)
                        .background(StudioYellowAccent)
                )
                Text(
                    text = "Runtime Gateway (CRUSH · OpenCode · Termux)",
                    color = StudioTextPrimary,
                    fontSize = 13.5.sp,
                    fontWeight = FontWeight.SemiBold
                )
            }
            Text(
                text = "${snapshot.onlineCount}/${snapshot.workers.size} siap",
                color = StudioYellowAccent,
                fontSize = 11.sp,
                fontFamily = JetBrainsMonoFontFamily,
                fontWeight = FontWeight.Medium
            )
        }

        Text(
            text = snapshot.summaryText() + if (state.lastWorkerUsed.isNotBlank()) {
                " | Terakhir: ${state.lastWorkerUsed}"
            } else {
                ""
            },
            color = StudioBlueBright,
            fontSize = 11.sp,
            fontFamily = JetBrainsMonoFontFamily,
            lineHeight = 15.sp,
            modifier = Modifier.testTag("runtime_gateway_summary")
        )

        Row(
            modifier = Modifier
                .fillMaxWidth()
                .horizontalScroll(rememberScrollState()),
            horizontalArrangement = Arrangement.spacedBy(6.dp)
        ) {
            GatewayRouteTarget.entries.forEach { target ->
                val selected = state.providerConfig.gatewayRouteTarget == target
                Box(
                    modifier = Modifier
                        .minimumInteractiveComponentSize()
                        .clip(RoundedCornerShape(10.dp))
                        .background(if (selected) StudioBlueMain else StudioPanelBg)
                        .border(
                            1.dp,
                            if (selected) StudioYellowAccent else StudioPanelBorder,
                            RoundedCornerShape(10.dp)
                        )
                        .clickable(enabled = !state.isRunning) { onSelectTarget(target) }
                        .padding(horizontal = 10.dp, vertical = 7.dp)
                        .testTag("gateway_target_${target.wireId}"),
                    contentAlignment = Alignment.Center
                ) {
                    Text(
                        text = target.shortLabel,
                        color = if (selected) StudioTextPrimary else StudioTextSecondary,
                        fontSize = 11.5.sp,
                        fontWeight = if (selected) FontWeight.SemiBold else FontWeight.Medium
                    )
                }
            }
        }

        FlowRow(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(6.dp),
            verticalArrangement = Arrangement.spacedBy(6.dp)
        ) {
            snapshot.workers.forEach { worker ->
                val badgeColor = when (worker.availability) {
                    WorkerAvailability.ONLINE -> StudioYellowAccent
                    WorkerAvailability.STANDBY -> StudioBlueBright
                    WorkerAvailability.OFFLINE -> StudioDangerSoft
                    WorkerAvailability.DISABLED -> StudioTextSecondary
                }
                Row(
                    modifier = Modifier
                        .clip(RoundedCornerShape(10.dp))
                        .background(StudioPanelBg)
                        .border(1.dp, StudioPanelBorder, RoundedCornerShape(10.dp))
                        .padding(horizontal = 9.dp, vertical = 6.dp)
                        .testTag("worker_adapter_card_${worker.workerId}"),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(6.dp)
                ) {
                    Box(
                        modifier = Modifier
                            .size(7.dp)
                            .clip(CircleShape)
                            .background(badgeColor)
                    )
                    Text(
                        text = "${worker.displayName}: ${worker.availability.label}",
                        color = StudioTextPrimary,
                        fontSize = 11.sp,
                        fontFamily = JetBrainsMonoFontFamily
                    )
                }
            }
        }
    }
}

@Composable
fun DeleteApprovalGatePanel(
    state: AgenticStudioUiState,
    onPathChange: (String) -> Unit,
    onReasonChange: (String) -> Unit,
    onProposeDelete: () -> Unit,
    onApprove: (String) -> Unit,
    onReject: (String) -> Unit,
    onExecuteApproved: (String) -> Unit,
    onDecideGatewayApproval: (String, Boolean) -> Unit = { _, _ -> },
    modifier: Modifier = Modifier
) {
    Column(
        modifier = modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(22.dp))
            .background(StudioPanelBg)
            .border(1.dp, StudioPanelBorder, RoundedCornerShape(22.dp))
            .padding(14.dp)
            .verticalScroll(rememberScrollState()),
        verticalArrangement = Arrangement.spacedBy(12.dp)
    ) {
        Text(
            text = stringResource(R.string.section_delete_gate),
            color = StudioTextPrimary,
            fontSize = 15.sp,
            fontWeight = FontWeight.SemiBold
        )
        Box(
            modifier = Modifier
                .fillMaxWidth()
                .clip(RoundedCornerShape(12.dp))
                .background(StudioDangerBg)
                .border(1.dp, StudioDangerBorder, RoundedCornerShape(12.dp))
                .padding(10.dp)
        ) {
            Text(
                text = "Aturan Keras: Agen dilarang menghapus berkas, folder, atau data secara otomatis. Usulan masuk gateway sebagai task WAITING_APPROVAL; gateway tidak mengeksekusi penghapusan bahkan setelah disetujui.",
                color = StudioDangerSoft,
                fontSize = 12.sp,
                lineHeight = 17.sp,
                modifier = Modifier.testTag("delete_gate_policy_banner")
            )
        }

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
                text = "Ajukan Permintaan Penghapusan (Simulasi / Uji Gerbang)",
                color = StudioBlueBright,
                fontSize = 13.sp,
                fontWeight = FontWeight.SemiBold
            )
            StudioCompactField(
                value = state.deletePathInput,
                onValueChange = onPathChange,
                placeholder = "Jalur berkas target (mis. workspace/sementara.tmp)",
                enabled = true,
                tag = "delete_path_input"
            )
            StudioCompactField(
                value = state.deleteReasonInput,
                onValueChange = onReasonChange,
                placeholder = "Alasan penghapusan",
                enabled = true,
                tag = "delete_reason_input"
            )
            OutlinedButton(
                onClick = onProposeDelete,
                modifier = Modifier
                    .fillMaxWidth()
                    .minimumInteractiveComponentSize()
                    .testTag("propose_delete_button"),
                shape = RoundedCornerShape(10.dp),
                border = BorderStroke(1.dp, StudioPanelBorderStrong),
                colors = ButtonDefaults.outlinedButtonColors(contentColor = StudioBlueBright)
            ) {
                Text(
                    text = "Ajukan ke Antrean Persetujuan Owner",
                    fontSize = 12.sp,
                    fontWeight = FontWeight.Medium
                )
            }
        }


        Text(
            text = "Approval Center (Gateway)",
            color = StudioTextPrimary,
            fontSize = 14.sp,
            fontWeight = FontWeight.SemiBold
        )
        if (state.gatewayApprovals.isEmpty()) {
            Text(
                text = "Tidak ada approval gateway yang menunggu. Periksa Layanan untuk menyegarkan dari gateway.",
                color = StudioTextSecondary,
                fontSize = 12.sp,
                modifier = Modifier.testTag("empty_gateway_approvals_text")
            )
        } else {
            state.gatewayApprovals.forEach { approval ->
                Column(
                    modifier = Modifier
                        .fillMaxWidth()
                        .clip(RoundedCornerShape(12.dp))
                        .background(StudioDangerBg)
                        .border(1.dp, StudioDangerBorder, RoundedCornerShape(12.dp))
                        .padding(12.dp)
                        .testTag("gateway_approval_card_${approval.id.take(8)}"),
                    verticalArrangement = Arrangement.spacedBy(6.dp)
                ) {
                    Text(
                        text = "${approval.actionType} \u00b7 risiko ${approval.risk} \u00b7 Rp${approval.costIdr}",
                        color = StudioTextPrimary,
                        fontSize = 13.sp,
                        fontFamily = JetBrainsMonoFontFamily,
                        fontWeight = FontWeight.SemiBold
                    )
                    if (approval.targetPath.isNotBlank()) {
                        Text(
                            text = "Target: ${SecretRedactor.redact(approval.targetPath)}",
                            color = StudioTextSecondary,
                            fontSize = 12.sp
                        )
                    }
                    Text(
                        text = SecretRedactor.redact(approval.reason),
                        color = StudioTextSecondary,
                        fontSize = 12.sp
                    )
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(8.dp, Alignment.End)
                    ) {
                        OutlinedButton(
                            onClick = { onDecideGatewayApproval(approval.id, false) },
                            modifier = Modifier
                                .minimumInteractiveComponentSize()
                                .testTag("reject_gateway_approval_${approval.id.take(8)}"),
                            shape = RoundedCornerShape(10.dp),
                            border = BorderStroke(1.dp, StudioDangerBorder),
                            colors = ButtonDefaults.outlinedButtonColors(contentColor = StudioDangerSoft),
                            contentPadding = PaddingValues(horizontal = 12.dp, vertical = 6.dp)
                        ) {
                            Text(text = stringResource(R.string.action_reject), fontSize = 12.sp)
                        }
                        Button(
                            onClick = { onDecideGatewayApproval(approval.id, true) },
                            modifier = Modifier
                                .minimumInteractiveComponentSize()
                                .testTag("approve_gateway_approval_${approval.id.take(8)}"),
                            shape = RoundedCornerShape(10.dp),
                            colors = ButtonDefaults.buttonColors(
                                containerColor = StudioBlueMain,
                                contentColor = StudioTextPrimary
                            ),
                            contentPadding = PaddingValues(horizontal = 12.dp, vertical = 6.dp)
                        ) {
                            Text(text = stringResource(R.string.action_approve), fontSize = 12.sp)
                        }
                    }
                }
            }
        }

        if (state.deleteApprovals.isEmpty()) {
            Text(
                text = "Tidak ada permintaan penghapusan yang menunggu persetujuan Owner.",
                color = StudioTextSecondary,
                fontSize = 13.sp,
                modifier = Modifier.testTag("empty_delete_approvals_text")
            )
        } else {
            state.deleteApprovals.forEach { item ->
                val isPending = item.status == DeleteApprovalStatus.PENDING_OWNER_APPROVAL
                val isApproved = item.status == DeleteApprovalStatus.APPROVED
                Column(
                    modifier = Modifier
                        .fillMaxWidth()
                        .clip(RoundedCornerShape(12.dp))
                        .background(if (isPending) StudioDangerBg else StudioPanelElevated)
                        .border(
                            1.dp,
                            if (isPending) StudioDangerBorder else StudioPanelBorder,
                            RoundedCornerShape(12.dp)
                        )
                        .padding(12.dp)
                        .testTag("delete_approval_card_${item.requestId}"),
                    verticalArrangement = Arrangement.spacedBy(6.dp)
                ) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Text(
                            text = item.targetPath,
                            color = StudioTextPrimary,
                            fontSize = 13.sp,
                            fontFamily = JetBrainsMonoFontFamily,
                            fontWeight = FontWeight.SemiBold,
                            modifier = Modifier.weight(1f)
                        )
                        Text(
                            text = item.status.label,
                            color = if (isPending) StudioDangerSoft else StudioBlueBright,
                            fontSize = 11.sp,
                            fontFamily = JetBrainsMonoFontFamily
                        )
                    }
                    Text(
                        text = "Alasan: ${SecretRedactor.redact(item.reason)} | Pengusul: ${item.requestedBy}",
                        color = StudioTextSecondary,
                        fontSize = 12.sp
                    )
                    if (isPending) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.spacedBy(8.dp, Alignment.End)
                        ) {
                            OutlinedButton(
                                onClick = { onReject(item.requestId) },
                                modifier = Modifier
                                    .minimumInteractiveComponentSize()
                                    .testTag("reject_delete_${item.requestId}"),
                                shape = RoundedCornerShape(10.dp),
                                border = BorderStroke(1.dp, StudioDangerBorder),
                                colors = ButtonDefaults.outlinedButtonColors(contentColor = StudioDangerSoft),
                                contentPadding = PaddingValues(horizontal = 12.dp, vertical = 6.dp)
                            ) {
                                Text(text = stringResource(R.string.action_reject), fontSize = 12.sp)
                            }
                            Button(
                                onClick = { onApprove(item.requestId) },
                                modifier = Modifier
                                    .minimumInteractiveComponentSize()
                                    .testTag("approve_delete_${item.requestId}"),
                                shape = RoundedCornerShape(10.dp),
                                colors = ButtonDefaults.buttonColors(
                                    containerColor = StudioBlueMain,
                                    contentColor = StudioTextPrimary
                                ),
                                contentPadding = PaddingValues(horizontal = 12.dp, vertical = 6.dp)
                            ) {
                                Text(text = stringResource(R.string.action_approve), fontSize = 12.sp)
                            }
                        }
                    } else if (isApproved) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.End
                        ) {
                            Button(
                                onClick = { onExecuteApproved(item.requestId) },
                                modifier = Modifier
                                    .minimumInteractiveComponentSize()
                                    .testTag("execute_delete_${item.requestId}"),
                                shape = RoundedCornerShape(10.dp),
                                colors = ButtonDefaults.buttonColors(
                                    containerColor = StudioDangerBg,
                                    contentColor = StudioDangerSoft
                                ),
                                border = BorderStroke(1.dp, StudioDangerBorder),
                                contentPadding = PaddingValues(horizontal = 12.dp, vertical = 6.dp)
                            ) {
                                Text(text = stringResource(R.string.action_execute_delete), fontSize = 12.sp)
                            }
                        }
                    }
                }
            }
        }
    }
}
