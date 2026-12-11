package org.agenticai.zero

import java.net.HttpURLConnection
import java.net.URL
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.async
import kotlinx.coroutines.awaitAll
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.withContext

/**
 * Target perutean pada Runtime Gateway AAZ v2.
 * Mendukung mode otomatis Smart Router maupun penunjukan worker spesifik
 * (FreeLLMAPI, AAZ-CRUSH, AAZ-OpenCode, llama.cpp offline) dengan failover aman.
 */
enum class GatewayRouteTarget(
    val wireId: String,
    val label: String,
    val shortLabel: String
) {
    AUTO_SMART_ROUTER(
        wireId = "auto_smart_router",
        label = "Auto · Runtime Gateway (Smart Router)",
        shortLabel = "Auto Gateway"
    ),
    FREELLMAPI_PRIMARY(
        wireId = "freellmapi",
        label = "FreeLLMAPI Primary (127.0.0.1:3001)",
        shortLabel = "FreeLLMAPI"
    ),
    AAZ_CRUSH_WORKER(
        wireId = "aaz_crush",
        label = "AAZ-CRUSH Worker (127.0.0.1:3003)",
        shortLabel = "AAZ-CRUSH"
    ),
    AAZ_OPENCODE_WORKER(
        wireId = "aaz_opencode",
        label = "AAZ-OpenCode Worker (127.0.0.1:4096)",
        shortLabel = "AAZ-OpenCode"
    ),
    LLAMA_CPP_OFFLINE(
        wireId = "llama_cpp",
        label = "llama.cpp Offline Fallback (127.0.0.1:8080)",
        shortLabel = "llama.cpp"
    )
}

enum class WorkerAvailability(val label: String) {
    ONLINE("AKTIF"),
    STANDBY("SIAGA IPC"),
    OFFLINE("OFFLINE"),
    DISABLED("NONAKTIF")
}

data class WorkerAdapterState(
    val workerId: String,
    val displayName: String,
    val adapterType: String,
    val endpoint: String,
    val enabled: Boolean,
    val healthy: Boolean,
    val availability: WorkerAvailability,
    val latencyMs: Long = 0L,
    val detail: String = "",
    val capabilities: List<String> = emptyList()
)

data class RuntimeGatewaySnapshot(
    val activeTarget: GatewayRouteTarget = GatewayRouteTarget.AUTO_SMART_ROUTER,
    val workers: List<WorkerAdapterState> = StudioDefaults.defaultWorkerAdapters(),
    val lastRouteUsed: String = "Smart Router (FreeLLMAPI -> llama.cpp)",
    val offlineFailoverActive: Boolean = false
) {
    val onlineCount: Int
        get() = workers.count { it.healthy || it.availability == WorkerAvailability.STANDBY }

    val totalEnabledCount: Int
        get() = workers.count { it.enabled }

    fun summaryText(): String {
        val activeNames = workers.filter { it.healthy }.joinToString(", ") { it.displayName }
        val standbyNames = workers
            .filter { !it.healthy && it.availability == WorkerAvailability.STANDBY }
            .joinToString(", ") { it.displayName }
        return buildString {
            append("Gateway: ${activeTarget.shortLabel} | Aktif: $onlineCount/${workers.size}")
            if (activeNames.isNotEmpty()) {
                append(" ($activeNames)")
            } else if (standbyNames.isNotEmpty()) {
                append(" ($standbyNames)")
            } else {
                append(" (Mode tahan-offline aktif)")
            }
        }
    }
}

interface WorkerRuntimeAdapter {
    val workerId: String
    val displayName: String
    val adapterType: String

    suspend fun probe(
        endpoint: String,
        enabled: Boolean,
        bridgeDirPath: String,
        hasStoragePermission: Boolean
    ): WorkerAdapterState

    suspend fun invoke(
        request: AiCompletionRequest,
        targetEndpoint: String
    ): AiCompletionOutput
}

