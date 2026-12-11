package org.agenticai.zero

import android.content.Context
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
    private val aiProvider: AiServiceProvider = SwappableAiProviderRegistry(),
    private val controlClient: AazControlClient = AazControlClient(ioDispatcher = ioDispatcher),
    initialApprovalRepository: ApprovalRepository? = null,
    private val runtimeGateway: AazRuntimeGateway = AazRuntimeGateway(
        aiProvider = aiProvider,
        crushAdapter = AazCrushAdapter(ioDispatcher = ioDispatcher),
        openCodeAdapter = AazOpenCodeAdapter(ioDispatcher = ioDispatcher),
        ioDispatcher = ioDispatcher
    )
) : ViewModel() {

    private val orchestrator = AgenticOrchestrator(runtimeGateway)
    private val _uiState = MutableStateFlow(AgenticStudioUiState(bridgeDirPath = bridgeDirPath))
    val uiState: StateFlow<AgenticStudioUiState> = _uiState.asStateFlow()

    private var secretVault: SecretVault? = null
    private var approvalRepository: ApprovalRepository? = initialApprovalRepository
    private var healthMonitor: HealthMonitor? = null
    private var healthCollectJob: Job? = null
    private var timerJob: Job? = null
    private var executionJob: Job? = null
    private var probeJob: Job? = null
    private var runStartedEpochMs: Long = 0L
    private var eventOffsetLines: Int = 0
    private var baselineResponseStamp: String = ""
    private var lastAutoHealAttemptEpochMs: Long = 0L

    init {
        initialApprovalRepository?.let { syncApprovalsFromSqlite(it) }
    }

    fun attachSecretVault(vault: SecretVault) {
        secretVault = vault
        val savedKey = vault.loadApiKey(BuildConfig.FREELLMAPI_API_KEY)
        if (savedKey.isNotBlank() && savedKey != _uiState.value.providerConfig.apiKey) {
            _uiState.update { state ->
                state.copy(providerConfig = state.providerConfig.copy(apiKey = savedKey))
            }
        }
    }

    fun attachApprovalRepository(repo: ApprovalRepository) {
        approvalRepository = repo
        syncApprovalsFromSqlite(repo)
    }

    fun startHealthMonitoring(context: Context) {
        val appContext = context.applicationContext
        if (healthMonitor != null) return
        val monitor = HealthMonitor(
            scope = viewModelScope,
            baseUrlProvider = { _uiState.value.providerConfig.endpoint },
            onRecover = {
                val snapshot = controlClient.fetchBackendSnapshot()
                if (snapshot.controlReachable) {
                    controlClient.triggerBackendAutoHeal().isSuccess
                } else {
                    TermuxLauncher.startFreeLlmApi(appContext)
                }
            },
            ioDispatcher = ioDispatcher
        )
        healthMonitor = monitor
        healthCollectJob?.cancel()
        healthCollectJob = viewModelScope.launch {
            monitor.state.collect { nextState ->
                _uiState.update { it.copy(serviceState = nextState) }
            }
        }
        monitor.start()
    }

    fun setWatchdogRunning(running: Boolean) {
        _uiState.update { it.copy(watchdogRunning = running) }
    }

    fun selectTab(tab: StudioTab) {
        _uiState.update { it.copy(activeTab = tab, headerFeedback = null, headerFeedbackIsError = false) }
    }

    /**
     * Memeriksa kesehatan FreeLLMAPI (3001), Control Server (3002), dan llama.cpp (8080),
     * lalu memicu pemulihan otomatis (auto-heal) tanpa prompt jika FreeLLMAPI sedang turun.
     */
    fun probeAndAutoHealNow(context: Context? = null, forceAutoHeal: Boolean = false) {
        if (probeJob?.isActive == true) return
        _uiState.update { it.copy(isProbingServices = true) }

        probeJob = viewModelScope.launch {
            val currentCfg = _uiState.value.providerConfig
            val primaryBase = extractHealthProbeUrl(currentCfg.endpoint)
            val llamaBase = extractHealthProbeUrl(currentCfg.llamaFallbackEndpoint)

            val freeLlmProbe = controlClient.probeEndpoint(
                serviceId = "freellmapi",
                label = "FreeLLMAPI (Primary)",
                urlString = primaryBase
            )
            val llamaProbe = controlClient.probeEndpoint(
                serviceId = "llama_cpp",
                label = "llama.cpp (Fallback Offline)",
                urlString = llamaBase
            )
            val backendSnapshot = controlClient.fetchBackendSnapshot()

            var nextServiceState = if (freeLlmProbe.healthy) ServiceState.ONLINE else ServiceState.OFFLINE
            var healNote = if (freeLlmProbe.healthy) {
                "FreeLLMAPI aktif (${freeLlmProbe.latencyMs} md)."
            } else {
                "FreeLLMAPI tidak terjangkau; memeriksa pemulihan otomatis."
            }

            val nowMs = System.currentTimeMillis()
            val shouldHeal = !freeLlmProbe.healthy &&
                _uiState.value.autoHealActive &&
                (forceAutoHeal || nowMs - lastAutoHealAttemptEpochMs >= AUTO_HEAL_COOLDOWN_MS)

            if (shouldHeal) {
                lastAutoHealAttemptEpochMs = nowMs
                nextServiceState = ServiceState.RECOVERING
                if (backendSnapshot.controlReachable) {
                    val healResult = controlClient.triggerBackendAutoHeal()
                    healNote = redactActive(
                        healResult.getOrElse { "Auto-heal control server gagal: ${it.localizedMessage}" }
                    )
                    if (healResult.isSuccess) {
                        nextServiceState = ServiceState.ONLINE
                    }
                } else if (context != null) {
                    val dispatched = controlClient.dispatchTermuxAutoRecover(context.applicationContext)
                    healNote = if (dispatched) {
                        "Sinyal pemulihan Termux dikirim otomatis karena Control Server belum aktif."
                    } else {
                        nextServiceState = ServiceState.OFFLINE
                        "Control Server belum aktif. Jalankan python3 -m self_management.control_server di Termux."
                    }
                }
                approvalRepository?.logAudit(event = "AUTO_HEAL_TRIGGERED", detail = healNote)
            }

            val gatewaySnapshot = runtimeGateway.probeAllWorkers(
                config = currentCfg,
                bridgeDirPath = bridgeDirPath,
                hasStoragePermission = _uiState.value.hasStoragePermission,
                freeLlmProbe = freeLlmProbe,
                llamaProbe = llamaProbe,
                controlReachable = backendSnapshot.controlReachable
            )
            val crushWorker = gatewaySnapshot.workers.firstOrNull { it.workerId == "aaz_crush" }
            val openCodeWorker = gatewaySnapshot.workers.firstOrNull { it.workerId == "aaz_opencode" }

            val mergedServices = mergeServices(
                backendServices = backendSnapshot.services,
                freeLlmProbe = freeLlmProbe,
                llamaProbe = llamaProbe,
                crushWorker = crushWorker,
                openCodeWorker = openCodeWorker,
                controlReachable = backendSnapshot.controlReachable
            )

            // Sinkronkan antrean remote yang belum ada ke SQLite lokal
            val repo = approvalRepository
            if (repo != null && backendSnapshot.controlReachable) {
                withContext(ioDispatcher) {
                    backendSnapshot.deleteApprovals.forEach { remoteItem ->
                        repo.upsertRemotePendingIfMissing(remoteItem)
                    }
                }
            }

            val localSqliteApprovals = repo?.let {
                withContext(ioDispatcher) { it.listDeleteRequests() }
            }.orEmpty()
            val localSqliteAudit = repo?.let {
                withContext(ioDispatcher) { it.listAuditLogs() }
            }.orEmpty()

            _uiState.update { state ->
                val mergedDepts = if (backendSnapshot.departments.isNotEmpty()) {
                    backendSnapshot.departments
                } else {
                    state.departments.map { dept ->
                        when (dept.id) {
                            "operations" -> dept.copy(
                                statusLabel = if (freeLlmProbe.healthy) "siap" else "pemulihan",
                                currentTask = redactActive(healNote)
                            )
                            "development" -> dept.copy(
                                currentTask = "Gateway ${gatewaySnapshot.onlineCount}/${gatewaySnapshot.workers.size} worker siap (CRUSH/OpenCode tahan-offline)"
                            )
                            else -> dept
                        }
                    }
                }
                val mergedApprovals = when {
                    backendSnapshot.controlReachable -> mergeDeleteApprovals(backendSnapshot.deleteApprovals, localSqliteApprovals)
                    localSqliteApprovals.isNotEmpty() -> localSqliteApprovals
                    else -> state.deleteApprovals
                }
                val mergedAudit = when {
                    localSqliteAudit.isNotEmpty() && backendSnapshot.auditLines.isNotEmpty() ->
                        (localSqliteAudit + backendSnapshot.auditLines).take(50)
                    localSqliteAudit.isNotEmpty() -> localSqliteAudit
                    backendSnapshot.auditLines.isNotEmpty() -> backendSnapshot.auditLines
                    else -> state.auditLogs
                }
                state.copy(
                    isProbingServices = false,
                    serviceState = nextServiceState,
                    controlServerReachable = backendSnapshot.controlReachable,
                    services = mergedServices,
                    gatewaySnapshot = gatewaySnapshot,
                    departments = mergedDepts,
                    deleteApprovals = mergedApprovals,
                    auditLogs = mergedAudit,
                    lastHealSummary = redactActive(healNote)
                )
            }
        }
    }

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
        val entry = redactedLog(agentLabel = "sistem", message = "Mode diubah ke ${nextMode.label}.")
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

    fun selectGatewayTarget(target: GatewayRouteTarget) {
        if (_uiState.value.isRunning) {
            _uiState.update {
                it.copy(
                    headerFeedback = "Tidak dapat mengganti rute Runtime Gateway saat proses sedang berjalan.",
                    headerFeedbackIsError = true
                )
            }
            return
        }
        val entry = redactedLog(
            agentLabel = "gateway",
            message = "Rute Runtime Gateway dipilih: ${target.label}."
        )
        approvalRepository?.logAudit(
            event = "GATEWAY_ROUTE_CHANGED",
            detail = "Rute Runtime Gateway diatur ke ${target.wireId}."
        )
        _uiState.update { state ->
            val updatedCfg = state.providerConfig.copy(gatewayRouteTarget = target)
            state.copy(
                providerConfig = updatedCfg,
                gatewaySnapshot = state.gatewaySnapshot.copy(
                    activeTarget = target,
                    lastRouteUsed = target.label
                ),
                headerFeedback = null,
                headerFeedbackIsError = false,
                logs = state.logs + entry
            )
        }
    }

    fun updateProviderConfig(newConfig: AiProviderConfig) {
        if (_uiState.value.isRunning) return
        val urlsToValidate = buildList {
            if (newConfig.kind != AiProviderKind.FIREBASE_REQUIRED_PLACEHOLDER &&
                newConfig.endpoint.isNotBlank()
            ) {
                add(newConfig.endpoint)
            }
            if (newConfig.enableOfflineLlamaFallback && newConfig.llamaFallbackEndpoint.isNotBlank()) {
                add(newConfig.llamaFallbackEndpoint)
            }
            if (newConfig.enableCrushWorker && newConfig.crushEndpoint.isNotBlank()) {
                add(newConfig.crushEndpoint)
            }
            if (newConfig.enableOpenCodeWorker && newConfig.openCodeEndpoint.isNotBlank()) {
                add(newConfig.openCodeEndpoint)
            }
        }
        if (urlsToValidate.any { !EndpointSecurityValidator.isAllowedEndpointUrl(it) }) {
            _uiState.update {
                it.copy(
                    headerFeedback = "Endpoint ditolak: HTTP cleartext hanya diizinkan untuk 127.0.0.1 atau localhost; gunakan HTTPS untuk host jarak jauh.",
                    headerFeedbackIsError = true
                )
            }
            return
        }
        secretVault?.saveApiKey(newConfig.apiKey)
        val logEntry = redactedLog(
            agentLabel = "sistem",
            message = "Penyedia AI diatur ke: ${newConfig.kind.label} | Gateway: ${newConfig.gatewayRouteTarget.shortLabel} (${newConfig.model.ifBlank { AiProviderConfig.DEFAULT_MODEL }})."
        )
        approvalRepository?.logAudit(
            event = "PROVIDER_CONFIG_UPDATED",
            detail = "Konfigurasi penyedia & gateway diubah ke ${newConfig.endpoint} (model ${newConfig.model}, rute ${newConfig.gatewayRouteTarget.wireId})."
        )
        _uiState.update {
            it.copy(
                providerConfig = newConfig,
                gatewaySnapshot = it.gatewaySnapshot.copy(
                    activeTarget = newConfig.gatewayRouteTarget,
                    lastRouteUsed = newConfig.gatewayRouteTarget.label
                ),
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

    fun updateDeletePathInput(value: String) {
        _uiState.update { it.copy(deletePathInput = value, headerFeedback = null, headerFeedbackIsError = false) }
    }

    fun updateDeleteReasonInput(value: String) {
        _uiState.update { it.copy(deleteReasonInput = value, headerFeedback = null, headerFeedbackIsError = false) }
    }

    /**
     * Mengajukan permintaan penghapusan ke Gerbang Persetujuan Penghapusan.
     * Tersimpan persisten di SQLite (`delete_requests` + `audit_log`) dalam status PENDING_OWNER_APPROVAL.
     */
    fun proposeDeleteRequest() {
        val current = _uiState.value
        val targetPath = current.deletePathInput.trim()
        val reason = current.deleteReasonInput.trim().ifEmpty { "Usulan pembersihan ruang kerja oleh pengguna" }
        if (targetPath.isEmpty()) {
            _uiState.update {
                it.copy(
                    headerFeedback = "Masukkan jalur berkas/direktori sebelum mengajukan penghapusan.",
                    headerFeedbackIsError = true
                )
            }
            return
        }

        viewModelScope.launch {
            val remoteItem = if (current.controlServerReachable) {
                controlClient.proposeDelete(targetPath, reason).getOrNull()
            } else {
                null
            }

            val repo = approvalRepository
            val item = if (repo != null) {
                withContext(ioDispatcher) {
                    repo.propose(
                        target = targetPath,
                        reason = reason,
                        requestedBy = "apk_v2",
                        explicitId = remoteItem?.requestId
                    )
                }
            } else {
                remoteItem ?: DeleteApprovalUiItem(
                    requestId = "del-local-${UUID.randomUUID().toString().take(8)}",
                    targetPath = targetPath,
                    reason = redactActive(reason),
                    requestedBy = "apk_v2",
                    status = DeleteApprovalStatus.PENDING_OWNER_APPROVAL,
                    createdAt = GuidedBridgeIpc.formatCurrentTime()
                )
            }

            val nextApprovals = if (repo != null) {
                withContext(ioDispatcher) { repo.listDeleteRequests() }
            } else {
                listOf(item) + _uiState.value.deleteApprovals
            }
            val nextAudits = if (repo != null) {
                withContext(ioDispatcher) { repo.listAuditLogs() }
            } else {
                listOf(
                    AuditLogUiEntry(
                        id = "audit-${System.nanoTime()}",
                        ts = GuidedBridgeIpc.formatCurrentTime(),
                        component = "delete_gate",
                        action = "PROPOSE_DELETE",
                        outcome = item.status.name,
                        details = redactActive("Usulan hapus '${item.targetPath}' ditahan menunggu persetujuan Owner.")
                    )
                ) + _uiState.value.auditLogs
            }

            _uiState.update { state ->
                state.copy(
                    deletePathInput = "",
                    deleteReasonInput = "",
                    deleteApprovals = nextApprovals,
                    auditLogs = nextAudits,
                    headerFeedback = "Permintaan hapus '${item.targetPath}' masuk antrean PENDING_OWNER_APPROVAL.",
                    headerFeedbackIsError = false
                )
            }
        }
    }

    fun decideDeleteRequest(requestId: String, approve: Boolean) {
        val current = _uiState.value
        val target = current.deleteApprovals.firstOrNull { it.requestId == requestId } ?: return
        if (target.status != DeleteApprovalStatus.PENDING_OWNER_APPROVAL) return

        viewModelScope.launch {
            if (current.controlServerReachable && !requestId.startsWith("del-local-")) {
                val remoteDecide = controlClient.decideDelete(requestId, approve)
                if (remoteDecide.isFailure) {
                    val errText = redactActive(
                        remoteDecide.exceptionOrNull()?.localizedMessage ?: "Gagal memproses keputusan Owner."
                    )
                    _uiState.update { state ->
                        state.copy(headerFeedback = errText, headerFeedbackIsError = true)
                    }
                    return@launch
                }
            }

            val repo = approvalRepository
            val decidedItem = if (repo != null) {
                withContext(ioDispatcher) {
                    repo.decide(id = requestId, approve = approve, executor = null)
                }
            } else {
                target.copy(
                    status = if (approve) DeleteApprovalStatus.APPROVED else DeleteApprovalStatus.REJECTED
                )
            }

            val nextStatus = decidedItem?.status
                ?: if (approve) DeleteApprovalStatus.APPROVED else DeleteApprovalStatus.REJECTED

            val nextApprovals = if (repo != null) {
                withContext(ioDispatcher) { repo.listDeleteRequests() }
            } else {
                _uiState.value.deleteApprovals.map { item ->
                    if (item.requestId == requestId) item.copy(status = nextStatus) else item
                }
            }
            val nextAudits = if (repo != null) {
                withContext(ioDispatcher) { repo.listAuditLogs() }
            } else {
                listOf(
                    AuditLogUiEntry(
                        id = "audit-${System.nanoTime()}",
                        ts = GuidedBridgeIpc.formatCurrentTime(),
                        component = "delete_gate",
                        action = if (approve) "APPROVE_DELETE" else "REJECT_DELETE",
                        outcome = nextStatus.name,
                        details = redactActive("Keputusan Owner untuk '${target.targetPath}': ${nextStatus.label}.")
                    )
                ) + _uiState.value.auditLogs
            }

            _uiState.update { state ->
                state.copy(
                    deleteApprovals = nextApprovals,
                    auditLogs = nextAudits,
                    headerFeedback = if (approve) {
                        "Permintaan hapus disetujui Owner. Tekan Eksekusi Hapus untuk menjalankan."
                    } else {
                        "Permintaan hapus ditolak Owner; berkas tetap aman."
                    },
                    headerFeedbackIsError = false
                )
            }
        }
    }

    fun executeDeleteRequest(requestId: String) {
        val current = _uiState.value
        val target = current.deleteApprovals.firstOrNull { it.requestId == requestId } ?: return
        if (target.status != DeleteApprovalStatus.APPROVED) {
            approvalRepository?.logAudit(
                event = "EXECUTE_DELETE_BLOCKED",
                detail = "Eksekusi hapus '$requestId' ditolak karena status ${target.status.name}, bukan APPROVED."
            )
            _uiState.update {
                it.copy(
                    headerFeedback = "Penghapusan diblokir: status harus APPROVED oleh Owner terlebih dahulu.",
                    headerFeedbackIsError = true
                )
            }
            return
        }

        if (!current.controlServerReachable || requestId.startsWith("del-local-")) {
            approvalRepository?.logAudit(
                event = "APPROVE_DELETE_NOT_EXECUTED",
                detail = "Control Server offline saat mencoba eksekusi '${target.targetPath}'."
            )
            _uiState.update {
                it.copy(
                    headerFeedback = "Control Server AAZ v2 (127.0.0.1:3002) diperlukan untuk mengeksekusi penghapusan berkas di Termux.",
                    headerFeedbackIsError = true
                )
            }
            return
        }

        viewModelScope.launch {
            val result = controlClient.executeApprovedDelete(requestId)
            val repo = approvalRepository
            result.onSuccess { newStatus ->
                if (repo != null) {
                    withContext(ioDispatcher) {
                        repo.executeApproved(requestId) { true }
                    }
                }
                val nextApprovals = if (repo != null) {
                    withContext(ioDispatcher) { repo.listDeleteRequests() }
                } else {
                    _uiState.value.deleteApprovals.map { item ->
                        if (item.requestId == requestId) item.copy(status = newStatus) else item
                    }
                }
                val nextAudits = if (repo != null) {
                    withContext(ioDispatcher) { repo.listAuditLogs() }
                } else {
                    listOf(
                        AuditLogUiEntry(
                            id = "audit-${System.nanoTime()}",
                            ts = GuidedBridgeIpc.formatCurrentTime(),
                            component = "delete_gate",
                            action = "EXECUTE_DELETE",
                            outcome = newStatus.name,
                            details = redactActive("Penghapusan terizin dieksekusi untuk '${target.targetPath}'.")
                        )
                    ) + _uiState.value.auditLogs
                }
                _uiState.update { state ->
                    state.copy(
                        deleteApprovals = nextApprovals,
                        auditLogs = nextAudits,
                        headerFeedback = "Penghapusan disetujui selesai dieksekusi oleh backend.",
                        headerFeedbackIsError = false
                    )
                }
            }.onFailure { err ->
                val cleanErr = redactActive(err.localizedMessage ?: "Gagal mengeksekusi penghapusan.")
                repo?.logAudit(event = "EXECUTE_DELETE_FAILED", detail = cleanErr)
                _uiState.update {
                    it.copy(headerFeedback = cleanErr, headerFeedbackIsError = true)
                }
            }
        }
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
            val errLog = redactedLog(agentLabel = "sistem", message = errMsg, isError = true)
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
        val goalLog = redactedLog(agentLabel = "sistem", message = "Tujuan (${current.mode.label}): $goal")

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
                        val reason = redactActive(outcome.fallbackReason ?: "Layanan AI langsung tidak tersedia.")
                        "Menampilkan respons contoh karena panggilan langsung gagal: $reason"
                    } else if (!outcome.fallbackReason.isNullOrBlank()) {
                        redactActive(outcome.fallbackReason)
                    } else {
                        null
                    }
                    state.copy(
                        isRunning = false,
                        activeRunId = null,
                        headerStatusText = "Selesai",
                        headerBadgeKind = HeaderBadgeKind.DONE,
                        resultText = redactActive(outcome.finalText),
                        usedFallbackNotice = fallbackBanner,
                        lastWorkerUsed = outcome.workerUsed,
                        gatewaySnapshot = state.gatewaySnapshot.copy(
                            lastRouteUsed = outcome.workerUsed.ifBlank { state.gatewaySnapshot.lastRouteUsed }
                        ),
                        totalElapsedMs = finalMs
                    )
                }
            } catch (ce: CancellationException) {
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

                val errorMsg = redactActive(mapExceptionToIndonesian(ex))
                val errLog = redactedLog(agentLabel = "sistem", message = errorMsg, isError = true)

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
        val stopLog = redactedLog(agentLabel = "sistem", message = "Dihentikan oleh pengguna", isError = true)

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
                it.copy(copyFeedback = "Hasil disalin ke clipboard (ter-redaksi).", copyFeedbackIsError = false)
            } else {
                it.copy(copyFeedback = "Belum ada hasil untuk disalin.", copyFeedbackIsError = true)
            }
        }
    }

    private fun syncApprovalsFromSqlite(repo: ApprovalRepository) {
        viewModelScope.launch {
            val savedApprovals = withContext(ioDispatcher) { repo.listDeleteRequests() }
            val savedAudits = withContext(ioDispatcher) { repo.listAuditLogs() }
            _uiState.update { state ->
                state.copy(
                    deleteApprovals = savedApprovals,
                    auditLogs = savedAudits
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
                val entry = redactedLog(
                    agentLabel = event.agentLabel,
                    message = event.message,
                    isError = event.isError
                )
                _uiState.update { it.copy(logs = it.logs + entry) }
            }
            is OrchestratorEvent.AgentStatusChanged -> {
                _uiState.update { state ->
                    val targetAgent = state.agents.firstOrNull { it.id == event.agentId }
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
                    val deptId = targetAgent?.let { StudioDefaults.mapAgentNameToDepartmentId(it.name) }
                    val updatedDepts = if (deptId != null) {
                        state.departments.map { dept ->
                            if (dept.id == deptId) {
                                dept.copy(
                                    statusLabel = event.status.label,
                                    currentTask = if (event.status == AgentStatus.BEKERJA) {
                                        "Menjalankan agen ${targetAgent.name}"
                                    } else {
                                        dept.currentTask
                                    }
                                )
                            } else {
                                dept
                            }
                        }
                    } else {
                        state.departments
                    }
                    state.copy(agents = updated, departments = updatedDepts)
                }
            }
            is OrchestratorEvent.StepCompleted -> {
                val cleanChip = event.chip.copy(output = redactActive(event.chip.output))
                _uiState.update { state ->
                    state.copy(
                        stepChips = state.stepChips + cleanChip,
                        resultText = cleanChip.output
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
        val cleanResponse = redactActive(snapshot.responseText)
        val responseUpdated = cleanResponse.isNotBlank() &&
            snapshot.responseStamp != baselineResponseStamp

        if (responseUpdated) {
            baselineResponseStamp = snapshot.responseStamp
        }

        _uiState.update { state ->
            val updatedResult = if (!isAutoRefresh && snapshot.available && cleanResponse.isNotBlank()) {
                cleanResponse
            } else if (responseUpdated && state.resultText.isBlank()) {
                cleanResponse
            } else {
                state.resultText
            }
            state.copy(
                hasStoragePermission = hasPermission,
                isRefreshing = false,
                resultText = updatedResult,
                resultSourceLabel = if (updatedResult == cleanResponse && cleanResponse.isNotBlank()) {
                    snapshot.responseSourceLabel
                } else {
                    state.resultSourceLabel
                },
                daemonStatus = snapshot.daemonStatus
            )
        }
    }

    private fun mergeServices(
        backendServices: List<ServiceStatusEntry>,
        freeLlmProbe: ServiceProbeResult,
        llamaProbe: ServiceProbeResult,
        crushWorker: WorkerAdapterState?,
        openCodeWorker: WorkerAdapterState?,
        controlReachable: Boolean
    ): List<ServiceStatusEntry> {
        val byId = backendServices.associateBy { it.serviceId }
        val freeExisting = byId["freellmapi"]
        val llamaExisting = byId["llama_cpp"]

        return listOf(
            ServiceStatusEntry(
                serviceId = "freellmapi",
                label = "FreeLLMAPI (Primary)",
                endpoint = freeLlmProbe.endpoint,
                healthy = freeLlmProbe.healthy,
                statusLabel = if (freeLlmProbe.healthy) "SEHAT" else "TERGANGGU",
                latencyMs = freeLlmProbe.latencyMs,
                autoHealCount = freeExisting?.autoHealCount ?: 0,
                detail = redactActive(freeLlmProbe.detail)
            ),
            ServiceStatusEntry(
                serviceId = "aaz_crush",
                label = "AAZ-CRUSH Adapter (Worker)",
                endpoint = crushWorker?.endpoint ?: _uiState.value.providerConfig.crushEndpoint,
                healthy = crushWorker?.healthy == true,
                statusLabel = crushWorker?.availability?.label ?: "OFFLINE",
                latencyMs = crushWorker?.latencyMs ?: 0L,
                autoHealCount = 0,
                detail = redactActive(crushWorker?.detail ?: "AAZ-CRUSH offline; Studio tetap berjalan.")
            ),
            ServiceStatusEntry(
                serviceId = "aaz_opencode",
                label = "AAZ-OpenCode Adapter (Worker)",
                endpoint = openCodeWorker?.endpoint ?: _uiState.value.providerConfig.openCodeEndpoint,
                healthy = openCodeWorker?.healthy == true,
                statusLabel = openCodeWorker?.availability?.label ?: "STANDBY",
                latencyMs = openCodeWorker?.latencyMs ?: 0L,
                autoHealCount = 0,
                detail = redactActive(openCodeWorker?.detail ?: "Siaga via HTTP :4096 atau Termux bridge.")
            ),
            ServiceStatusEntry(
                serviceId = "control_server",
                label = "Control Server AAZ v2",
                endpoint = "${AiProviderConfig.DEFAULT_CONTROL_BASE_URL}/v2/health",
                healthy = controlReachable,
                statusLabel = if (controlReachable) "AKTIF" else "TIDAK AKTIF",
                latencyMs = 0L,
                autoHealCount = 0,
                detail = if (controlReachable) "Sinkron dengan backend otonom" else "Mode lokal APK tanpa control server"
            ),
            ServiceStatusEntry(
                serviceId = "llama_cpp",
                label = "llama.cpp (Fallback Offline)",
                endpoint = llamaProbe.endpoint,
                healthy = llamaProbe.healthy,
                statusLabel = if (llamaProbe.healthy) "SIAP" else "OFFLINE",
                latencyMs = llamaProbe.latencyMs,
                autoHealCount = llamaExisting?.autoHealCount ?: 0,
                detail = redactActive(llamaProbe.detail)
            )
        )
    }

    private fun mergeDeleteApprovals(
        remote: List<DeleteApprovalUiItem>,
        local: List<DeleteApprovalUiItem>
    ): List<DeleteApprovalUiItem> {
        val remoteIds = remote.map { it.requestId }.toSet()
        val localOnly = local.filter { it.requestId !in remoteIds }
        return remote + localOnly
    }

    private fun extractHealthProbeUrl(rawEndpoint: String): String {
        return HealthMonitor.normalizeModelsProbeUrl(rawEndpoint)
    }

    private fun redactActive(text: String?): String =
        Endpoint.redact(text, _uiState.value.providerConfig.apiKey)

    private fun redactedLog(
        agentLabel: String,
        message: String,
        isError: Boolean = false
    ): TimelineLogEntry = TimelineLogEntry(
        id = "log-${System.nanoTime()}",
        timeLabel = GuidedBridgeIpc.formatCurrentTime(),
        agentLabel = agentLabel,
        message = redactActive(message),
        isError = isError
    )

    private fun mapExceptionToIndonesian(ex: Throwable): String {
        return when (ex) {
            is AiProviderException.NotGranted -> redactActive(
                ex.message ?: "Izin belum diberikan untuk mengakses layanan AI."
            )
            is AiProviderException.RateLimited -> redactActive(
                ex.message ?: "Terlalu banyak permintaan. Silakan coba beberapa saat lagi."
            )
            is AiProviderException.ServiceUnavailable -> redactActive(
                ex.message ?: "Layanan AI belum tersedia."
            )
            is AiProviderException.Aborted -> "Dihentikan oleh pengguna"
            else -> StudioDefaults.translateErrorToIndonesian(
                redactActive(ex.localizedMessage ?: "Layanan AI belum tersedia.")
            )
        }
    }

    override fun onCleared() {
        executionJob?.cancel()
        probeJob?.cancel()
        healthCollectJob?.cancel()
        healthMonitor?.stop()
        stopTimerTicker()
        approvalRepository?.close()
        super.onCleared()
    }

    companion object {
        private const val AUTO_HEAL_COOLDOWN_MS = 15_000L
    }
}
