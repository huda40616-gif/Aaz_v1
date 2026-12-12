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
    ),
    private val gatewayClientOverride: AazGatewayV1Client? = null
) : ViewModel() {

    private val orchestrator = AgenticOrchestrator(runtimeGateway)
    private val _uiState = MutableStateFlow(AgenticStudioUiState(bridgeDirPath = bridgeDirPath))
    val uiState: StateFlow<AgenticStudioUiState> = _uiState.asStateFlow()

    private var secretVault: SecretVault? = null
    private var persistence: StudioPersistence? = null
    private var approvalRepository: ApprovalRepository? = initialApprovalRepository

    /** Klien gateway v1; token selalu dibaca segar dari Secret Vault. */
    private fun gatewayClient(): AazGatewayV1Client =
        gatewayClientOverride ?: AazGatewayV1Client(
            tokenProvider = { secretVault?.loadGatewayToken().orEmpty() },
            ioDispatcher = ioDispatcher
        )

    private var healthMonitor: HealthMonitor? = null
    private var healthCollectJob: Job? = null
    private var timerJob: Job? = null
    private var executionJob: Job? = null
    private var probeJob: Job? = null
    private var runStartedEpochMs: Long = 0L
    private var eventOffsetLines: Int = 0
    private var baselineResponseStamp: String = ""

    init {
        initialApprovalRepository?.let { syncApprovalsFromSqlite(it) }
    }

    fun attachSecretVault(vault: SecretVault) {
        secretVault = vault
        // API key hanya dari Secret Vault (input Owner), tidak ada default APK.
        val savedKey = vault.loadApiKey()
        if (savedKey.isNotBlank() && savedKey != _uiState.value.providerConfig.apiKey) {
            _uiState.update { state ->
                state.copy(providerConfig = state.providerConfig.copy(apiKey = savedKey))
            }
        }
    }

    /**
     * Muat konfigurasi non-secret, mode, dan riwayat tugas gateway dari
     * penyimpanan privat agar bertahan melewati restart. API key digabung
     * dari Secret Vault, tidak pernah dari file konfigurasi ini.
     */
    fun attachPersistence(context: Context) {
        val store = StudioPersistence(context)
        persistence = store
        val savedConfig = store.loadProviderConfig()
        val savedMode = store.loadMode()
        val savedHistory = store.loadTaskHistory()
        _uiState.update { state ->
            state.copy(
                providerConfig = savedConfig?.copy(apiKey = state.providerConfig.apiKey)
                    ?: state.providerConfig,
                mode = savedMode ?: state.mode,
                taskHistory = savedHistory
            )
        }
    }

    private fun persistConfigAndMode() {
        val state = _uiState.value
        persistence?.saveProviderConfig(state.providerConfig, state.mode)
    }

    private fun recordTaskHistory(item: GatewayTaskHistoryItem) {
        val next = (listOf(item) + _uiState.value.taskHistory
            .filterNot { it.taskId == item.taskId && item.taskId.isNotBlank() })
            .take(StudioPersistence.MAX_HISTORY)
        _uiState.update { it.copy(taskHistory = next) }
        persistence?.saveTaskHistory(next)
    }

    fun attachApprovalRepository(repo: ApprovalRepository) {
        approvalRepository = repo
        syncApprovalsFromSqlite(repo)
    }

    fun startHealthMonitoring(@Suppress("UNUSED_PARAMETER") context: Context) {
        if (healthMonitor != null) return
        val monitor = HealthMonitor(
            scope = viewModelScope,
            baseUrlProvider = { _uiState.value.providerConfig.endpoint },
            // Tanpa auto-heal otomatis: control server v2 tanpa auth tidak
            // dijalankan lagi. Owner memulihkan layanan di Termux; aplikasi
            // hanya melaporkan status nyata dari probe.
            onRecover = { false },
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
     * Memeriksa kesehatan nyata Gateway v1 (3002), FreeLLMAPI (3001), dan
     * llama.cpp (8080): probe langsung + GET /v1/status?probe=1 (Bearer),
     * antrean approval, dan audit gateway. Tidak ada auto-heal otomatis dan
     * tidak ada panggilan control server v2; pemulihan layanan oleh Owner
     * di Termux, aplikasi melaporkan status apa adanya
     * (HEALTHY/DEGRADED/OFFLINE).
     */
    fun probeAndAutoHealNow(
        @Suppress("UNUSED_PARAMETER") context: Context? = null,
        @Suppress("UNUSED_PARAMETER") forceAutoHeal: Boolean = false
    ) {
        if (probeJob?.isActive == true) return
        _uiState.update { it.copy(isProbingServices = true) }

        probeJob = viewModelScope.launch {
            val currentCfg = _uiState.value.providerConfig
            val primaryBase = extractHealthProbeUrl(currentCfg.endpoint)
            val llamaBase = extractHealthProbeUrl(currentCfg.llamaFallbackEndpoint)
            val client = gatewayClient()

            val freeLlmProbe = controlClient.probeEndpoint(
                serviceId = "freellmapi",
                label = "FreeLLMAPI (Primary)",
                urlString = primaryBase,
                bearerToken = currentCfg.apiKey
            )
            val llamaProbe = controlClient.probeEndpoint(
                serviceId = "llama_cpp",
                label = "llama.cpp (Fallback Offline)",
                urlString = llamaBase
            )
            val gatewayHealth = client.health()
            val gatewayReachable = gatewayHealth.isSuccess
            val statusResult = if (gatewayReachable) client.status(probeProviders = true) else null
            val gatewayStatus = statusResult?.getOrNull()?.let { AazGatewayV1Client.parseStatus(it) }
            val statusError = statusResult?.exceptionOrNull()
            val gatewayApprovals = if (gatewayReachable) {
                client.pendingApprovals().getOrNull()
                    ?.let { AazGatewayV1Client.parseApprovals(it) }.orEmpty()
            } else {
                emptyList()
            }
            val gatewayAudit = if (gatewayReachable) {
                client.audit(limit = 30).getOrNull()?.let { parseGatewayAudit(it) }.orEmpty()
            } else {
                emptyList()
            }

            val nextServiceState = if (freeLlmProbe.healthy) ServiceState.ONLINE else ServiceState.OFFLINE
            val healNote = when {
                freeLlmProbe.healthy && gatewayReachable ->
                    "FreeLLMAPI aktif (${freeLlmProbe.latencyMs} md) dan Gateway v1 terhubung."
                freeLlmProbe.healthy ->
                    "FreeLLMAPI aktif, tetapi Gateway v1 (127.0.0.1:3002) tidak terjangkau. " +
                        "Jalankan gateway di Termux (mis. aaz-on); chat biasa akan ditandai fallback langsung."
                else ->
                    "FreeLLMAPI tidak terjangkau. Jalankan layanan di Termux (mis. aaz-on), " +
                        "lalu ketuk Periksa Layanan lagi. Aplikasi tidak menjalankan pemulihan otomatis."
            }

            val gatewaySnapshot = runtimeGateway.probeAllWorkers(
                config = currentCfg,
                bridgeDirPath = bridgeDirPath,
                hasStoragePermission = _uiState.value.hasStoragePermission,
                freeLlmProbe = freeLlmProbe,
                llamaProbe = llamaProbe,
                controlReachable = gatewayReachable
            )
            val crushWorker = gatewaySnapshot.workers.firstOrNull { it.workerId == "aaz_crush" }
            val openCodeWorker = gatewaySnapshot.workers.firstOrNull { it.workerId == "aaz_opencode" }

            val mergedServices = mergeServices(
                freeLlmProbe = freeLlmProbe,
                llamaProbe = llamaProbe,
                crushWorker = crushWorker,
                openCodeWorker = openCodeWorker,
                gatewayReachable = gatewayReachable,
                gatewayStatus = gatewayStatus,
                gatewayError = statusError ?: gatewayHealth.exceptionOrNull()
            )

            val repo = approvalRepository
            val localSqliteApprovals = repo?.let {
                withContext(ioDispatcher) { it.listDeleteRequests() }
            }.orEmpty()
            val localSqliteAudit = repo?.let {
                withContext(ioDispatcher) { it.listAuditLogs() }
            }.orEmpty()

            // Approval hapus dari gateway digabung ke antrean lokal untuk UI.
            val gatewayDeleteItems = gatewayApprovals
                .filter { it.actionType.contains("delete") || it.actionType == "remove" || it.actionType == "rmdir" }
                .map { approval ->
                    DeleteApprovalUiItem(
                        requestId = approval.id,
                        targetPath = approval.targetPath.ifBlank { "(jalur di payload gateway)" },
                        reason = approval.reason,
                        requestedBy = "gateway_v1",
                        status = DeleteApprovalStatus.PENDING_OWNER_APPROVAL,
                        createdAt = approval.createdAt
                    )
                }

            _uiState.update { state ->
                val mergedDepts = if (!gatewayStatus?.departments.isNullOrEmpty()) {
                    gatewayStatus!!.departments
                } else {
                    state.departments
                }
                val mergedApprovals = mergeDeleteApprovals(
                    (gatewayDeleteItems + localSqliteApprovals).distinctBy { it.requestId },
                    state.deleteApprovals.filter { it.requestId.startsWith("del-local-") }
                )
                val mergedAudit = when {
                    gatewayAudit.isNotEmpty() && localSqliteAudit.isNotEmpty() ->
                        (gatewayAudit + localSqliteAudit).take(50)
                    gatewayAudit.isNotEmpty() -> gatewayAudit
                    localSqliteAudit.isNotEmpty() -> localSqliteAudit
                    else -> state.auditLogs
                }
                state.copy(
                    isProbingServices = false,
                    serviceState = nextServiceState,
                    controlServerReachable = gatewayReachable,
                    services = mergedServices,
                    gatewaySnapshot = gatewaySnapshot,
                    departments = mergedDepts,
                    deleteApprovals = mergedApprovals,
                    gatewayApprovals = gatewayApprovals,
                    auditLogs = mergedAudit,
                    gatewayPanel = buildGatewayPanel(
                        gatewayReachable = gatewayReachable,
                        gatewayStatus = gatewayStatus,
                        gatewayError = statusError ?: gatewayHealth.exceptionOrNull(),
                        freeLlmProbe = freeLlmProbe,
                        llamaProbe = llamaProbe,
                        model = currentCfg.model,
                        pendingApprovals = gatewayApprovals.size,
                        lastTaskLabel = state.gatewayPanel.lastTaskLabel
                    ),
                    lastHealSummary = redactActive(healNote)
                )
            }
        }
    }

    private fun buildGatewayPanel(
        gatewayReachable: Boolean,
        gatewayStatus: GatewayStatusInfo?,
        gatewayError: Throwable?,
        freeLlmProbe: ServiceProbeResult,
        llamaProbe: ServiceProbeResult,
        model: String,
        pendingApprovals: Int,
        lastTaskLabel: String
    ): GatewayPanelState {
        fun providerLabel(name: String, probe: ServiceProbeResult): String {
            val fromGateway = gatewayStatus?.providerStatuses?.get(name)?.uppercase()
            return when {
                probe.healthy -> "HEALTHY"
                fromGateway == "HEALTHY" -> "HEALTHY"
                fromGateway == "DEGRADED" || probe.statusCode in 400..599 -> "DEGRADED"
                else -> "OFFLINE"
            }
        }
        val gatewayLabel = when {
            !gatewayReachable -> "OFFLINE"
            gatewayStatus == null -> "DEGRADED"
            else -> "HEALTHY"
        }
        val status = gatewayStatus
        val gatewayDetail = when {
            !gatewayReachable ->
                "Gateway tidak terjangkau di 127.0.0.1:3002. Jalankan gateway di Termux."
            status == null -> redactActive(
                "Gateway hidup, tetapi status terautentikasi gagal: " +
                    (gatewayError?.message ?: "token belum disetel/ditolak.")
            )
            else -> "Gateway v1 terhubung (readiness ${status?.readiness}); " +
                "${status?.pendingApprovals} approval menunggu."
        }
        val registered = status?.deviceRegistered == true
        val lastSeenAt = status?.deviceLastSeenAt.orEmpty()
        val deviceDetail = when {
            status == null -> "Status perangkat belum diketahui (gateway/token belum siap)."
            registered -> "Perangkat terdaftar di gateway" +
                (if (status?.deviceAccessibilityEnabled == true) ", AccessibilityService aktif" else ", AccessibilityService belum aktif") +
                (if (lastSeenAt.isNotBlank()) ", terakhir terlihat $lastSeenAt." else ".")
            else -> "Perangkat belum terdaftar di gateway. Simpan token di AAZ Device Control dan pastikan bridge berjalan."
        }
        return GatewayPanelState(
            gatewayLabel = gatewayLabel,
            gatewayDetail = gatewayDetail,
            freeLlmLabel = providerLabel("freellmapi", freeLlmProbe),
            llamaLabel = providerLabel("llama_cpp", llamaProbe),
            modelLabel = model.ifBlank { AiProviderConfig.DEFAULT_MODEL },
            deviceRegistered = registered,
            deviceDetail = deviceDetail,
            pendingApprovals = pendingApprovals,
            lastTaskLabel = lastTaskLabel
        )
    }

    private fun parseGatewayAudit(root: org.json.JSONObject): List<AuditLogUiEntry> {
        val arr = root.optJSONArray("audit") ?: return emptyList()
        val out = mutableListOf<AuditLogUiEntry>()
        for (i in 0 until arr.length()) {
            val obj = arr.optJSONObject(i) ?: continue
            out += AuditLogUiEntry(
                id = "gw-audit-${obj.optLong("seq", i.toLong())}",
                ts = obj.optString("ts", ""),
                component = obj.optString("actor", "gateway"),
                action = obj.optString("event", ""),
                outcome = obj.optString("task_id", "").take(8),
                details = redactActive(obj.optJSONObject("detail")?.toString().orEmpty())
            )
        }
        return out.reversed()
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
        persistConfigAndMode()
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
        persistConfigAndMode()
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
     * Mengajukan penghapusan lewat Gateway v1: POST /v1/tasks dengan action
     * delete_file -> WAITING_APPROVAL + approval Owner. Bila gateway mati /
     * token belum siap, usulan hanya tersimpan lokal (SQLite) dan ditandai
     * jelas tidak bisa dieksekusi; tidak ada jalur v2 tanpa autentikasi.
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
            val action = org.json.JSONObject().apply {
                put("type", "delete_file")
                put("path", targetPath)
                put("reason", reason)
            }
            val gatewayResult = gatewayClient().submitTask(
                goal = "Usulan penghapusan berkas: $targetPath. Alasan: $reason",
                department = "quality",
                action = action
            )
            val gatewayTask = gatewayResult.getOrNull()?.let { AazGatewayV1Client.parseTask(it) }
            val gatewayError = gatewayResult.exceptionOrNull()

            val repo = approvalRepository
            val item = if (repo != null) {
                withContext(ioDispatcher) {
                    repo.propose(
                        target = targetPath,
                        reason = reason,
                        requestedBy = "apk_v2",
                        // Tanpa approval gateway, tandai lokal agar keputusan
                        // tidak dikirim ke gateway dengan id karangan.
                        explicitId = gatewayTask?.approvalId
                            ?: "del-local-${UUID.randomUUID().toString().take(8)}"
                    )
                }
            } else {
                DeleteApprovalUiItem(
                    requestId = gatewayTask?.approvalId
                        ?: "del-local-${UUID.randomUUID().toString().take(8)}",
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
                _uiState.value.auditLogs
            }
            if (gatewayTask != null) {
                recordTaskHistory(
                    GatewayTaskHistoryItem(
                        taskId = gatewayTask.id,
                        goal = "Usulan penghapusan: $targetPath",
                        mode = _uiState.value.mode.wireValue,
                        department = gatewayTask.department,
                        status = gatewayTask.status,
                        summary = gatewayTask.summary,
                        createdAtEpochMs = System.currentTimeMillis()
                    )
                )
            }

            _uiState.update { state ->
                state.copy(
                    deletePathInput = "",
                    deleteReasonInput = "",
                    deleteApprovals = nextApprovals,
                    auditLogs = nextAudits,
                    headerFeedback = if (gatewayTask != null) {
                        "Usulan hapus '$targetPath' tercatat di gateway (task " +
                            "${gatewayTask.id.take(8)}, ${gatewayTask.status}) menunggu persetujuan Owner."
                    } else {
                        "Gateway tidak terjangkau (${redactActive(gatewayError?.message ?: "offline")}). " +
                            "Usulan hapus hanya tersimpan lokal dan TIDAK bisa dieksekusi sampai gateway hidup."
                    },
                    headerFeedbackIsError = gatewayTask == null
                )
            }
        }
    }

    fun decideDeleteRequest(requestId: String, approve: Boolean) {
        val current = _uiState.value
        val target = current.deleteApprovals.firstOrNull { it.requestId == requestId } ?: return
        if (target.status != DeleteApprovalStatus.PENDING_OWNER_APPROVAL) return

        viewModelScope.launch {
            var gatewayNote: String? = null
            if (!requestId.startsWith("del-local-")) {
                val remoteDecide = gatewayClient().decideApproval(requestId, approve)
                if (remoteDecide.isFailure) {
                    val errText = redactActive(
                        remoteDecide.exceptionOrNull()?.message
                            ?: "Gagal memproses keputusan Owner di gateway."
                    )
                    _uiState.update { state ->
                        state.copy(
                            headerFeedback = "Keputusan TIDAK tercatat di gateway: $errText",
                            headerFeedbackIsError = true
                        )
                    }
                    return@launch
                }
                gatewayNote = if (approve) {
                    "Disetujui Owner dan tercatat di gateway. Gateway sengaja TIDAK " +
                        "mengeksekusi penghapusan; hapus manual di Termux bila yakin."
                } else {
                    "Ditolak Owner dan tercatat di gateway; berkas tetap aman."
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
                _uiState.value.auditLogs
            }

            _uiState.update { state ->
                state.copy(
                    deleteApprovals = nextApprovals,
                    gatewayApprovals = state.gatewayApprovals.filterNot { it.id == requestId },
                    auditLogs = nextAudits,
                    headerFeedback = gatewayNote ?: if (approve) {
                        "Permintaan hapus lokal disetujui Owner. Gateway tidak mengeksekusi " +
                            "penghapusan; hapus manual di Termux bila yakin."
                    } else {
                        "Permintaan hapus ditolak Owner; berkas tetap aman."
                    },
                    headerFeedbackIsError = false
                )
            }
        }
    }

    /** Keputusan Owner untuk approval gateway non-hapus (Approval Center). */
    fun decideGatewayApproval(approvalId: String, approve: Boolean) {
        viewModelScope.launch {
            val result = gatewayClient().decideApproval(approvalId, approve)
            result.onSuccess {
                _uiState.update { state ->
                    state.copy(
                        gatewayApprovals = state.gatewayApprovals.filterNot { it.id == approvalId },
                        headerFeedback = if (approve) {
                            "Approval disetujui Owner dan tercatat di gateway."
                        } else {
                            "Approval ditolak Owner dan tercatat di gateway."
                        },
                        headerFeedbackIsError = false
                    )
                }
                probeAndAutoHealNow()
            }.onFailure { err ->
                _uiState.update { state ->
                    state.copy(
                        headerFeedback = redactActive(
                            err.message ?: "Gagal mencatat keputusan di gateway."
                        ),
                        headerFeedbackIsError = true
                    )
                }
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
        // Jujur: gateway v1 tidak mengeksekusi penghapusan bahkan setelah
        // approval (executor destruktif sengaja tidak diaktifkan), dan jalur
        // v2 tanpa autentikasi sudah dihapus. Tidak ada klaim "terhapus".
        approvalRepository?.logAudit(
            event = "APPROVE_DELETE_NOT_EXECUTED",
            detail = "Eksekusi hapus '${target.targetPath}' tidak dijalankan: gateway tidak mengeksekusi penghapusan."
        )
        _uiState.update {
            it.copy(
                headerFeedback = "Penghapusan TIDAK dieksekusi otomatis: gateway AAZ tidak " +
                    "menghapus berkas. Bila yakin, hapus manual di Termux: ${target.targetPath}",
                headerFeedbackIsError = true
            )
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
                gatewayNotice = null,
                resultSourceLabel = current.providerConfig.kind.label,
                totalElapsedMs = 0L,
                logs = it.logs + goalLog
            )
        }

        startTimerTicker()

        executionJob?.cancel()
        executionJob = viewModelScope.launch {
            try {
                // 1) Governance gateway dulu: daftarkan tugas Zero/Multi ke
                // POST /v1/tasks (Bearer). Gateway deterministik: rencana,
                // kebijakan, approval, audit. Jawaban AI tetap dari
                // FreeLLMAPI lokal karena gateway bukan LLM.
                val gatewayResult = gatewayClient().submitTask(goal = goal)
                val gatewayTask = gatewayResult.getOrNull()
                    ?.let { AazGatewayV1Client.parseTask(it) }
                val gatewayError = gatewayResult.exceptionOrNull()
                if (gatewayTask != null) {
                    recordTaskHistory(
                        GatewayTaskHistoryItem(
                            taskId = gatewayTask.id,
                            goal = goal,
                            mode = current.mode.wireValue,
                            department = gatewayTask.department,
                            status = gatewayTask.status,
                            summary = gatewayTask.summary,
                            createdAtEpochMs = System.currentTimeMillis()
                        )
                    )
                    val planText = gatewayTask.planSteps
                        .mapIndexed { idx, step -> "${idx + 1}. $step" }
                        .joinToString("\n")
                    val gatewayLog = redactedLog(
                        agentLabel = "gateway",
                        message = "Task gateway ${gatewayTask.id.take(8)} " +
                            "(${gatewayTask.department}) status ${gatewayTask.status}." +
                            if (planText.isNotBlank()) "\nRencana gateway:\n$planText" else ""
                    )
                    _uiState.update { state ->
                        state.copy(
                            logs = state.logs + gatewayLog,
                            controlServerReachable = true,
                            gatewayPanel = state.gatewayPanel.copy(
                                gatewayLabel = "HEALTHY",
                                lastTaskLabel = "Task ${gatewayTask.id.take(8)} " +
                                    "${gatewayTask.status} (${gatewayTask.department})"
                            ),
                            resultSourceLabel = "Gateway v1 task ${gatewayTask.id.take(8)} + " +
                                current.providerConfig.kind.label
                        )
                    }
                    if (gatewayTask.status == "WAITING_APPROVAL" ||
                        gatewayTask.status == "REJECTED" ||
                        gatewayTask.status == "BLOCKED"
                    ) {
                        // Governance menghentikan eksekusi: jangan bypass.
                        stopTimerTicker()
                        runStartedEpochMs = 0L
                        val notice = when (gatewayTask.status) {
                            "WAITING_APPROVAL" ->
                                "Gateway menahan tugas ini menunggu persetujuan Owner " +
                                    "(approval ${gatewayTask.approvalId?.take(8) ?: "-"}). " +
                                    "Buka tab Gerbang Hapus / Approval Center untuk memutuskan. " +
                                    "AI tidak dijalankan sebelum keputusan Owner."
                            "REJECTED" ->
                                "Gateway menolak tugas ini berdasarkan kebijakan. AI tidak dijalankan."
                            else ->
                                "Gateway memblokir tugas ini. AI tidak dijalankan."
                        }
                        _uiState.update { state ->
                            state.copy(
                                isRunning = false,
                                activeRunId = null,
                                headerStatusText = gatewayTask.status,
                                headerBadgeKind = HeaderBadgeKind.ERROR,
                                headerFeedback = notice,
                                headerFeedbackIsError = true,
                                gatewayNotice = notice,
                                resultText = notice +
                                    if (gatewayTask.summary.isNotBlank()) {
                                        "\n\n${gatewayTask.summary}"
                                    } else {
                                        ""
                                    },
                                totalElapsedMs = _uiState.value.totalElapsedMs
                            )
                        }
                        probeAndAutoHealNow()
                        return@launch
                    }
                } else {
                    // Gateway mati/token salah: chat AI biasa boleh lanjut
                    // langsung ke FreeLLMAPI, TAPI ditandai jelas di UI/log.
                    // Aksi sensitif (hapus/transaksi/perangkat) tidak pernah
                    // lewat jalur fallback ini.
                    val noticeText = "Gateway tidak terjangkau: " +
                        redactActive(gatewayError?.message ?: "offline") +
                        " Chat AI biasa dilanjutkan LANGSUNG ke FreeLLMAPI tanpa " +
                        "governance gateway (fallback ditandai)."
                    val fallbackLog = redactedLog(
                        agentLabel = "gateway",
                        message = noticeText,
                        isError = true
                    )
                    _uiState.update { state ->
                        state.copy(
                            logs = state.logs + fallbackLog,
                            gatewayNotice = noticeText,
                            gatewayPanel = state.gatewayPanel.copy(
                                gatewayLabel = "OFFLINE",
                                gatewayDetail = noticeText
                            ),
                            resultSourceLabel = "FALLBACK langsung FreeLLMAPI (tanpa gateway)"
                        )
                    }
                    approvalRepository?.logAudit(
                        event = "GATEWAY_FALLBACK_DIRECT_CHAT",
                        detail = noticeText
                    )
                }

                // 2) Jawaban AI (Zero/Multi) via provider lokal.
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
                    val gatewayBanner = _uiState.value.gatewayNotice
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
                        usedFallbackNotice = listOfNotNull(gatewayBanner, fallbackBanner)
                            .joinToString("\n").ifBlank { null },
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
                gatewayNotice = null,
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
        freeLlmProbe: ServiceProbeResult,
        llamaProbe: ServiceProbeResult,
        crushWorker: WorkerAdapterState?,
        openCodeWorker: WorkerAdapterState?,
        gatewayReachable: Boolean,
        gatewayStatus: GatewayStatusInfo?,
        gatewayError: Throwable?
    ): List<ServiceStatusEntry> {
        fun labelFor(probe: ServiceProbeResult): String = when {
            probe.healthy -> "HEALTHY"
            probe.statusCode in 400..599 -> "DEGRADED"
            else -> "OFFLINE"
        }
        val gatewayLabel = when {
            !gatewayReachable -> "OFFLINE"
            gatewayStatus == null -> "DEGRADED"
            else -> "HEALTHY"
        }
        return listOf(
            ServiceStatusEntry(
                serviceId = "gateway_v1",
                label = "Gateway AAZ v1 (3002)",
                endpoint = "${AiProviderConfig.DEFAULT_CONTROL_BASE_URL}/v1/health",
                healthy = gatewayLabel == "HEALTHY",
                statusLabel = gatewayLabel,
                latencyMs = 0L,
                autoHealCount = 0,
                detail = redactActive(
                    when {
                        gatewayStatus != null ->
                            "Terhubung (Bearer); readiness ${gatewayStatus.readiness}, " +
                                "${gatewayStatus.pendingApprovals} approval menunggu, " +
                                "perangkat ${if (gatewayStatus.deviceRegistered) "terdaftar" else "belum terdaftar"}."
                        gatewayReachable ->
                            "Health OK, status terautentikasi gagal: " +
                                (gatewayError?.message ?: "token belum disetel/ditolak.")
                        else -> "Tidak terjangkau. Jalankan gateway di Termux (mis. aaz-on)."
                    }
                )
            ),
            ServiceStatusEntry(
                serviceId = "freellmapi",
                label = "FreeLLMAPI (Primary)",
                endpoint = freeLlmProbe.endpoint,
                healthy = freeLlmProbe.healthy,
                statusLabel = labelFor(freeLlmProbe),
                latencyMs = freeLlmProbe.latencyMs,
                autoHealCount = 0,
                detail = redactActive(freeLlmProbe.detail)
            ),
            ServiceStatusEntry(
                serviceId = "llama_cpp",
                label = "llama.cpp (Fallback Offline)",
                endpoint = llamaProbe.endpoint,
                healthy = llamaProbe.healthy,
                statusLabel = labelFor(llamaProbe),
                latencyMs = llamaProbe.latencyMs,
                autoHealCount = 0,
                detail = redactActive(llamaProbe.detail)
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

}
