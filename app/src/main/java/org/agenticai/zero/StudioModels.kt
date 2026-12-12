package org.agenticai.zero

import java.util.Locale
import org.json.JSONArray
import org.json.JSONObject

enum class StudioMode(val wireValue: String, val label: String) {
    ZERO("zero", "Zero agent"),
    MULTI("multi", "Multi agent")
}

enum class StudioTab(val title: String) {
    STUDIO("Studio"),
    DEPARTMENTS("6 Departemen"),
    SERVICES_HEAL("Layanan & Heal"),
    DELETE_GATE("Gerbang Hapus")
}

enum class AgentStatus(val label: String) {
    SIAP("siap"),
    BEKERJA("bekerja"),
    SELESAI("selesai"),
    GAGAL("gagal"),
    NONAKTIF("nonaktif");

    companion object {
        fun fromWire(value: String?): AgentStatus {
            val normalized = value?.trim()?.lowercase(Locale.ROOT).orEmpty()
            return entries.firstOrNull { it.label == normalized } ?: SIAP
        }
    }
}

enum class DeleteApprovalStatus(val label: String) {
    PENDING_OWNER_APPROVAL("Menunggu Izin Owner"),
    APPROVED("Disetujui Owner"),
    REJECTED("Ditolak"),
    EXECUTED("Dieksekusi"),
    CANCELLED("Dibatalkan");

    companion object {
        fun fromWire(value: String?): DeleteApprovalStatus {
            val upper = value?.trim()?.uppercase(Locale.ROOT).orEmpty()
            return entries.firstOrNull { it.name == upper } ?: PENDING_OWNER_APPROVAL
        }
    }
}

enum class HeaderBadgeKind {
    READY,
    RUNNING,
    DONE,
    ABORTED,
    ERROR
}

data class AgentProfile(
    val id: String,
    val name: String,
    val role: String,
    val builtin: Boolean,
    val active: Boolean = true,
    val status: AgentStatus = if (active) AgentStatus.SIAP else AgentStatus.NONAKTIF,
    val elapsedMs: Long = 0L,
    val workStartEpochMs: Long = 0L
) {
    fun currentElapsedMs(nowEpochMs: Long): Long {
        return if (status == AgentStatus.BEKERJA && workStartEpochMs > 0L) {
            elapsedMs + maxOf(0L, nowEpochMs - workStartEpochMs)
        } else {
            elapsedMs
        }
    }
}

data class DepartmentInfo(
    val id: String,
    val displayName: String,
    val mappedAgents: String,
    val statusLabel: String = "siap",
    val currentTask: String = "",
    val lastError: String = ""
)

data class ServiceStatusEntry(
    val serviceId: String,
    val label: String,
    val endpoint: String,
    val healthy: Boolean,
    val statusLabel: String,
    val latencyMs: Long = 0L,
    val autoHealCount: Int = 0,
    val detail: String = ""
)

data class DeleteApprovalUiItem(
    val requestId: String,
    val targetPath: String,
    val reason: String,
    val requestedBy: String,
    val status: DeleteApprovalStatus,
    val createdAt: String = ""
)

data class AuditLogUiEntry(
    val id: String,
    val ts: String,
    val component: String,
    val action: String,
    val outcome: String,
    val details: String
)

data class TimelineLogEntry(
    val id: String,
    val timeLabel: String,
    val agentLabel: String,
    val message: String,
    val isError: Boolean = false
)

data class StepOutputChip(
    val stepIndex: Int,
    val agentName: String,
    val task: String,
    val output: String,
    val durationMs: Long
)

data class PlannedAgentStep(
    val agent: AgentProfile,
    val task: String
)

data class BridgeDaemonStatus(
    val status: String = "idle",
    val mode: String? = null,
    val step: String = "menunggu",
    val ts: String = "",
    val proxyHealthy: Boolean = false,
    val available: Boolean = false
)

/**
 * Panel status nyata dari health check: Gateway v1 (3002), FreeLLMAPI
 * (3001), llama.cpp (8080), model, dan perangkat terdaftar. Label hanya
 * HEALTHY/DEGRADED/OFFLINE/UNKNOWN sesuai bukti probe terakhir.
 */
data class GatewayPanelState(
    val gatewayLabel: String = "UNKNOWN",
    val gatewayDetail: String = "Belum dicek. Ketuk Periksa Layanan.",
    val freeLlmLabel: String = "UNKNOWN",
    val llamaLabel: String = "UNKNOWN",
    val modelLabel: String = "auto",
    val deviceRegistered: Boolean = false,
    val deviceDetail: String = "Perangkat belum terdaftar di gateway.",
    val pendingApprovals: Int = 0,
    val lastTaskLabel: String = ""
)

