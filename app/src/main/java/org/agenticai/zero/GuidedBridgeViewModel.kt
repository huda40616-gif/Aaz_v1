package org.agenticai.zero

import java.util.Locale
import java.util.UUID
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
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope

class GuidedBridgeViewModel(
    private val bridgeDirPath: String = GuidedBridgeConstants.SHARED_DIR_PATH,
    private val ioDispatcher: CoroutineDispatcher = Dispatchers.IO
) : ViewModel() {

    private val _uiState = MutableStateFlow(AgenticStudioUiState(bridgeDirPath = bridgeDirPath))
    val uiState: StateFlow<AgenticStudioUiState> = _uiState.asStateFlow()

    private var timerJob: Job? = null
    private var pollJob: Job? = null
    private var runStartedEpochMs: Long = 0L
    private var eventOffsetLines: Int = 0
    private var baselineResponseStamp: String = ""

    fun refresh(hasPermission: Boolean, isAutoRefresh: Boolean = false) {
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
            applySnapshot(snapshot, hasPermission)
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

    fun runGoal(hasPermission: Boolean) {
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

        if (!hasPermission) {
            val errMsg = "Izin belum diberikan untuk mengakses direktori bridge."
            val errLog = TimelineLogEntry(
                id = "log-${System.nanoTime()}",
                timeLabel = GuidedBridgeIpc.formatCurrentTime(),
                agentLabel = "sistem",
                message = errMsg,
                isError = true
            )
            _uiState.update {
                it.copy(
                    hasStoragePermission = false,
                    headerStatusText = "Izin diperlukan",
                    headerBadgeKind = HeaderBadgeKind.ERROR,
                    headerFeedback = errMsg,
                    headerFeedbackIsError = true,
                    logs = it.logs + errLog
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
                hasStoragePermission = true,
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
                totalElapsedMs = 0L,
                logs = it.logs + goalLog
            )
        }

        viewModelScope.launch {
            val submitResult = withContext(ioDispatcher) {
                GuidedBridgeIpc.writeInboxPromptAtomic(
                    bridgeDirPath = bridgeDirPath,
                    mode = current.mode,
                    goal = goal,
                    agents = resetAgents,
                    runId = runId,
                    hasPermission = hasPermission
                )
            }

            if (!submitResult.success) {
                val translated = StudioDefaults.translateErrorToIndonesian(submitResult.message)
                val errLog = TimelineLogEntry(
                    id = "log-${System.nanoTime()}",
                    timeLabel = GuidedBridgeIpc.formatCurrentTime(),
                    agentLabel = "sistem",
                    message = translated,
                    isError = true
                )
                _uiState.update {
                    it.copy(
                        isRunning = false,
                        activeRunId = null,
                        headerStatusText = "Gagal",
                        headerBadgeKind = HeaderBadgeKind.ERROR,
                        headerFeedback = translated,
                        headerFeedbackIsError = true,
                        logs = it.logs + errLog
                    )
                }
                return@launch
            }

            eventOffsetLines = submitResult.baselineEventsCount
            baselineResponseStamp = submitResult.baselineResponseStamp
            val dispatchLog = TimelineLogEntry(
                id = "log-${System.nanoTime()}",
                timeLabel = GuidedBridgeIpc.formatCurrentTime(),
                agentLabel = "sistem",
                message = submitResult.message,
                isError = false
            )
            _uiState.update { it.copy(logs = it.logs + dispatchLog) }
            startTickerAndPolling(hasPermission)
        }
    }

    fun stopExecution(hasPermission: Boolean) {
        val current = _uiState.value
        if (!current.isRunning) return
        val runId = current.activeRunId.orEmpty()

        stopActiveJobs()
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

        viewModelScope.launch(ioDispatcher) {
            GuidedBridgeIpc.writeCancelFlagAtomic(
                bridgeDirPath = bridgeDirPath,
                runId = runId,
                hasPermission = hasPermission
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
                headerStatusText = "Siap",
                headerBadgeKind = HeaderBadgeKind.READY,
                headerFeedback = null,
                headerFeedbackIsError = false,
                logs = emptyList(),
                stepChips = emptyList(),
                resultText = "",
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

    private fun startTickerAndPolling(hasPermission: Boolean) {
        stopActiveJobs()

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

        pollJob = viewModelScope.launch {
            while (isActive && _uiState.value.isRunning) {
                val snapshot = withContext(ioDispatcher) {
                    GuidedBridgeIpc.readSnapshot(
                        bridgeDirPath = bridgeDirPath,
                        hasPermission = hasPermission,
                        eventOffsetLines = eventOffsetLines
                    )
                }
                applySnapshot(snapshot, hasPermission)
                delay(GuidedBridgeConstants.ACTIVE_POLL_INTERVAL_MS)
            }
        }
    }

    private fun applySnapshot(snapshot: BridgeSnapshot, hasPermission: Boolean) {
        eventOffsetLines = snapshot.nextEventOffset
        val nowMs = System.currentTimeMillis()
        val current = _uiState.value

        var nextAgents = current.agents
        var nextLogs = current.logs
        var nextChips = current.stepChips
        var nextResult = current.resultText
        var nextIsRunning = current.isRunning
        var nextHeaderStatus = current.headerStatusText
        var nextBadgeKind = current.headerBadgeKind
        var nextFeedback = current.headerFeedback
        var nextFeedbackErr = current.headerFeedbackIsError
        var nextTotalMs = current.totalElapsedMs

        for (evt in snapshot.newEvents) {
            when (evt) {
                is BridgeIpcEvent.Log -> {
                    nextLogs = nextLogs + TimelineLogEntry(
                        id = "log-${System.nanoTime()}-${nextLogs.size}",
                        timeLabel = evt.timeLabel,
                        agentLabel = evt.agent,
                        message = evt.message,
                        isError = evt.isError
                    )
                }
                is BridgeIpcEvent.AgentStatusUpdate -> {
                    nextAgents = nextAgents.map { ag ->
                        if (ag.name.equals(evt.agentName, ignoreCase = true) ||
                            ag.id.equals(evt.agentName, ignoreCase = true)
                        ) {
                            when (evt.status) {
                                AgentStatus.BEKERJA -> ag.copy(
                                    status = AgentStatus.BEKERJA,
                                    workStartEpochMs = nowMs
                                )
                                AgentStatus.SELESAI, AgentStatus.GAGAL, AgentStatus.SIAP -> ag.copy(
                                    status = evt.status,
                                    elapsedMs = if (evt.elapsedMs >= 0L) evt.elapsedMs else ag.currentElapsedMs(nowMs),
                                    workStartEpochMs = 0L
                                )
                                else -> ag.copy(status = evt.status, workStartEpochMs = 0L)
                            }
                        } else {
                            ag
                        }
                    }
                }
                is BridgeIpcEvent.StepChip -> {
                    nextChips = nextChips + StepOutputChip(
                        stepIndex = evt.stepIndex,
                        agentName = evt.agentName,
                        task = evt.task,
                        output = evt.output,
                        durationMs = evt.durationMs
                    )
                    if (evt.output.isNotBlank()) {
                        nextResult = evt.output
                    }
                }
                is BridgeIpcEvent.ResultFinal -> {
                    if (evt.text.isNotBlank()) {
                        nextResult = evt.text
                    }
                }
                is BridgeIpcEvent.Done -> {
                    if (nextIsRunning) {
                        nextIsRunning = false
                        nextHeaderStatus = "Selesai"
                        nextBadgeKind = HeaderBadgeKind.DONE
                        if (evt.totalMs > 0L) nextTotalMs = evt.totalMs
                    }
                }
                is BridgeIpcEvent.Aborted -> {
                    if (nextIsRunning) {
                        nextIsRunning = false
                        nextHeaderStatus = "Dihentikan"
                        nextBadgeKind = HeaderBadgeKind.ABORTED
                        nextFeedback = evt.message
                        nextFeedbackErr = true
                        if (evt.totalMs > 0L) nextTotalMs = evt.totalMs
                        nextLogs = nextLogs + TimelineLogEntry(
                            id = "log-${System.nanoTime()}-${nextLogs.size}",
                            timeLabel = GuidedBridgeIpc.formatCurrentTime(),
                            agentLabel = "sistem",
                            message = evt.message,
                            isError = true
                        )
                    }
                }
                is BridgeIpcEvent.Failed -> {
                    if (nextIsRunning) {
                        nextIsRunning = false
                        nextHeaderStatus = "Gagal"
                        nextBadgeKind = HeaderBadgeKind.ERROR
                        nextFeedback = evt.message
                        nextFeedbackErr = true
                        if (evt.totalMs > 0L) nextTotalMs = evt.totalMs
                        nextLogs = nextLogs + TimelineLogEntry(
                            id = "log-${System.nanoTime()}-${nextLogs.size}",
                            timeLabel = GuidedBridgeIpc.formatCurrentTime(),
                            agentLabel = "sistem",
                            message = evt.message,
                            isError = true
                        )
                    }
                }
            }
        }

        val responseUpdated = snapshot.responseText.isNotBlank() &&
            snapshot.responseStamp != baselineResponseStamp

        if (nextIsRunning && responseUpdated &&
            (snapshot.daemonStatus.status == "done" || snapshot.daemonStatus.status == "error")
        ) {
            baselineResponseStamp = snapshot.responseStamp
            if (snapshot.responseIsError) {
                nextIsRunning = false
                nextHeaderStatus = "Gagal"
                nextBadgeKind = HeaderBadgeKind.ERROR
                nextFeedback = snapshot.responseText
                nextFeedbackErr = true
                nextLogs = nextLogs + TimelineLogEntry(
                    id = "log-${System.nanoTime()}-${nextLogs.size}",
                    timeLabel = GuidedBridgeIpc.formatCurrentTime(),
                    agentLabel = "sistem",
                    message = snapshot.responseText,
                    isError = true
                )
            } else {
                nextResult = snapshot.responseText
                nextIsRunning = false
                nextHeaderStatus = "Selesai"
                nextBadgeKind = HeaderBadgeKind.DONE
            }
        } else if (!nextIsRunning && snapshot.responseText.isNotBlank() && nextResult.isBlank() && responseUpdated) {
            nextResult = snapshot.responseText
        }

        if (!nextIsRunning && current.isRunning) {
            stopActiveJobs()
            runStartedEpochMs = 0L
            nextAgents = nextAgents.map { ag ->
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
        }

        _uiState.update {
            it.copy(
                hasStoragePermission = hasPermission,
                isRefreshing = false,
                isRunning = nextIsRunning,
                activeRunId = if (nextIsRunning) it.activeRunId else null,
                headerStatusText = nextHeaderStatus,
                headerBadgeKind = nextBadgeKind,
                headerFeedback = nextFeedback,
                headerFeedbackIsError = nextFeedbackErr,
                agents = nextAgents,
                logs = nextLogs,
                stepChips = nextChips,
                resultText = nextResult,
                resultSourceLabel = snapshot.responseSourceLabel,
                totalElapsedMs = nextTotalMs,
                daemonStatus = snapshot.daemonStatus
            )
        }
    }

    private fun stopActiveJobs() {
        timerJob?.cancel()
        timerJob = null
        pollJob?.cancel()
        pollJob = null
    }

    override fun onCleared() {
        stopActiveJobs()
        super.onCleared()
    }
}
