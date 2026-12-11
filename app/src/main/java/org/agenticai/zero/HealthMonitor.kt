package org.agenticai.zero

import android.content.Context
import android.content.Intent
import java.net.HttpURLConnection
import java.net.URL
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

enum class ServiceState(val label: String) {
    UNKNOWN("Memeriksa"),
    ONLINE("Siap"),
    OFFLINE("Offline"),
    RECOVERING("Memulihkan...")
}

/**
 * Peluncur layanan Termux latar belakang via `com.termux.RUN_COMMAND`.
 * Memerlukan `allow-external-apps=true` di `~/.termux/termux.properties` serta izin
 * `com.termux.permission.RUN_COMMAND` di AndroidManifest.xml.
 */
object TermuxLauncher {
    fun startFreeLlmApi(context: Context): Boolean {
        val appCtx = context.applicationContext
        return try {
            val runIntent = Intent("com.termux.RUN_COMMAND").apply {
                setClassName("com.termux", "com.termux.app.RunCommandService")
                putExtra("com.termux.RUN_COMMAND_PATH", "/data/data/com.termux/files/usr/bin/bash")
                putExtra(
                    "com.termux.RUN_COMMAND_ARGUMENTS",
                    arrayOf(
                        "-lc",
                        "python3 -m self_management.control_server --heal-once >/dev/null 2>&1 || true"
                    )
                )
                putExtra(
                    "com.termux.RUN_COMMAND_WORKDIR",
                    "/data/data/com.termux/files/home/agentic-ai-zero-pilot-work"
                )
                putExtra("com.termux.RUN_COMMAND_BACKGROUND", true)
            }
            val resolved = appCtx.packageManager.resolveService(runIntent, 0)
            if (resolved != null) {
                appCtx.startService(runIntent)
                true
            } else {
                false
            }
        } catch (e: Exception) {
            false
        }
    }
}

/**
 * Pemantau kesehatan otomatis dengan backoff eksponensial (5s -> 30s saat ONLINE, 2x hingga 300s saat OFFLINE)
 * dan pemulihan otomatis (`onRecover`) tanpa prompt.
 */
class HealthMonitor(
    private val scope: CoroutineScope,
    private val baseUrlProvider: () -> String,
    private val onRecover: suspend () -> Boolean,
    private val ioDispatcher: CoroutineDispatcher = Dispatchers.IO,
    private val customProbe: ((String) -> Boolean)? = null
) {
    private val _state = MutableStateFlow(ServiceState.UNKNOWN)
    val state: StateFlow<ServiceState> = _state.asStateFlow()
    private var job: Job? = null

    fun start() {
        if (job?.isActive == true) return
        job = scope.launch(ioDispatcher) {
            var delayMs = 5_000L
            while (isActive) {
                if (probeOnce(baseUrlProvider())) {
                    _state.value = ServiceState.ONLINE
                    delayMs = 30_000L
                } else {
                    _state.value = ServiceState.RECOVERING
                    val triggered = try {
                        onRecover()
                    } catch (e: Exception) {
                        false
                    }
                    delay(2_000L)
                    if (probeOnce(baseUrlProvider())) {
                        _state.value = ServiceState.ONLINE
                        delayMs = 30_000L
                    } else {
                        _state.value = if (triggered) ServiceState.RECOVERING else ServiceState.OFFLINE
                        delayMs = (delayMs * 2).coerceAtMost(300_000L)
                    }
                }
                delay(delayMs)
            }
        }
    }

    suspend fun probeAndRecoverOnce(): ServiceState = withContext(ioDispatcher) {
        val base = baseUrlProvider()
        if (probeOnce(base)) {
            _state.value = ServiceState.ONLINE
            return@withContext ServiceState.ONLINE
        }
        _state.value = ServiceState.RECOVERING
        val triggered = try {
            onRecover()
        } catch (e: Exception) {
            false
        }
        if (probeOnce(base)) {
            _state.value = ServiceState.ONLINE
            ServiceState.ONLINE
        } else {
            val next = if (triggered) ServiceState.RECOVERING else ServiceState.OFFLINE
            _state.value = next
            next
        }
    }

    fun stop() {
        job?.cancel()
        job = null
    }

    internal fun probeOnce(rawBaseUrl: String): Boolean {
        customProbe?.let { return it(rawBaseUrl) }
        val normalizedBase = normalizeModelsProbeUrl(rawBaseUrl)
        if (!EndpointSecurityValidator.isAllowedEndpointUrl(normalizedBase)) {
            return false
        }
        var conn: HttpURLConnection? = null
        return try {
            conn = (URL(normalizedBase).openConnection() as HttpURLConnection).apply {
                requestMethod = "GET"
                connectTimeout = 2_000
                readTimeout = 2_000
                setRequestProperty("Accept", "application/json")
            }
            conn.responseCode in 200..299
        } catch (e: Exception) {
            false
        } finally {
            try {
                conn?.disconnect()
            } catch (e: Exception) {
                // Abaikan galat saat menutup koneksi
            }
        }
    }

    companion object {
        fun normalizeModelsProbeUrl(rawBase: String): String {
            val trimmed = rawBase.trim().trimEnd('/')
            return when {
                trimmed.endsWith("/models", ignoreCase = true) -> trimmed
                trimmed.endsWith("/chat/completions", ignoreCase = true) ->
                    trimmed.removeSuffix("/chat/completions") + "/models"
                trimmed.endsWith("/v1", ignoreCase = true) -> "$trimmed/models"
                else -> "$trimmed/v1/models"
            }
        }
    }
}