data class AgenticStudioUiState(
    val activeTab: StudioTab = StudioTab.STUDIO,
    val mode: StudioMode = StudioMode.MULTI,
    val hasStoragePermission: Boolean = false,
    val headerStatusText: String = "Siap",
    val headerBadgeKind: HeaderBadgeKind = HeaderBadgeKind.READY,
    val headerFeedback: String? = null,
    val headerFeedbackIsError: Boolean = false,
    val isRunning: Boolean = false,
    val isRefreshing: Boolean = false,
    val isProbingServices: Boolean = false,
    val goalInput: String = "",
    val newAgentNameInput: String = "",
    val newAgentRoleInput: String = "",
    val agents: List<AgentProfile> = StudioDefaults.defaultAgents(),
    val departments: List<DepartmentInfo> = StudioDefaults.defaultDepartments(),
    val services: List<ServiceStatusEntry> = StudioDefaults.defaultServiceEntries(),
    val deleteApprovals: List<DeleteApprovalUiItem> = emptyList(),
    val auditLogs: List<AuditLogUiEntry> = emptyList(),
    val controlServerReachable: Boolean = false,
    val autoHealActive: Boolean = true,
    val watchdogRunning: Boolean = false,
    val serviceState: ServiceState = ServiceState.UNKNOWN,
    val lastHealSummary: String = "Pemantauan otonom aktif. Memeriksa layanan lokal secara otomatis.",
    val deletePathInput: String = "",
    val deleteReasonInput: String = "",
    val logs: List<TimelineLogEntry> = emptyList(),
    val stepChips: List<StepOutputChip> = emptyList(),
    val resultText: String = "",
    val resultSourceLabel: String = "direct-http",
    val usedFallbackNotice: String? = null,
    val copyFeedback: String? = null,
    val copyFeedbackIsError: Boolean = false,
    val totalElapsedMs: Long = 0L,
    val activeRunId: String? = null,
    val daemonStatus: BridgeDaemonStatus = BridgeDaemonStatus(),
    val bridgeDirPath: String = GuidedBridgeConstants.SHARED_DIR_PATH,
    val providerConfig: AiProviderConfig = AiProviderConfig(),
    val gatewaySnapshot: RuntimeGatewaySnapshot = RuntimeGatewaySnapshot(),
    val lastWorkerUsed: String = "",
    val showProviderDialog: Boolean = false,
    val gatewayPanel: GatewayPanelState = GatewayPanelState(),
    val gatewayApprovals: List<GatewayApprovalInfo> = emptyList(),
    val taskHistory: List<GatewayTaskHistoryItem> = emptyList(),
    val gatewayNotice: String? = null
) {
    val pendingDeleteCount: Int
        get() = deleteApprovals.count {
            it.status == DeleteApprovalStatus.PENDING_OWNER_APPROVAL ||
                it.status == DeleteApprovalStatus.APPROVED
        }
}

object StudioDefaults {
    fun defaultAgents(): List<AgentProfile> = listOf(
        AgentProfile(
            id = "builtin-perencana",
            name = "Perencana",
            role = "Memecah tujuan utama menjadi langkah kerja terstruktur maksimal lima langkah.",
            builtin = true
        ),
        AgentProfile(
            id = "builtin-peneliti",
            name = "Peneliti",
            role = "Mengumpulkan fakta, konteks penting, dan sudut pandang relevan untuk tugas.",
            builtin = true
        ),
        AgentProfile(
            id = "builtin-penulis",
            name = "Penulis",
            role = "Menyusun draf jawaban yang jelas, runtut, dan mudah dipahami.",
            builtin = true
        ),
        AgentProfile(
            id = "builtin-pengkritik",
            name = "Pengkritik",
            role = "Memeriksa akurasi, kelengkapan, dan potensi kelemahan lalu menyempurnakan hasil.",
            builtin = true
        )
    )

    fun defaultDepartments(): List<DepartmentInfo> = listOf(
        DepartmentInfo(
            id = "research",
            displayName = "Research & Intelligence",
            mappedAgents = "Peneliti / Researcher"
        ),
        DepartmentInfo(
            id = "planning",
            displayName = "Planning & Strategy",
            mappedAgents = "Perencana / Planner"
        ),
        DepartmentInfo(
            id = "development",
            displayName = "Development & Engineering",
            mappedAgents = "Penulis / Coder & Builder"
        ),
        DepartmentInfo(
            id = "operations",
            displayName = "Operations & Infrastructure",
            mappedAgents = "Watchdog / Self-Heal & Bridge"
        ),
        DepartmentInfo(
            id = "business",
            displayName = "Business & Finance",
            mappedAgents = "Router Kuota & Efisiensi Model"
        ),
        DepartmentInfo(
            id = "quality",
            displayName = "Quality & Governance",
            mappedAgents = "Pengkritik / Reviewer & Gerbang Hapus"
        )
    )