internal object LoopbackProbeHelper {
    fun probeAnyGet(
        urls: List<String>,
        connectTimeoutMs: Int = 1_500,
        readTimeoutMs: Int = 2_000
    ): ServiceProbeResult? {
        var lastFailure: ServiceProbeResult? = null
        for (urlStr in urls) {
            if (!EndpointSecurityValidator.isAllowedEndpointUrl(urlStr)) {
                lastFailure = ServiceProbeResult(
                    serviceId = "probe",
                    label = urlStr,
                    endpoint = urlStr,
                    healthy = false,
                    statusCode = 0,
                    latencyMs = 0L,
                    detail = "Endpoint ditolak kebijakan cleartext loopback."
                )
                continue
            }
            val started = System.currentTimeMillis()
            var conn: HttpURLConnection? = null
            try {
                conn = (URL(urlStr).openConnection() as HttpURLConnection).apply {
                    requestMethod = "GET"
                    connectTimeout = connectTimeoutMs
                    readTimeout = readTimeoutMs
                    setRequestProperty("Accept", "application/json")
                }
                val code = conn.responseCode
                val latency = maxOf(0L, System.currentTimeMillis() - started)
                if (code in 200..299) {
                    return ServiceProbeResult(
                        serviceId = "probe",
                        label = urlStr,
                        endpoint = urlStr,
                        healthy = true,
                        statusCode = code,
                        latencyMs = latency,
                        detail = "Aktif (HTTP $code)"
                    )
                }
                lastFailure = ServiceProbeResult(
                    serviceId = "probe",
                    label = urlStr,
                    endpoint = urlStr,
                    healthy = false,
                    statusCode = code,
                    latencyMs = latency,
                    detail = "HTTP $code dari $urlStr"
                )
            } catch (e: Exception) {
                val latency = maxOf(0L, System.currentTimeMillis() - started)
                lastFailure = ServiceProbeResult(
                    serviceId = "probe",
                    label = urlStr,
                    endpoint = urlStr,
                    healthy = false,
                    statusCode = 0,
                    latencyMs = latency,
                    detail = SecretRedactor.redact(e.localizedMessage ?: e.javaClass.simpleName)
                )
            } finally {
                runCatching { conn?.disconnect() }
            }
        }
        return lastFailure
    }

    fun normalizeRootBase(rawEndpoint: String): String {
        val trimmed = rawEndpoint.trim().trimEnd('/')
        return when {
            trimmed.endsWith("/v1/chat/completions", ignoreCase = true) ->
                trimmed.removeSuffix("/v1/chat/completions")
            trimmed.endsWith("/chat/completions", ignoreCase = true) ->
                trimmed.removeSuffix("/chat/completions")
            trimmed.endsWith("/v1", ignoreCase = true) ->
                trimmed.removeSuffix("/v1")
            else -> trimmed
        }
    }
}

/**
 * Adapter AAZ-CRUSH untuk worker CLI/HTTP lokal (`127.0.0.1:3003`).
 * Memakai ulang [OpenAiCompatibleHttpProvider] tanpa duplikasi klien HTTP dan tetap aman
 * ketika worker CRUSH sedang offline.
 */
class AazCrushAdapter(
    private val httpProvider: AiServiceProvider = OpenAiCompatibleHttpProvider(),
    private val ioDispatcher: CoroutineDispatcher = Dispatchers.IO,
    private val customProbe: ((String) -> ServiceProbeResult?)? = null
) : WorkerRuntimeAdapter {

    override val workerId: String = "aaz_crush"
    override val displayName: String = "AAZ-CRUSH"
    override val adapterType: String = "CRUSH Adapter"

    override suspend fun probe(
        endpoint: String,
        enabled: Boolean,
        bridgeDirPath: String,
        hasStoragePermission: Boolean
    ): WorkerAdapterState = withContext(ioDispatcher) {
        val cleanEndpoint = endpoint.trim().ifEmpty { AiProviderConfig.DEFAULT_CRUSH_ENDPOINT }
        if (!enabled) {
            return@withContext WorkerAdapterState(
                workerId = workerId,
                displayName = displayName,
                adapterType = adapterType,
                endpoint = cleanEndpoint,
                enabled = false,
                healthy = false,
                availability = WorkerAvailability.DISABLED,
                detail = "Adapter AAZ-CRUSH dinonaktifkan pada pengaturan Penyedia AI.",
                capabilities = listOf("code-edit", "cli-tools", "refactor")
            )
        }

        val rootBase = LoopbackProbeHelper.normalizeRootBase(cleanEndpoint)
        val probeCandidates = listOf("$rootBase/health", "$rootBase/v1/models")
        val res = customProbe?.invoke(cleanEndpoint) ?: LoopbackProbeHelper.probeAnyGet(probeCandidates)
        val healthy = res?.healthy == true
        WorkerAdapterState(
            workerId = workerId,
            displayName = displayName,
            adapterType = adapterType,
            endpoint = cleanEndpoint,
            enabled = true,
            healthy = healthy,
            availability = if (healthy) WorkerAvailability.ONLINE else WorkerAvailability.OFFLINE,
            latencyMs = res?.latencyMs ?: 0L,
            detail = if (healthy) {
                "Worker AAZ-CRUSH aktif (${res?.latencyMs ?: 0} md)."
            } else {
                "AAZ-CRUSH offline (${SecretRedactor.redact(res?.detail ?: "tidak terjangkau")}); Studio tetap berjalan lewat worker lain."
            },
            capabilities = listOf("code-edit", "cli-tools", "refactor")
        )
    }

    override suspend fun invoke(
        request: AiCompletionRequest,
        targetEndpoint: String
    ): AiCompletionOutput {
        val cleanEndpoint = targetEndpoint.trim().ifEmpty { AiProviderConfig.DEFAULT_CRUSH_ENDPOINT }
        val routedReq = request.copy(
            config = request.config.copy(
                endpoint = cleanEndpoint,
                connectTimeoutMs = minOf(request.config.connectTimeoutMs, 6_000),
                readTimeoutMs = minOf(request.config.readTimeoutMs, 45_000)
            )
        )
        val reply = httpProvider.generate(routedReq)
        return AiCompletionOutput(
            text = reply,
            usedFallback = false,
            fallbackReason = null,
            usedOfflineLlama = false,
            workerUsed = displayName
        )
    }
}

