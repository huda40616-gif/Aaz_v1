package org.agenticai.zero

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import java.util.UUID
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

class GuidedBridgeViewModel(
    private val bridgeDirPath: String = GuidedBridgeConstants.SHARED_DIR_PATH,
    private val ioDispatcher: CoroutineDispatcher = Dispatchers.IO,
    private val aiProvider: AiServiceProvider = SwappableAiProviderRegistry()
) : ViewModel() {

    private val orchestrator = AgenticOrchestrator(aiProvider)
    private val _uiState = MutableStateFlow(AgenticStudioUiState(bridgeDirPath = bridgeDirPath))
    val uiState: StateFlow<AgenticStudioUiState> = _uiState.asStateFlow()

    private var timerJob: Job? = null
    private var executionJob: Job? = null
    private var runStartedEpochMs: Long = 0L
    private var eventOffsetLines: Int = 0
    private var baselineResponseStamp: String = ""

    /**
     * Penyegaran opsional berkas bridge Termux bila pengguna memilih membaca status/jawaban
     * dari /storage/emulated/0/guided_bridge/ (eksekusi normal tidak bergantung pada bridge).
     */
    fun refresh(hasPermission: Boolean, isAutoRefresh: Boolean = false) {
        if (_uiState.value.isRunning) return
        if (!isAutoRefresh) {
            _uiState.update { it.copy(isRefreshing = true, hasStoragePermission = hasPermission) }
        } else {
            _uiState.update { it.copy(hasStoragePermission = hasPermission) }
        }

        viewModelScope.launch {
            val snapshot = withContext(ioDispatcher) {
                GuidedBridgeIpc.readSnapshot(
                    bridgeDirPath = bridgeDirPath,
                    hasPermission = hasPermission,
                    eventOffsetLines = eventOffsetLines
                )
            }
            applyOptionalBridgeSnapshot(snapshot, hasPermission, isAutoRefresh)
        }
    }

    fun switchMode(nextMode: StudioMode) {
        val current = _uiState.value
        if (current.mode == nextMode) return
        if (current.isRunning) {
            _uiState.update {
                it.copy(
                    headerFeedback = "Tidak dapat mengganti mode saat proses sedang berjalan.",
                    headerFeedbackIsError = true
                )
            }
            return
        }
        val entry = TimelineLogEntry(
            id = "log-${System.nanoTime()}",
            timeLabel = GuidedBridgeIpc.formatCurrentTime(),
            agentLabel = "sistem",
            message = "Mode diubah ke ${nextMode.label}.",
            isError = false
        )
        _uiState.update {
            it.copy(
                mode = nextMode,
                headerFeedback = null,
                headerFeedbackIsError = false,
                logs = it.logs + entry
            )
        }
    }

    fun openProviderDialog() {
        if (_uiState.value.isRunning) return
        _uiState.update { it.copy(showProviderDialog = true) }
    }

    fun dismissProviderDialog() {
        _uiState.update { it.copy(showProviderDialog = false) }
    }

    fun updateProviderConfig(newConfig: AiProviderConfig) {
        if (_uiState.value.isRunning) return
        val logEntry = TimelineLogEntry(
            id = "log-${System.nanoTime()}",
            timeLabel = GuidedBridgeIpc.formatCurrentTime(),
            agentLabel = "sistem",
            message = "Penyedia AI diatur ke: ${newConfig.kind.label} (${newConfig.model.ifBlank { "default" }}).",
            isError = false
        )
        _uiState.update {
            it.copy(
                providerConfig = newConfig,
                showProviderDialog = false,
                headerFeedback = null,
                headerFeedbackIsError = false,
                logs = it.logs + logEntry
            )
        }
    }

    fun updateGoalInput(value: String) {
        _uiState.update {
            it.copy(
                goalInput = value,
                headerFeedback = null,
                headerFeedbackIsError = false
            )
        }
    }

    fun updateNewAgentName(value: String) {
        _uiState.update { it.copy(newAgentNameInput = value, headerFeedback = null) }
    }

    fun updateNewAgentRole(value: String) {
        _uiState.update { it.copy(newAgentRoleInput = value, headerFeedback = null) }
    }

    fun toggleAgentActive(agentId: String) {
        val current = _uiState.value
        if (current.isRunning || current.mode == StudioMode.ZERO) return
        val updatedAgents = current.agents.map { ag ->
            if (ag.id == agentId) {
                val nextActive = !ag.active
                ag.copy(
                    active = nextActive,
                    status = if (nextActive) AgentStatus.SIAP else AgentStatus.NONAKTIF
                )
            } else {
                ag
            }
        }
        _uiState.update { it.copy(agents = updatedAgents) }
    }

    fun addCustomAgent() {
        val current = _uiState.value
        if (current.isRunning || current.mode == StudioMode.ZERO) return
        val name = current.newAgentNameInput.trim()
        val role = current.newAgentRoleInput.trim()
        if (name.isEmpty() || role.isEmpty()) {
            _uiState.update {
                it.copy(
                    headerFeedback = "Isi nama agen dan peran sebelum menambahkan.",
                    headerFeedbackIsError = true
                )
            }
            return
        }
        val duplicate = current.agents.any { it.name.equals(name, ignoreCase = true) }
        if (duplicate) {
            _uiState.update {
                it.copy(
                    headerFeedback = "Nama agen \"$name\" sudah ada di daftar.",
                    headerFeedbackIsError = true
                )
            }
            return
        }
        val custom = AgentProfile(
            id = "custom-${System.nanoTime()}",
            name = name,
            role = role,
            builtin = false,
            active = true,
            status = AgentStatus.SIAP
        )
        _uiState.update {
            it.copy(
                agents = it.agents + custom,
                newAgentNameInput = "",
                newAgentRoleInput = "",
                headerFeedback = null,
                headerFeedbackIsError = false
            )
        }
    }

    fun deleteCustomAgent(agentId: String) {
        val current = _uiState.value
        if (current.isRunning) return
        val target = current.agents.firstOrNull { it.id == agentId } ?: return
        if (target.builtin) {
            _uiState.update {
                it.copy(
                    headerFeedback = "Agen bawaan tidak dapat dihapus.",
                    headerFeedbackIsError = true
                )
            }
            return
        }
        _uiState.update { it.copy(agents = it.agents.filterNot { ag -> ag.id == agentId }) }
    }

    /**
     * Menjalankan tujuan langsung dari Android melalui [AgenticOrchestrator] dan [AiServiceProvider]
     * tanpa memerlukan berkas bridge atau izin penyimpanan eksternal.
     */
    fun runGoal(@Suppress("UNUSED_PARAMETER") hasPermission: Boolean = true) {
        val current = _uiState.value
        if (current.isRunning) return

        val goal = current.goalInput.trim()
        if (goal.isEmpty()) {
            _uiState.update {
                it.copy(
                    headerFeedback = "Masukkan tujuan terlebih dahulu sebelum menjalankan.",
                    headerFeedbackIsError = true
                )
            }
            return
        }

        if (current.mode == StudioMode.MULTI && current.agents.none { it.active }) {
            val errMsg = "Tidak ada agen aktif. Aktifkan minimal satu agen untuk mode Multi agent."
            val errLog = TimelineLogEntry(
                id = "log-${System.nanoTime()}",
                timeLabel = GuidedBridgeIpc.formatCurrentTime(),
                agentLabel = "sistem",
                message = errMsg,
                isError = true
            )
            _uiState.update {
                it.copy(
                    headerStatusText = "Gagal",
                    headerBadgeKind = HeaderBadgeKind.ERROR,
                    headerFeedback = errMsg,
                    headerFeedbackIsError = true,
                    logs = it.logs + errLog
                )
            }
            return
        }

        val runId = UUID.randomUUID().toString()
        val nowMs = System.currentTimeMillis()
        runStartedEpochMs = nowMs

        val resetAgents = current.agents.map { ag ->
            ag.copy(
                status = if (ag.active) AgentStatus.SIAP else AgentStatus.NONAKTIF,
                elapsedMs = 0L,
                workStartEpochMs = 0L
            )
        }
        val goalLog = TimelineLogEntry(
            id = "log-${System.nanoTime()}",
            timeLabel = GuidedBridgeIpc.formatCurrentTime(),
            agentLabel = "sistem",
            message = "Tujuan (${current.mode.label}): $goal",
            isError = false
        )

        _uiState.update {
            it.copy(
                isRunning = true,
                activeRunId = runId,
                headerStatusText = "Berjalan - ${current.mode.label}",
                headerBadgeKind = HeaderBadgeKind.RUNNING,
                headerFeedback = null,
                headerFeedbackIsError = false,
                copyFeedback = null,
                copyFeedbackIsError = false,
                agents = resetAgents,
                stepChips = emptyList(),
                resultText = "",
                usedFallbackNotice = null,
                resultSourceLabel = current.providerConfig.kind.label,
                totalElapsedMs = 0L,
                logs = it.logs + goalLog
            )
        }

        startTimerTicker()

        executionJob?.cancel()
        executionJob = viewModelScope.launch {
            try {
                val outcome = orchestrator.execute(
                    mode = current.mode,
                    goal = goal,
                    agents = resetAgents,
                    providerConfig = current.providerConfig,
                    onEvent = { evt -> applyOrchestratorEvent(evt) }
                )

                stopTimerTicker()
                runStartedEpochMs = 0L
                val finalMs = maxOf(outcome.totalMs, _uiState.value.totalElapsedMs)

                _uiState.update { state ->
                    val fallbackBanner = if (outcome.usedFallback) {
                        val reason = outcome.fallbackReason ?: "Layanan AI langsung tidak tersedia."
                        "Menampilkan respons contoh karena panggilan langsung gagal: $reason"
                    } else {
                        null
                    }
                    state.copy(
                        isRunning = false,
                        activeRunId = null,
                        headerStatusText = "Selesai",
                        headerBadgeKind = HeaderBadgeKind.DONE,
                        resultText = outcome.finalText,
                        usedFallbackNotice = fallbackBanner,
                        totalElapsedMs = finalMs
                    )
                }
            } catch (_: CancellationException) {
                // Pembatalan pengguna ditangani oleh stopExecution()
                stopTimerTicker()
            } catch (ex: Exception) {
                stopTimerTicker()
                val nowErrMs = System.currentTimeMillis()
                val totalErrMs = if (runStartedEpochMs > 0L) {
                    maxOf(0L, nowErrMs - runStartedEpochMs)
                } else {
                    _uiState.value.totalElapsedMs
                }
                runStartedEpochMs = 0L

                val errorMsg = mapExceptionToIndonesian(ex)
                val errLog = TimelineLogEntry(
                    id = "log-${System.nanoTime()}",
                    timeLabel = GuidedBridgeIpc.formatCurrentTime(),
                    agentLabel = "sistem",
                    message = errorMsg,
                    isError = true
                )

                _uiState.update { state ->
                    val settledAgents = state.agents.map { ag ->
                        if (ag.status == AgentStatus.BEKERJA) {
                            ag.copy(
                                status = AgentStatus.GAGAL,
                                elapsedMs = ag.currentElapsedMs(nowErrMs),
                                workStartEpochMs = 0L
                            )
                        } else {
                            ag
                        }
                    }
                    state.copy(
                        isRunning = false,
                        activeRunId = null,
                        headerStatusText = "Gagal",
                        headerBadgeKind = HeaderBadgeKind.ERROR,
                        headerFeedback = errorMsg,
                        headerFeedbackIsError = true,
                        totalElapsedMs = totalErrMs,
                        agents = settledAgents,
                        logs = state.logs + errLog
                    )
                }
            }
        }
    }

    fun stopExecution(@Suppress("UNUSED_PARAMETER") hasPermission: Boolean = true) {
        val current = _uiState.value
        if (!current.isRunning) return

        executionJob?.cancel()
        executionJob = null
        stopTimerTicker()

        val nowMs = System.currentTimeMillis()
        val elapsed = if (runStartedEpochMs > 0L) maxOf(0L, nowMs - runStartedEpochMs) else current.totalElapsedMs
        runStartedEpochMs = 0L

        val settledAgents = current.agents.map { ag ->
            if (ag.status == AgentStatus.BEKERJA) {
                ag.copy(
                    status = AgentStatus.SIAP,
                    elapsedMs = ag.currentElapsedMs(nowMs),
                    workStartEpochMs = 0L
                )
            } else {
                ag
            }
        }
        val stopLog = TimelineLogEntry(
            id = "log-${System.nanoTime()}",
            timeLabel = GuidedBridgeIpc.formatCurrentTime(),
            agentLabel = "sistem",
            message = "Dihentikan oleh pengguna",
            isError = true
        )

        _uiState.update {
            it.copy(
                isRunning = false,
                activeRunId = null,
                headerStatusText = "Dihentikan",
                headerBadgeKind = HeaderBadgeKind.ABORTED,
                headerFeedback = "Dihentikan oleh pengguna",
                headerFeedbackIsError = true,
                totalElapsedMs = elapsed,
                agents = settledAgents,
                logs = it.logs + stopLog
            )
        }
    }

    fun clearAll() {
        val current = _uiState.value
        if (current.isRunning) return
        val resetAgents = current.agents.map { ag ->
            ag.copy(
                status = if (ag.active) AgentStatus.SIAP else AgentStatus.NONAKTIF,
                elapsedMs = 0L,
                workStartEpochMs = 0L
            )
        }
        _uiState.update {
            it.copy(
                goalInput = "",
                headerStatusText = "Siap",
                headerBadgeKind = HeaderBadgeKind.READY,
                headerFeedback = null,
                headerFeedbackIsError = false,
                logs = emptyList(),
                stepChips = emptyList(),
                resultText = "",
                usedFallbackNotice = null,
                copyFeedback = null,
                copyFeedbackIsError = false,
                totalElapsedMs = 0L,
                agents = resetAgents
            )
        }
    }

    fun notifyResultCopied(success: Boolean) {
        _uiState.update {
            if (success) {
                it.copy(
                    copyFeedback = "Hasil disalin ke clipboard.",
                    copyFeedbackIsError = false
                )
            } else {
                it.copy(
                    copyFeedback = "Belum ada hasil untuk disalin.",
                    copyFeedbackIsError = true
                )
            }
        }
    }

    private fun startTimerTicker() {
        stopTimerTicker()
        timerJob = viewModelScope.launch {
            while (isActive && _uiState.value.isRunning) {
                val now = System.currentTimeMillis()
                val elapsed = if (runStartedEpochMs > 0L) maxOf(0L, now - runStartedEpochMs) else 0L
                _uiState.update { state ->
                    if (!state.isRunning) state else state.copy(totalElapsedMs = elapsed)
                }
                delay(GuidedBridgeConstants.UI_TICK_INTERVAL_MS)
            }
        }
    }

    private fun stopTimerTicker() {
        timerJob?.cancel()
        timerJob = null
    }

    private fun applyOrchestratorEvent(event: OrchestratorEvent) {
        val nowMs = System.currentTimeMillis()
        when (event) {
            is OrchestratorEvent.Log -> {
                val entry = TimelineLogEntry(
                    id = "log-${System.nanoTime()}",
                    timeLabel = GuidedBridgeIpc.formatCurrentTime(),
                    agentLabel = event.agentLabel,
                    message = event.message,
                    isError = event.isError
                )
                _uiState.update { it.copy(logs = it.logs + entry) }
            }
            is OrchestratorEvent.AgentStatusChanged -> {
                _uiState.update { state ->
                    val updated = state.agents.map { ag ->
                        if (ag.id == event.agentId) {
                            when (event.status) {
                                AgentStatus.BEKERJA -> ag.copy(
                                    status = AgentStatus.BEKERJA,
                                    workStartEpochMs = nowMs
                                )
                                else -> ag.copy(
                                    status = event.status,
                                    elapsedMs = event.elapsedMs ?: ag.currentElapsedMs(nowMs),
                                    workStartEpochMs = 0L
                                )
                            }
                        } else {
                            ag
                        }
                    }
                    state.copy(agents = updated)
                }
            }
            is OrchestratorEvent.StepCompleted -> {
                _uiState.update { state ->
                    state.copy(
                        stepChips = state.stepChips + event.chip,
                        resultText = event.chip.output
                    )
                }
            }
        }
    }

    private fun applyOptionalBridgeSnapshot(
        snapshot: BridgeSnapshot,
        hasPermission: Boolean,
        isAutoRefresh: Boolean
    ) {
        eventOffsetLines = snapshot.nextEventOffset
        val responseUpdated = snapshot.responseText.isNotBlank() &&
            snapshot.responseStamp != baselineResponseStamp

        if (responseUpdated) {
            baselineResponseStamp = snapshot.responseStamp
        }

        _uiState.update { state ->
            val updatedResult = if (!isAutoRefresh && snapshot.available && snapshot.responseText.isNotBlank()) {
                snapshot.responseText
            } else if (responseUpdated && state.resultText.isBlank()) {
                snapshot.responseText
            } else {
                state.resultText
            }
            state.copy(
                hasStoragePermission = hasPermission,
                isRefreshing = false,
                resultText = updatedResult,
                resultSourceLabel = if (updatedResult == snapshot.responseText && snapshot.responseText.isNotBlank()) {
                    snapshot.responseSourceLabel
                } else {
                    state.resultSourceLabel
                },
                daemonStatus = snapshot.daemonStatus
            )
        }
    }

    private fun mapExceptionToIndonesian(ex: Throwable): String {
        return when (ex) {
            is AiProviderException.NotGranted -> ex.message ?: "Izin belum diberikan untuk mengakses layanan AI."
            is AiProviderException.RateLimited -> ex.message ?: "Terlalu banyak permintaan. Silakan coba beberapa saat lagi."
            is AiProviderException.ServiceUnavailable -> ex.message ?: "Layanan AI belum tersedia."
            is AiProviderException.Aborted -> "Dihentikan oleh pengguna"
            else -> StudioDefaults.translateErrorToIndonesian(ex.localizedMessage ?: "Layanan AI belum tersedia.")
        }
    }

    override fun onCleared() {
        executionJob?.cancel()
        stopTimerTicker()
        super.onCleared()
    }
}