    fun defaultServiceEntries(): List<ServiceStatusEntry> = listOf(
        ServiceStatusEntry(
            serviceId = "freellmapi",
            label = "FreeLLMAPI (Primary)",
            endpoint = AiProviderConfig.DEFAULT_ENDPOINT,
            healthy = false,
            statusLabel = "MENUNGGU",
            detail = "Menunggu pemeriksaan awal"
        ),
        ServiceStatusEntry(
            serviceId = "aaz_crush",
            label = "AAZ-CRUSH Adapter (Worker)",
            endpoint = AiProviderConfig.DEFAULT_CRUSH_ENDPOINT,
            healthy = false,
            statusLabel = "SIAGA",
            detail = "Worker CRUSH opsional; Studio tetap berjalan bila offline"
        ),
        ServiceStatusEntry(
            serviceId = "aaz_opencode",
            label = "AAZ-OpenCode Adapter (Worker)",
            endpoint = AiProviderConfig.DEFAULT_OPENCODE_ENDPOINT,
            healthy = false,
            statusLabel = "SIAGA",
            detail = "Worker OpenCode + Bridge Termux opsional; tahan-offline"
        ),
        ServiceStatusEntry(
            serviceId = "gateway_v1",
            label = "Gateway AAZ v1 (3002)",
            endpoint = "${AiProviderConfig.DEFAULT_CONTROL_BASE_URL}/v1/health",
            healthy = false,
            statusLabel = "UNKNOWN",
            detail = "Menunggu pemeriksaan awal"
        ),
        ServiceStatusEntry(
            serviceId = "llama_cpp",
            label = "llama.cpp (Fallback Offline)",
            endpoint = AiProviderConfig.DEFAULT_LLAMA_FALLBACK_ENDPOINT,
            healthy = false,
            statusLabel = "OPSIONAL",
            detail = "Siaga sebagai cadangan offline lokal"
        )
    )

    fun defaultWorkerAdapters(): List<WorkerAdapterState> = listOf(
        WorkerAdapterState(
            workerId = "freellmapi",
            displayName = "FreeLLMAPI",
            adapterType = "HTTP Primary",
            endpoint = AiProviderConfig.DEFAULT_ENDPOINT,
            enabled = true,
            healthy = false,
            availability = WorkerAvailability.OFFLINE,
            detail = "Menunggu probe gateway",
            capabilities = listOf("chat", "auto-router", "free-tier")
        ),
        WorkerAdapterState(
            workerId = "aaz_crush",
            displayName = "AAZ-CRUSH",
            adapterType = "CRUSH Adapter",
            endpoint = AiProviderConfig.DEFAULT_CRUSH_ENDPOINT,
            enabled = true,
            healthy = false,
            availability = WorkerAvailability.OFFLINE,
            detail = "Worker opsional (tahan-offline)",
            capabilities = listOf("code-edit", "cli-tools", "refactor")
        ),
        WorkerAdapterState(
            workerId = "aaz_opencode",
            displayName = "AAZ-OpenCode",
            adapterType = "OpenCode Adapter",
            endpoint = AiProviderConfig.DEFAULT_OPENCODE_ENDPOINT,
            enabled = true,
            healthy = false,
            availability = WorkerAvailability.STANDBY,
            detail = "Siaga via HTTP :4096 atau Termux bridge_daemon.py",
            capabilities = listOf("opencode-run", "multi-agent", "termux-ipc")
        ),
        WorkerAdapterState(
            workerId = "llama_cpp",
            displayName = "llama.cpp",
            adapterType = "Offline Local",
            endpoint = AiProviderConfig.DEFAULT_LLAMA_FALLBACK_ENDPOINT,
            enabled = true,
            healthy = false,
            availability = WorkerAvailability.OFFLINE,
            detail = "Cadangan GGUF lokal ARM64",
            capabilities = listOf("offline-gguf", "arm64")
        ),
        WorkerAdapterState(
            workerId = "gateway_v1",
            displayName = "Gateway AAZ v1",
            adapterType = "Gateway v1 API (Bearer)",
            endpoint = "${AiProviderConfig.DEFAULT_CONTROL_BASE_URL}/v1/health",
            enabled = true,
            healthy = false,
            availability = WorkerAvailability.OFFLINE,
            detail = "Governance tugas/approval/audit 127.0.0.1:3002",
            capabilities = listOf("tasks", "approvals", "audit", "device")
        ),
        WorkerAdapterState(
            workerId = "termux_bridge",
            displayName = "Termux Bridge",
            adapterType = "File IPC",
            endpoint = GuidedBridgeConstants.SHARED_DIR_PATH,
            enabled = true,
            healthy = false,
            availability = WorkerAvailability.STANDBY,
            detail = "IPC /guided_bridge siap opsional",
            capabilities = listOf("inbox-ipc", "opencode-daemon")
        )
    )

