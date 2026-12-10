package org.agenticai.zero

import java.util.Locale
import org.json.JSONArray
import org.json.JSONObject

enum class StudioMode(val wireValue: String, val label: String) {
    ZERO("zero", "Zero agent"),
    MULTI("multi", "Multi agent")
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

data class AgenticStudioUiState(
    val mode: StudioMode = StudioMode.MULTI,
    val hasStoragePermission: Boolean = false,
    val headerStatusText: String = "Siap",
    val headerBadgeKind: HeaderBadgeKind = HeaderBadgeKind.READY,
    val headerFeedback: String? = null,
    val headerFeedbackIsError: Boolean = false,
    val isRunning: Boolean = false,
    val isRefreshing: Boolean = false,
    val goalInput: String = "",
    val newAgentNameInput: String = "",
    val newAgentRoleInput: String = "",
    val agents: List<AgentProfile> = StudioDefaults.defaultAgents(),
    val logs: List<TimelineLogEntry> = emptyList(),
    val stepChips: List<StepOutputChip> = emptyList(),
    val resultText: String = "",
    val resultSourceLabel: String = "response.md",
    val copyFeedback: String? = null,
    val copyFeedbackIsError: Boolean = false,
    val totalElapsedMs: Long = 0L,
    val activeRunId: String? = null,
    val daemonStatus: BridgeDaemonStatus = BridgeDaemonStatus(),
    val bridgeDirPath: String = GuidedBridgeConstants.SHARED_DIR_PATH,
    val providerConfig: AiProviderConfig = AiProviderConfig(),
    val showProviderDialog: Boolean = false
) {
    val isUsingPlaceholderProvider: Boolean
        get() = providerConfig.kind == AiProviderKind.FIREBASE_REQUIRED_PLACEHOLDER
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
        } catch (_: Exception) {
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
        val lower = codeOrMessage.lowercase(Locale.ROOT)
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
            codeOrMessage.isBlank() -> "Gagal memproses permintaan di jembatan AAZ."
            else -> codeOrMessage.trim()
        }
    }
}
