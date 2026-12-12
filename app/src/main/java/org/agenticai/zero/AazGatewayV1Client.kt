package org.agenticai.zero

import java.io.BufferedReader
import java.io.InputStreamReader
import java.io.OutputStreamWriter
import java.net.ConnectException
import java.net.HttpURLConnection
import java.net.SocketTimeoutException
import java.net.URL
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject

/** Kegagalan gateway yang jelas untuk UI; pesan tidak pernah memuat token. */
class GatewayException(
    val code: String,
    val httpStatus: Int = 0,
    message: String,
    cause: Throwable? = null
) : Exception(message, cause) {
    companion object {
        const val NO_TOKEN = "no_token"
        const val UNAUTHORIZED = "unauthorized"
        const val TIMEOUT = "timeout"
        const val OFFLINE = "offline"
        const val HTTP_ERROR = "http_error"
        const val BLOCKED_URL = "blocked_url"
    }
}

data class GatewayTaskInfo(
    val id: String,
    val goal: String,
    val department: String,
    val status: String,
    val planSteps: List<String>,
    val approvalId: String?,
    val summary: String
)

data class GatewayApprovalInfo(
    val id: String,
    val taskId: String?,
    val actionType: String,
    val reason: String,
    val risk: String,
    val costIdr: Long,
    val status: String,
    val targetPath: String,
    val createdAt: String
)

data class GatewayStatusInfo(
    val reachable: Boolean,
    val readiness: String,
    val pendingApprovals: Int,
    val providerStatuses: Map<String, String>,
    val providerDetails: Map<String, String>,
    val deviceRegistered: Boolean,
    val deviceAccessibilityEnabled: Boolean,
    val deviceLastSeenAt: String,
    val departments: List<DepartmentInfo>,
    val workers: List<Pair<String, String>>
)

/**
 * Klien Secure Runtime Gateway v1 (127.0.0.1:3002).
 *
 * Jalur governance APK -> Gateway -> AAZ Core: tugas Studio (Zero/Multi)
 * didaftarkan lewat POST /v1/tasks, approval lewat /v1/approvals, status
 * lewat /v1/status, dan kontrol perangkat lewat endpoint /v1/device/. Gateway
 * deterministik (rencana + kebijakan + audit), BUKAN LLM: jawaban chat
 * tetap dari FreeLLMAPI lokal dan ditandai apa adanya di UI.
 * Token lokal wajib dikirim sebagai Bearer pada semua endpoint selain
 * GET /v1/health; token disimpan pemanggil di Secret Vault dan tidak
 * pernah ditanam di APK, dilog, atau dimasukkan ke pesan error.
 * Tidak ada retry otomatis: satu panggilan, satu hasil/error yang jelas.
 */