/**
 * Adapter AAZ-OpenCode untuk server lokal `aaz-opencode` (`127.0.0.1:4096`)
 * dan pemantauan cadangan runner Termux `bridge_daemon.py` (`aaz-opencode run --format json`).
 */
class AazOpenCodeAdapter(
    private val httpProvider: AiServiceProvider = OpenAiCompatibleHttpProvider(),
    private val ioDispatcher: CoroutineDispatcher = Dispatchers.IO,
    private val customProbe: ((String) -> ServiceProbeResult?)? = null
) : WorkerRuntimeAdapter {

    override val workerId: String = "aaz_opencode"
    override val displayName: String = "AAZ-OpenCode"
    override val adapterType: String = "OpenCode Adapter"

    override suspend fun probe(
        endpoint: String,
        enabled: Boolean,
        bridgeDirPath: String,
        hasStoragePermission: Boolean
    ): WorkerAdapterState = withContext(ioDispatcher) {
        val cleanEndpoint = endpoint.trim().ifEmpty { AiProviderConfig.DEFAULT_OPENCODE_ENDPOINT }
        if (!enabled) {
            return@withContext WorkerAdapterState(
                workerId = workerId,
                displayName = displayName,
                adapterType = adapterType,
                endpoint = cleanEndpoint,
                enabled = false,
                healthy = false,
                availability = WorkerAvailability.DISABLED,
                detail = "Adapter AAZ-OpenCode dinonaktifkan pada pengaturan Penyedia AI.",
                capabilities = listOf("opencode-run", "multi-agent", "termux-ipc")
            )
        }

        val rootBase = LoopbackProbeHelper.normalizeRootBase(cleanEndpoint)
        val probeCandidates = listOf(
            "$rootBase/global/health",
            "$rootBase/health",
            "$rootBase/v1/models"
        )
        val res = customProbe?.invoke(cleanEndpoint) ?: LoopbackProbeHelper.probeAnyGet(probeCandidates)
        if (res?.healthy == true) {
            return@withContext WorkerAdapterState(
                workerId = workerId,
                displayName = displayName,
                adapterType = adapterType,
                endpoint = cleanEndpoint,
                enabled = true,
                healthy = true,
                availability = WorkerAvailability.ONLINE,
                latencyMs = res.latencyMs,
                detail = "Server AAZ-OpenCode aktif (${res.latencyMs} md).",
                capabilities = listOf("opencode-run", "multi-agent", "termux-ipc")
            )
        }

        // Cek apakah runner aaz-opencode via Termux bridge_daemon.py siap di /guided_bridge/status.json
        val bridgeSnapshot = if (hasStoragePermission) {
            runCatching {
                GuidedBridgeIpc.readSnapshot(
                    bridgeDirPath = bridgeDirPath,
                    hasPermission = true,
                    eventOffsetLines = 0
                )
            }.getOrNull()
        } else {
            null
        }
        if (bridgeSnapshot?.available == true && bridgeSnapshot.daemonStatus.available) {
            return@withContext WorkerAdapterState(
                workerId = workerId,
                displayName = displayName,
                adapterType = adapterType,
                endpoint = cleanEndpoint,
                enabled = true,
                healthy = false,
                availability = WorkerAvailability.STANDBY,
                latencyMs = res?.latencyMs ?: 0L,
                detail = "HTTP OpenCode offline; Termux Bridge IPC (${bridgeSnapshot.daemonStatus.status}) siap menjalankan aaz-opencode.",
                capabilities = listOf("opencode-run", "multi-agent", "termux-ipc")
            )
        }

        WorkerAdapterState(
            workerId = workerId,
            displayName = displayName,
            adapterType = adapterType,
            endpoint = cleanEndpoint,
            enabled = true,
            healthy = false,
            availability = WorkerAvailability.OFFLINE,
            latencyMs = res?.latencyMs ?: 0L,
            detail = "AAZ-OpenCode offline (${SecretRedactor.redact(res?.detail ?: "tidak terjangkau")}); fallback ke FreeLLMAPI/llama.cpp.",
            capabilities = listOf("opencode-run", "multi-agent", "termux-ipc")
        )
    }

    override suspend fun invoke(
        request: AiCompletionRequest,
        targetEndpoint: String
    ): AiCompletionOutput {
        val cleanEndpoint = targetEndpoint.trim().ifEmpty { AiProviderConfig.DEFAULT_OPENCODE_ENDPOINT }
        val routedReq = request.copy(
            config = request.config.copy(
                endpoint = cleanEndpoint,
                connectTimeoutMs = minOf(request.config.connectTimeoutMs, 6_000),
                readTimeoutMs = minOf(request.config.readTimeoutMs, 45_000)
            )
        )
        val reply = httpProvider.generate(routedReq)
        return AiCompletionOutput(
            text = reply,
            usedFallback = false,
            fallbackReason = null,
            usedOfflineLlama = false,
            workerUsed = displayName
        )
    }
}