    fun mapAgentNameToDepartmentId(agentName: String): String {
        val lower = agentName.trim().lowercase(Locale.ROOT)
        return when {
            lower.contains("peneliti") || lower.contains("research") || lower.contains("analis") -> "research"
            lower.contains("perencana") || lower.contains("plan") -> "planning"
            lower.contains("penulis") || lower.contains("dev") || lower.contains("code") -> "development"
            lower.contains("ops") || lower.contains("infra") || lower.contains("heal") -> "operations"
            lower.contains("bisnis") || lower.contains("finan") || lower.contains("kuota") -> "business"
            lower.contains("kritik") || lower.contains("review") || lower.contains("audit") -> "quality"
            else -> "development"
        }
    }

    fun formatSecondsMs(ms: Long): String {
        val safe = maxOf(0L, ms)
        return String.format(Locale.US, "%04.1f dtk", safe / 1000.0)
    }

    /**
     * Mem-parse rencana JSON langkah Multi agent secara aman:
     * 1. Bersihkan pagar ```json dan ```
     * 2. Cari kurung kurawal pertama dan terakhir
     * 3. Parse JSON di dalam try/catch
     * 4. Buang langkah dengan nama agen tidak aktif atau tidak ada (maks 5 langkah)
     */
    fun parsePlanSteps(rawText: String, activeAgents: List<AgentProfile>): List<PlannedAgentStep> {
        if (rawText.isBlank()) return emptyList()
        val cleaned = rawText
            .replace("```json", "")
            .replace("```JSON", "")
            .replace("```", "")
            .trim()
        val firstBrace = cleaned.indexOf('{')
        val lastBrace = cleaned.lastIndexOf('}')
        if (firstBrace == -1 || lastBrace <= firstBrace) return emptyList()

        val slice = cleaned.substring(firstBrace, lastBrace + 1)
        val stepsArray: JSONArray = try {
            val root = JSONObject(slice)
            root.optJSONArray("steps") ?: return emptyList()
        } catch (e: Exception) {
            return emptyList()
        }

        val activeByLower = activeAgents
            .filter { it.active && it.name.isNotBlank() }
            .associateBy { it.name.trim().lowercase(Locale.ROOT) }

        val validSteps = mutableListOf<PlannedAgentStep>()
        for (i in 0 until stepsArray.length()) {
            if (validSteps.size >= 5) break
            val item = stepsArray.optJSONObject(i) ?: continue
            val agentName = item.optString("agent", "").trim()
            val taskText = item.optString("task", "").trim()
            if (agentName.isEmpty() || taskText.isEmpty()) continue
            val matched = activeByLower[agentName.lowercase(Locale.ROOT)] ?: continue
            validSteps += PlannedAgentStep(agent = matched, task = taskText)
        }
        return validSteps
    }

    fun translateErrorToIndonesian(codeOrMessage: String): String {
        val redacted = SecretRedactor.redact(codeOrMessage)
        val lower = redacted.lowercase(Locale.ROOT)
        return when {
            lower.contains("aborted") || lower.contains("dihentikan") || lower.contains("cancel") ->
                "Dihentikan oleh pengguna"
            lower.contains("not_granted") || lower.contains("401") || lower.contains("403") ||
                lower.contains("izin belum") || lower.contains("permission") ->
                "Izin belum diberikan untuk mengakses layanan AI atau direktori bridge."
            lower.contains("rate_limited") || lower.contains("429") || lower.contains("terlalu banyak") ->
                "Terlalu banyak permintaan. Silakan coba beberapa saat lagi."
            lower.contains("service_unavailable") || lower.contains("belum tersedia") ||
                lower.contains("connection refused") || lower.contains("proxy") ->
                "Layanan AI belum tersedia."
            redacted.isBlank() -> "Gagal memproses permintaan di jembatan AAZ."
            else -> redacted.trim()
        }
    }
}