class AazGatewayV1Client(
    private val tokenProvider: () -> String,
    private val ioDispatcher: CoroutineDispatcher = Dispatchers.IO,
    private val gatewayBaseUrl: String = AiProviderConfig.DEFAULT_CONTROL_BASE_URL,
    private val connectTimeoutMs: Int = 2_500,
    private val readTimeoutMs: Int = 5_000
) {

    suspend fun health(): Result<JSONObject> = withContext(ioDispatcher) {
        runCatching { request("GET", "/v1/health", null, authenticated = false) }
    }

    suspend fun status(probeProviders: Boolean = false): Result<JSONObject> =
        withContext(ioDispatcher) {
            runCatching {
                request("GET", if (probeProviders) "/v1/status?probe=1" else "/v1/status", null)
            }
        }

    suspend fun departments(): Result<JSONObject> = withContext(ioDispatcher) {
        runCatching { request("GET", "/v1/departments", null) }
    }

    suspend fun submitTask(
        goal: String,
        department: String? = null,
        action: JSONObject? = null
    ): Result<JSONObject> = withContext(ioDispatcher) {
        runCatching {
            val body = JSONObject().apply {
                put("goal", goal.take(MAX_GOAL_CHARS))
                if (!department.isNullOrBlank()) put("department", department)
                if (action != null) put("action", action)
            }
            request("POST", "/v1/tasks", body)
        }
    }

    suspend fun task(taskId: String): Result<JSONObject> = withContext(ioDispatcher) {
        runCatching { request("GET", "/v1/tasks/$taskId", null) }
    }

    suspend fun pendingApprovals(): Result<JSONObject> = withContext(ioDispatcher) {
        runCatching { request("GET", "/v1/approvals?status=pending", null) }
    }

    suspend fun decideApproval(approvalId: String, approve: Boolean): Result<JSONObject> =
        withContext(ioDispatcher) {
            runCatching {
                val body = JSONObject().apply {
                    put("decision", if (approve) "approve" else "reject")
                }
                request("POST", "/v1/approvals/$approvalId/decision", body)
            }
        }

    suspend fun audit(limit: Int = 100): Result<JSONObject> = withContext(ioDispatcher) {
        runCatching { request("GET", "/v1/audit?limit=$limit", null) }
    }

    // --- kontrol perangkat (AccessibilityService, loopback saja) ---
    suspend fun registerDevice(
        accessibilityEnabled: Boolean,
        currentPackage: String?,
        capabilities: List<String>,
        appVersion: String?
    ): Result<JSONObject> = withContext(ioDispatcher) {
        runCatching {
            val body = JSONObject().apply {
                put("accessibility_enabled", accessibilityEnabled)
                if (!currentPackage.isNullOrBlank()) put("current_package", currentPackage)
                put("capabilities", JSONArray(capabilities))
                if (!appVersion.isNullOrBlank()) put("app_version", appVersion)
            }
            request("POST", "/v1/device/register", body)
        }
    }

    suspend fun deviceStatus(): Result<JSONObject> = withContext(ioDispatcher) {
        runCatching { request("GET", "/v1/device/status", null) }
    }

    /** Ambil satu aksi perangkat yang sudah disetujui Owner (atau sesi terpercaya). */
    suspend fun claimNextDeviceAction(): Result<JSONObject> = withContext(ioDispatcher) {
        runCatching { request("GET", "/v1/device/actions/next", null) }
    }

    suspend fun reportDeviceResult(
        actionId: String,
        ok: Boolean,
        detail: String,
        result: JSONObject?
    ): Result<JSONObject> = withContext(ioDispatcher) {
        runCatching {
            val body = JSONObject().apply {
                put("ok", ok)
                put("detail", detail)
                if (result != null) put("result", result)
            }
            request("POST", "/v1/device/actions/$actionId/result", body)
        }
    }

    private fun request(
        method: String,
        path: String,
        body: JSONObject?,
        authenticated: Boolean = true
    ): JSONObject {
        val urlString = gatewayBaseUrl.trimEnd('/') + path
        if (!EndpointSecurityValidator.isAllowedEndpointUrl(urlString)) {
            throw GatewayException(
                GatewayException.BLOCKED_URL,
                message = "URL gateway ditolak: harus 127.0.0.1 atau localhost."
            )
        }
        // Token dicek sebelum koneksi dibuka: tanpa token tidak ada request
        // tanpa autentikasi yang terkirim, dan kegagalan langsung jelas.
        val token = if (authenticated) tokenProvider().trim() else ""
        if (authenticated && token.isEmpty()) {
            throw GatewayException(
                GatewayException.NO_TOKEN,
                message = "Token gateway belum disetel. Isi token di layar " +
                    "AAZ Device Control (sama dengan AAZ_GATEWAY_TOKEN di Termux)."
            )
        }
        val conn = (URL(urlString).openConnection() as HttpURLConnection).apply {
            requestMethod = method
            connectTimeout = connectTimeoutMs
            readTimeout = readTimeoutMs
            setRequestProperty("Accept", "application/json")
            if (authenticated) {
                setRequestProperty("Authorization", authorizationHeader(token))
            }
            if (body != null) {
                doOutput = true
                setRequestProperty("Content-Type", "application/json; charset=utf-8")
            }
        }
        try {
            if (body != null) {
                OutputStreamWriter(conn.outputStream, Charsets.UTF_8).use { it.write(body.toString()) }
            }
            val code = conn.responseCode
            val stream = if (code in 200..299) conn.inputStream else conn.errorStream
            val text = stream?.use {
                BufferedReader(InputStreamReader(it, Charsets.UTF_8)).readText()
            }.orEmpty()
            if (code !in 200..299) throw httpError(code, text)
            return if (text.isBlank()) JSONObject() else JSONObject(text)
        } catch (e: GatewayException) {
            throw e
        } catch (e: SocketTimeoutException) {
            throw GatewayException(
                GatewayException.TIMEOUT,
                message = "Gateway tidak menjawab dalam batas waktu " +
                    "(${readTimeoutMs / 1000} dtk). Pastikan gateway jalan di " +
                    "Termux (127.0.0.1:3002), lalu coba lagi sekali.",
                cause = e
            )
        } catch (e: ConnectException) {
            throw GatewayException(
                GatewayException.OFFLINE,
                message = "Gateway tidak terjangkau di 127.0.0.1:3002. " +
                    "Jalankan gateway di Termux terlebih dahulu.",
                cause = e
            )
        } catch (e: Exception) {
            throw GatewayException(
                GatewayException.OFFLINE,
                message = SecretRedactor.redact(
                    "Gateway tidak terjangkau (${e.javaClass.simpleName}). " +
                        "Pastikan gateway jalan di Termux (127.0.0.1:3002)."
                ),
                cause = e
            )
        } finally {
            runCatching { conn.disconnect() }
        }
    }

    companion object {
        const val MAX_GOAL_CHARS = 4_000

        fun authorizationHeader(token: String): String = "Bearer ${token.trim()}"

        fun httpError(code: Int, body: String): GatewayException {
            val serverError = runCatching {
                JSONObject(body).optString("error", "")
            }.getOrDefault("")
            val clean = SecretRedactor.redact(serverError).trim()
            return when (code) {
                401, 403 -> GatewayException(
                    GatewayException.UNAUTHORIZED,
                    httpStatus = code,
                    message = "Token gateway ditolak (HTTP $code). Token di aplikasi " +
                        "tidak sama dengan AAZ_GATEWAY_TOKEN di Termux; perbarui token " +
                        "di layar AAZ Device Control. Tidak di-retry otomatis."
                )
                else -> GatewayException(
                    GatewayException.HTTP_ERROR,
                    httpStatus = code,
                    message = "Gateway menjawab HTTP $code" +
                        if (clean.isNotBlank()) ": $clean" else "."
                )
            }
        }

        /** Parse respons POST/GET /v1/tasks: {"ok":true,"task":{...}}. */
        fun parseTask(root: JSONObject): GatewayTaskInfo? {
            val task = root.optJSONObject("task") ?: return null
            val plan = task.optJSONArray("plan")
            val steps = mutableListOf<String>()
            if (plan != null) {
                for (i in 0 until plan.length()) {
                    val item = plan.opt(i)
                    val label = when (item) {
                        is JSONObject -> item.optString("task", "")
                            .ifBlank { item.optString("title", "") }
                            .ifBlank { item.optString("description", "") }
                        is String -> item
                        else -> ""
                    }
                    if (label.isNotBlank()) steps += SecretRedactor.redact(label)
                }
            }
            val result = task.optJSONObject("result")
            return GatewayTaskInfo(
                id = task.optString("id", ""),
                goal = SecretRedactor.redact(task.optString("goal", "")),
                department = task.optString("department", ""),
                status = task.optString("status", "UNKNOWN"),
                planSteps = steps,
                approvalId = task.optJSONObject("approval")?.optString("id", "")
                    ?.takeIf { it.isNotBlank() }
                    ?: result?.optString("approval_id", "")?.takeIf { it.isNotBlank() },
                summary = SecretRedactor.redact(result?.optString("summary", "").orEmpty())
            )
        }

        /** Parse respons GET /v1/approvals: {"ok":true,"approvals":[...]}. */
        fun parseApprovals(root: JSONObject): List<GatewayApprovalInfo> {
            val arr = root.optJSONArray("approvals") ?: return emptyList()
            val out = mutableListOf<GatewayApprovalInfo>()
            for (i in 0 until arr.length()) {
                val obj = arr.optJSONObject(i) ?: continue
                val payload = obj.optJSONObject("payload")
                val payloadPath = payload?.optString("path", "").orEmpty()
                    .ifBlank { payload?.optString("target_path", "").orEmpty() }
                out += GatewayApprovalInfo(
                    id = obj.optString("id", ""),
                    taskId = obj.optString("task_id", "").takeIf { it.isNotBlank() && it != "null" },
                    actionType = obj.optString("action_type", ""),
                    reason = SecretRedactor.redact(obj.optString("reason", "")),
                    risk = obj.optString("risk", ""),
                    costIdr = obj.optLong("cost_idr", 0L),
                    status = obj.optString("status", ""),
                    targetPath = SecretRedactor.redact(payloadPath),
                    createdAt = obj.optString("created_at", "")
                )
            }
            return out
        }

        /** Parse respons GET /v1/status (probe=1 memberi status provider nyata). */
        fun parseStatus(root: JSONObject): GatewayStatusInfo {
            val providers = root.optJSONArray("providers")
            val statuses = linkedMapOf<String, String>()
            val details = linkedMapOf<String, String>()
            if (providers != null) {
                for (i in 0 until providers.length()) {
                    val obj = providers.optJSONObject(i) ?: continue
                    val name = obj.optString("provider", "")
                    if (name.isBlank()) continue
                    statuses[name] = obj.optString("status", "UNKNOWN")
                    details[name] = SecretRedactor.redact(obj.optString("detail", ""))
                }
            }
            val device = root.optJSONObject("device")
            val deptArr = root.optJSONArray("departments")
            val departments = mutableListOf<DepartmentInfo>()
            if (deptArr != null) {
                for (i in 0 until deptArr.length()) {
                    val obj = deptArr.optJSONObject(i) ?: continue
                    departments += DepartmentInfo(
                        id = obj.optString("department_id", ""),
                        displayName = obj.optString("display_name", ""),
                        mappedAgents = obj.optString("mapped_agents", ""),
                        statusLabel = obj.optString("status", "siap"),
                        currentTask = SecretRedactor.redact(obj.optString("responsibility", "")),
                        lastError = ""
                    )
                }
            }
            val workerArr = root.optJSONArray("workers")
            val workers = mutableListOf<Pair<String, String>>()
            if (workerArr != null) {
                for (i in 0 until workerArr.length()) {
                    val obj = workerArr.optJSONObject(i) ?: continue
                    workers += obj.optString("worker_id", "") to obj.optString("status", "UNKNOWN")
                }
            }
            return GatewayStatusInfo(
                reachable = root.optBoolean("ok", false),
                readiness = root.optString("readiness", "UNKNOWN"),
                pendingApprovals = root.optInt("pending_approvals", 0),
                providerStatuses = statuses,
                providerDetails = details,
                deviceRegistered = device?.optBoolean("registered", false) ?: false,
                deviceAccessibilityEnabled =
                    device?.optBoolean("accessibility_enabled", false) ?: false,
                deviceLastSeenAt = device?.optString("last_seen_at", "").orEmpty()
                    .takeIf { it != "null" }.orEmpty(),
                departments = departments,
                workers = workers
            )
        }
    }
}