/**
 * Runtime Gateway AAZ v2 yang menyatukan perutean antar worker
 * (FreeLLMAPI, AAZ-CRUSH, AAZ-OpenCode, llama.cpp offline, dan Bridge Termux)
 * dengan ketahanan penuh saat satu atau lebih worker sedang offline.
 */
class AazRuntimeGateway(
    private val aiProvider: AiServiceProvider = SwappableAiProviderRegistry(),
    private val crushAdapter: WorkerRuntimeAdapter = AazCrushAdapter(),
    private val openCodeAdapter: WorkerRuntimeAdapter = AazOpenCodeAdapter(),
    private val ioDispatcher: CoroutineDispatcher = Dispatchers.IO
) : AiServiceProvider {

    override val providerId: String = "aaz_runtime_gateway"

    override suspend fun generate(request: AiCompletionRequest): String {
        return generateWithMetadata(request).text
    }

    override suspend fun generateWithMetadata(request: AiCompletionRequest): AiCompletionOutput {
        val cfg = request.config
        if (cfg.kind == AiProviderKind.FIREBASE_REQUIRED_PLACEHOLDER ||
            cfg.kind == AiProviderKind.OPENAI_COMPATIBLE_HTTP
        ) {
            return aiProvider.generateWithMetadata(request)
        }

        return when (cfg.gatewayRouteTarget) {
            GatewayRouteTarget.AUTO_SMART_ROUTER,
            GatewayRouteTarget.FREELLMAPI_PRIMARY -> {
                val primaryOut = aiProvider.generateWithMetadata(request)
                if (!primaryOut.usedFallback) {
                    return primaryOut.copy(
                        workerUsed = if (primaryOut.usedOfflineLlama) "llama.cpp (Offline)" else "FreeLLMAPI"
                    )
                }
                primaryOut.copy(workerUsed = "Fallback Terlabel")
            }

            GatewayRouteTarget.AAZ_CRUSH_WORKER -> {
                executeWorkerWithFailover(
                    request = request,
                    workerLabel = "AAZ-CRUSH",
                    enabled = cfg.enableCrushWorker,
                    invokeWorker = { crushAdapter.invoke(request, cfg.crushEndpoint) }
                )
            }

            GatewayRouteTarget.AAZ_OPENCODE_WORKER -> {
                executeWorkerWithFailover(
                    request = request,
                    workerLabel = "AAZ-OpenCode",
                    enabled = cfg.enableOpenCodeWorker,
                    invokeWorker = { openCodeAdapter.invoke(request, cfg.openCodeEndpoint) }
                )
            }

            GatewayRouteTarget.LLAMA_CPP_OFFLINE -> {
                val llamaUrl = cfg.llamaFallbackEndpoint.trim().ifEmpty {
                    AiProviderConfig.DEFAULT_LLAMA_FALLBACK_ENDPOINT
                }
                try {
                    val directLlama = aiProvider.generateWithMetadata(
                        request.copy(
                            config = cfg.copy(
                                kind = AiProviderKind.OPENAI_COMPATIBLE_HTTP,
                                endpoint = llamaUrl,
                                apiKey = "",
                                connectTimeoutMs = minOf(cfg.connectTimeoutMs, 6_000),
                                readTimeoutMs = minOf(cfg.readTimeoutMs, 45_000)
                            )
                        )
                    )
                    directLlama.copy(
                        usedOfflineLlama = true,
                        workerUsed = "llama.cpp (Offline)"
                    )
                } catch (ce: CancellationException) {
                    throw ce
                } catch (ab: AiProviderException.Aborted) {
                    throw ab
                } catch (ex: Exception) {
                    val reason = SecretRedactor.redact(ex.message ?: "llama.cpp offline tidak terjangkau.")
                    val fallback = aiProvider.generateWithMetadata(request)
                    fallback.copy(
                        fallbackReason = "llama.cpp ($llamaUrl) offline ($reason); dialihkan oleh Runtime Gateway. ${fallback.fallbackReason.orEmpty()}".trim()
                    )
                }
            }
        }
    }

    private suspend fun executeWorkerWithFailover(
        request: AiCompletionRequest,
        workerLabel: String,
        enabled: Boolean,
        invokeWorker: suspend () -> AiCompletionOutput
    ): AiCompletionOutput {
        if (enabled) {
            try {
                return invokeWorker()
            } catch (ce: CancellationException) {
                throw ce
            } catch (ab: AiProviderException.Aborted) {
                throw ab
            } catch (workerErr: Exception) {
                val workerReason = SecretRedactor.redact(
                    workerErr.message ?: "Worker $workerLabel sedang offline."
                )
                val fallback = aiProvider.generateWithMetadata(request)
                val chainNote = "Worker $workerLabel offline ($workerReason); Runtime Gateway mengalihkan ke " +
                    if (fallback.usedOfflineLlama) "llama.cpp lokal"
                    else if (!fallback.usedFallback) "FreeLLMAPI"
                    else "respons cadangan berlabel"
                return fallback.copy(
                    fallbackReason = if (fallback.fallbackReason.isNullOrBlank()) {
                        chainNote
                    } else {
                        "$chainNote. ${fallback.fallbackReason}"
                    },
                    workerUsed = if (!fallback.usedFallback) {
                        if (fallback.usedOfflineLlama) "llama.cpp (Failover)" else "FreeLLMAPI (Failover)"
                    } else {
                        "Fallback Terlabel"
                    }
                )
            }
        }
        val fallback = aiProvider.generateWithMetadata(request)
        return fallback.copy(
            fallbackReason = "Worker $workerLabel nonaktif; dialihkan oleh Runtime Gateway. ${fallback.fallbackReason.orEmpty()}".trim()
        )
    }

    suspend fun probeAllWorkers(
        config: AiProviderConfig,
        bridgeDirPath: String,
        hasStoragePermission: Boolean,
        freeLlmProbe: ServiceProbeResult,
        llamaProbe: ServiceProbeResult,
        controlReachable: Boolean
    ): RuntimeGatewaySnapshot = withContext(ioDispatcher) {
        coroutineScope {
            val crushDeferred = async {
                crushAdapter.probe(
                    endpoint = config.crushEndpoint,
                    enabled = config.enableCrushWorker,
                    bridgeDirPath = bridgeDirPath,
                    hasStoragePermission = hasStoragePermission
                )
            }
            val openCodeDeferred = async {
                openCodeAdapter.probe(
                    endpoint = config.openCodeEndpoint,
                    enabled = config.enableOpenCodeWorker,
                    bridgeDirPath = bridgeDirPath,
                    hasStoragePermission = hasStoragePermission
                )
            }
            val bridgeStateDeferred = async {
                probeBridgeWorker(bridgeDirPath, hasStoragePermission)
            }

            val (crushState, openCodeState, bridgeState) = awaitAll(
                crushDeferred,
                openCodeDeferred,
                bridgeStateDeferred
            )

            val freeState = WorkerAdapterState(
                workerId = "freellmapi",
                displayName = "FreeLLMAPI",
                adapterType = "HTTP Primary",
                endpoint = freeLlmProbe.endpoint,
                enabled = true,
                healthy = freeLlmProbe.healthy,
                availability = if (freeLlmProbe.healthy) WorkerAvailability.ONLINE else WorkerAvailability.OFFLINE,
                latencyMs = freeLlmProbe.latencyMs,
                detail = SecretRedactor.redact(freeLlmProbe.detail),
                capabilities = listOf("chat", "auto-router", "free-tier")
            )
            val llamaState = WorkerAdapterState(
                workerId = "llama_cpp",
                displayName = "llama.cpp",
                adapterType = "Offline Local",
                endpoint = llamaProbe.endpoint,
                enabled = config.enableOfflineLlamaFallback,
                healthy = llamaProbe.healthy,
                availability = when {
                    !config.enableOfflineLlamaFallback -> WorkerAvailability.DISABLED
                    llamaProbe.healthy -> WorkerAvailability.ONLINE
                    else -> WorkerAvailability.OFFLINE
                },
                latencyMs = llamaProbe.latencyMs,
                detail = SecretRedactor.redact(llamaProbe.detail),
                capabilities = listOf("offline-gguf", "arm64")
            )
            val controlState = WorkerAdapterState(
                workerId = "control_server",
                displayName = "Control Server",
                adapterType = "AAZ v2 API",
                endpoint = "${AiProviderConfig.DEFAULT_CONTROL_BASE_URL}/v2/health",
                enabled = true,
                healthy = controlReachable,
                availability = if (controlReachable) WorkerAvailability.ONLINE else WorkerAvailability.OFFLINE,
                detail = if (controlReachable) {
                    "Control Server v2 sinkron (heal & delete gate)."
                } else {
                    "Control Server offline; mode SQLite lokal APK tetap aktif."
                },
                capabilities = listOf("self-heal", "delete-gate", "audit")
            )

            val workers = listOf(
                freeState,
                crushState,
                openCodeState,
                llamaState,
                controlState,
                bridgeState
            )

            RuntimeGatewaySnapshot(
                activeTarget = config.gatewayRouteTarget,
                workers = workers,
                lastRouteUsed = config.gatewayRouteTarget.label,
                offlineFailoverActive = !freeLlmProbe.healthy && (
                    llamaState.healthy || crushState.healthy || openCodeState.healthy
                    )
            )
        }
    }

    private fun probeBridgeWorker(
        bridgeDirPath: String,
        hasStoragePermission: Boolean
    ): WorkerAdapterState {
        if (!hasStoragePermission) {
            return WorkerAdapterState(
                workerId = "termux_bridge",
                displayName = "Termux Bridge",
                adapterType = "File IPC",
                endpoint = bridgeDirPath,
                enabled = true,
                healthy = false,
                availability = WorkerAvailability.STANDBY,
                detail = "Siaga opsional; izin penyimpanan belum dibuka.",
                capabilities = listOf("inbox-ipc", "opencode-daemon")
            )
        }
        val snapshot = runCatching {
            GuidedBridgeIpc.readSnapshot(
                bridgeDirPath = bridgeDirPath,
                hasPermission = true,
                eventOffsetLines = 0
            )
        }.getOrNull()

        val active = snapshot?.available == true && snapshot.daemonStatus.available
        return WorkerAdapterState(
            workerId = "termux_bridge",
            displayName = "Termux Bridge",
            adapterType = "File IPC",
            endpoint = bridgeDirPath,
            enabled = true,
            healthy = active,
            availability = if (active) WorkerAvailability.ONLINE else WorkerAvailability.STANDBY,
            detail = if (active) {
                "Bridge Termux (${snapshot?.daemonStatus?.status ?: "idle"}) siap."
            } else {
                "Direktori bridge siap tanpa menghalangi mode HTTP langsung."
            },
            capabilities = listOf("inbox-ipc", "opencode-daemon")
        )
    }
}
