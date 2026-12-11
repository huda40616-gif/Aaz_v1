package org.agenticai.zero

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.material3.minimumInteractiveComponentSize
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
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

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun DepartmentsOverviewPanel(
    departments: List<DepartmentInfo>,
    isWide: Boolean,
    modifier: Modifier = Modifier
) {
    Column(
        modifier = modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(16.dp))
            .background(StudioPanelBg)
            .border(1.dp, StudioPanelBorder, RoundedCornerShape(16.dp))
            .padding(14.dp)
            .verticalScroll(rememberScrollState()),
        verticalArrangement = Arrangement.spacedBy(12.dp)
    ) {
        Text(
            text = stringResource(R.string.section_departments),
            color = StudioTextPrimary,
            fontSize = 15.sp,
            fontWeight = FontWeight.SemiBold
        )
        Text(
            text = "Enam departemen bekerja paralel dan saling sinkron bersama agen Studio tanpa mengubah fondasi v1.",
            color = StudioTextSecondary,
            fontSize = 12.sp,
            lineHeight = 17.sp
        )

        FlowRow(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(10.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp)
        ) {
            departments.forEach { dept ->
                val isError = dept.lastError.isNotBlank() || dept.statusLabel.equals("gagal", ignoreCase = true)
                val isWorking = dept.statusLabel.equals("bekerja", ignoreCase = true) ||
                    dept.statusLabel.equals("pemulihan", ignoreCase = true)
                Column(
                    modifier = Modifier
                        .then(
                            if (isWide) Modifier.widthIn(min = 260.dp, max = 420.dp)
                            else Modifier.fillMaxWidth()
                        )
                        .clip(RoundedCornerShape(12.dp))
                        .background(StudioPanelElevated)
                        .border(
                            1.dp,
                            when {
                                isError -> StudioDangerBorder
                                isWorking -> StudioBlueBright
                                else -> StudioPanelBorder
                            },
                            RoundedCornerShape(12.dp)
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
                        Text(
                            text = dept.displayName,
                            color = StudioTextPrimary,
                            fontSize = 14.sp,
                            fontWeight = FontWeight.SemiBold,
                            modifier = Modifier.weight(1f)
                        )
                        Text(
                            text = dept.statusLabel.uppercase(),
                            color = if (isError) StudioDangerSoft else StudioBlueBright,
                            fontSize = 11.sp,
                            fontFamily = JetBrainsMonoFontFamily,
                            fontWeight = FontWeight.Medium
                        )
                    }
                    Text(
                        text = "Pemetaan Agen: ${dept.mappedAgents}",
                        color = StudioTextSecondary,
                        fontSize = 12.sp
                    )
                    if (dept.currentTask.isNotBlank()) {
                        Text(
                            text = "Tugas Aktif: ${SecretRedactor.redact(dept.currentTask)}",
                            color = StudioTextPrimary,
                            fontSize = 12.sp,
                            lineHeight = 17.sp
                        )
                    }
                    if (dept.lastError.isNotBlank()) {
                        Text(
                            text = "Catatan Galat: ${SecretRedactor.redact(dept.lastError)}",
                            color = StudioDangerSoft,
                            fontSize = 12.sp,
                            lineHeight = 17.sp
                        )
                    }
                }
            }
        }
    }
}

@Composable
fun ServicesAndAutoHealPanel(
    state: AgenticStudioUiState,
    onProbeAndHeal: () -> Unit,
    modifier: Modifier = Modifier
) {
    Column(
        modifier = modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(16.dp))
            .background(StudioPanelBg)
            .border(1.dp, StudioPanelBorder, RoundedCornerShape(16.dp))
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
                    text = "Alur Pemulihan Aman: Health Monitor -> Self Repair -> Backup -> Working Copy -> Test -> Commit/Rollback",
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

@Composable
fun DeleteApprovalGatePanel(
    state: AgenticStudioUiState,
    onPathChange: (String) -> Unit,
    onReasonChange: (String) -> Unit,
    onProposeDelete: () -> Unit,
    onApprove: (String) -> Unit,
    onReject: (String) -> Unit,
    onExecuteApproved: (String) -> Unit,
    modifier: Modifier = Modifier
) {
    Column(
        modifier = modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(16.dp))
            .background(StudioPanelBg)
            .border(1.dp, StudioPanelBorder, RoundedCornerShape(16.dp))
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
                text = "Aturan Keras: Agen dilarang menghapus berkas, folder, atau data secara otomatis. Setiap usulan ditahan pada status PENDING_OWNER_APPROVAL hingga Owner menyetujui.",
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
