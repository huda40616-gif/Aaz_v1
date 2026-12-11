package org.agenticai.zero

import android.content.Context
import android.content.Intent
import java.io.BufferedReader
import java.io.InputStreamReader
import java.io.OutputStreamWriter
import java.net.HttpURLConnection
import java.net.URL
import java.util.Locale
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject

object EndpointSecurityValidator {
    fun isAllowedEndpointUrl(rawUrl: String): Boolean {
        val trimmed = rawUrl.trim()
        if (trimmed.isEmpty()) return false
        val parsed = runCatching { URL(trimmed) }.getOrNull() ?: return false
        val scheme = parsed.protocol.lowercase(Locale.ROOT)
        val host = parsed.host.lowercase(Locale.ROOT)
        return when (scheme) {
            "https" -> host.isNotBlank()
            "http" -> host == "127.0.0.1" || host == "localhost"
            else -> false
        }
    }
}

data class ServiceProbeResult(
    val serviceId: String,
    val label: String,
    val endpoint: String,
    val healthy: Boolean,
    val statusCode: Int,
    val latencyMs: Long,
    val detail: String
)

data class BackendV2Snapshot(
    val controlReachable: Boolean,
    val services: List<ServiceStatusEntry>,
    val departments: List<DepartmentInfo>,
    val deleteApprovals: List<DeleteApprovalUiItem>,
    val auditLines: List<AuditLogUiEntry>,
    val errorNote: String? = null
)

class AazControlClient(
    private val ioDispatcher: CoroutineDispatcher = Dispatchers.IO,
    private val controlBaseUrl: String = AiProviderConfig.DEFAULT_CONTROL_BASE_URL
) {

    suspend fun probeEndpoint(
        serviceId: String,
        label: String,
        urlString: String
    ): ServiceProbeResult = withContext(ioDispatcher) {
        if (!EndpointSecurityValidator.isAllowedEndpointUrl(urlString)) {
            return@withContext ServiceProbeResult(
                serviceId = serviceId,
                label = label,
                endpoint = urlString,
                healthy = false,
                statusCode = 0,
                latencyMs = 0L,
                detail = "URL diblokir: cleartext HTTP hanya diizinkan untuk 127.0.0.1 atau localhost."
            )
        }
        val started = System.currentTimeMillis()
        var conn: HttpURLConnection? = null
        try {
            conn = (URL(urlString).openConnection() as HttpURLConnection).apply {
                requestMethod = "GET"
                connectTimeout = 2_500
                readTimeout = 3_000
                setRequestProperty("Accept", "application/json")
            }
            val code = conn.responseCode
            val latency = maxOf(0L, System.currentTimeMillis() - started)
            val ok = code in 200..299
            ServiceProbeResult(
                serviceId = serviceId,
                label = label,
                endpoint = urlString,
                healthy = ok,
                statusCode = code,
                latencyMs = latency,
                detail = if (ok) "Aktif (HTTP $code)" else "Status HTTP $code"
            )
        } catch (ex: Exception) {
            val latency = maxOf(0L, System.currentTimeMillis() - started)
            val detail = SecretRedactor.redact(ex.localizedMessage ?: ex.javaClass.simpleName)
            ServiceProbeResult(
                serviceId = serviceId,
                label = label,
                endpoint = urlString,
                healthy = false,
                statusCode = 0,
                latencyMs = latency,
                detail = "Tidak aktif ($detail)"
            )
        } finally {
            runCatching { conn?.disconnect() }
        }
    }

    suspend fun triggerBackendAutoHeal(): Result<String> = withContext(ioDispatcher) {
        postJson("/v2/heal", JSONObject()).map { root ->
            val svc = root.optJSONObject("service")
            val status = svc?.optString("status", "UNKNOWN").orEmpty()
            val detail = SecretRedactor.redact(svc?.optString("detail", "").orEmpty())
            "Auto-heal backend selesai ($status): $detail"
        }
    }

    suspend fun fetchBackendSnapshot(): BackendV2Snapshot = withContext(ioDispatcher) {
        val healthJson = getJson("/v2/health").getOrNull()
        val deptJson = getJson("/v2/departments").getOrNull()
        val approvalsJson = getJson("/v2/approvals/delete").getOrNull()
        val auditJson = getJson("/v2/audit").getOrNull()

        val reachable = healthJson != null || deptJson != null || approvalsJson != null

        val services = parseServices(healthJson)
        val departments = parseDepartments(deptJson)
        val approvals = parseApprovals(approvalsJson)
        val auditLines = parseAudit(auditJson)

        BackendV2Snapshot(
            controlReachable = reachable,
            services = services,
            departments = departments,
            deleteApprovals = approvals,
            auditLines = auditLines,
            errorNote = if (reachable) null else "Control Server AAZ v2 ($controlBaseUrl) belum aktif."
        )
    }

    suspend fun proposeDelete(targetPath: String, reason: String): Result<DeleteApprovalUiItem> =
        withContext(ioDispatcher) {
            val body = JSONObject().apply {
                put("target_path", targetPath.trim())
                put("reason", reason.trim())
                put("requested_by", "apk_v2")
            }
            postJson("/v2/approvals/delete/propose", body).map { root ->
                val obj = root.optJSONObject("approval") ?: JSONObject()
                DeleteApprovalUiItem(
                    requestId = obj.optString("request_id", ""),
                    targetPath = obj.optString("target_path", targetPath),
                    reason = SecretRedactor.redact(obj.optString("reason", reason)),
                    requestedBy = "apk_v2",
                    status = DeleteApprovalStatus.fromWire(obj.optString("status", "PENDING_OWNER_APPROVAL")),
                    createdAt = GuidedBridgeIpc.formatCurrentTime()
                )
            }
        }

    suspend fun decideDelete(requestId: String, approve: Boolean): Result<DeleteApprovalStatus> =
        withContext(ioDispatcher) {
            val action = if (approve) "approve" else "reject"
            val body = JSONObject().apply { put("owner_id", "owner_apk") }
            postJson("/v2/approvals/delete/$requestId/$action", body).map { root ->
                DeleteApprovalStatus.fromWire(root.optString("status", ""))
            }
        }

    suspend fun executeApprovedDelete(requestId: String): Result<DeleteApprovalStatus> =
        withContext(ioDispatcher) {
            postJson("/v2/approvals/delete/$requestId/execute", JSONObject()).map { root ->
                DeleteApprovalStatus.fromWire(root.optString("status", "EXECUTED"))
            }
        }

    fun dispatchTermuxAutoRecover(context: Context): Boolean {
        return TermuxLauncher.startFreeLlmApi(context.applicationContext)
    }

    private fun getJson(path: String): Result<JSONObject> = runCatching {
        val urlStr = controlBaseUrl.trimEnd('/') + path
        require(EndpointSecurityValidator.isAllowedEndpointUrl(urlStr)) {
            "Endpoint kontrol harus berada di 127.0.0.1 atau localhost."
        }
        val conn = (URL(urlStr).openConnection() as HttpURLConnection).apply {
            requestMethod = "GET"
            connectTimeout = 2_500
            readTimeout = 3_500
            setRequestProperty("Accept", "application/json")
        }
        try {
            val code = conn.responseCode
            val stream = if (code in 200..299) conn.inputStream else conn.errorStream
            val text = stream?.use { BufferedReader(InputStreamReader(it, Charsets.UTF_8)).readText() }.orEmpty()
            if (code !in 200..299) {
                error("HTTP $code")
            }
            JSONObject(text)
        } finally {
            conn.disconnect()
        }
    }

    private fun postJson(path: String, payload: JSONObject): Result<JSONObject> = runCatching {
        val urlStr = controlBaseUrl.trimEnd('/') + path
        require(EndpointSecurityValidator.isAllowedEndpointUrl(urlStr)) {
            "Endpoint kontrol harus berada di 127.0.0.1 atau localhost."
        }
        val conn = (URL(urlStr).openConnection() as HttpURLConnection).apply {
            requestMethod = "POST"
            connectTimeout = 3_000
            readTimeout = 5_000
            doInput = true
            doOutput = true
            setRequestProperty("Content-Type", "application/json")
            setRequestProperty("Accept", "application/json")
        }
        try {
            OutputStreamWriter(conn.outputStream, Charsets.UTF_8).use { writer ->
                writer.write(payload.toString())
                writer.flush()
            }
            val code = conn.responseCode
            val stream = if (code in 200..299) conn.inputStream else conn.errorStream
            val text = stream?.use { BufferedReader(InputStreamReader(it, Charsets.UTF_8)).readText() }.orEmpty()
            val json = runCatching { JSONObject(text) }.getOrElse { JSONObject() }
            if (code !in 200..299) {
                val msg = SecretRedactor.redact(json.optString("error", "HTTP $code"))
                error(msg)
            }
            json
        } finally {
            conn.disconnect()
        }
    }

    private fun parseServices(root: JSONObject?): List<ServiceStatusEntry> {
        val arr = root?.optJSONArray("services") ?: return emptyList()
        val list = mutableListOf<ServiceStatusEntry>()
        for (i in 0 until arr.length()) {
            val obj = arr.optJSONObject(i) ?: continue
            val id = obj.optString("service_id", "")
            val status = obj.optString("status", "UNAVAILABLE")
            list += ServiceStatusEntry(
                serviceId = id,
                label = when (id) {
                    "freellmapi" -> "FreeLLMAPI (Primary)"
                    "llama_cpp" -> "llama.cpp (Fallback Offline)"
                    else -> id
                },
                endpoint = obj.optString("endpoint", ""),
                healthy = status.equals("HEALTHY", ignoreCase = true),
                statusLabel = status,
                latencyMs = obj.optLong("latency_ms", 0L),
                autoHealCount = obj.optInt("auto_heal_count", 0),
                detail = SecretRedactor.redact(obj.optString("detail", ""))
            )
        }
        return list
    }

    private fun parseDepartments(root: JSONObject?): List<DepartmentInfo> {
        val arr = root?.optJSONArray("departments") ?: return emptyList()
        val list = mutableListOf<DepartmentInfo>()
        for (i in 0 until arr.length()) {
            val obj = arr.optJSONObject(i) ?: continue
            list += DepartmentInfo(
                id = obj.optString("department_id", ""),
                displayName = obj.optString("display_name", ""),
                mappedAgents = obj.optString("mapped_agents", ""),
                statusLabel = obj.optString("status", "siap"),
                currentTask = SecretRedactor.redact(obj.optString("current_task", "")),
                lastError = SecretRedactor.redact(obj.optString("last_error", ""))
            )
        }
        return list
    }

    private fun parseApprovals(root: JSONObject?): List<DeleteApprovalUiItem> {
        val arr = root?.optJSONArray("approvals") ?: return emptyList()
        val list = mutableListOf<DeleteApprovalUiItem>()
        for (i in 0 until arr.length()) {
            val obj = arr.optJSONObject(i) ?: continue
            list += DeleteApprovalUiItem(
                requestId = obj.optString("request_id", ""),
                targetPath = obj.optString("target_path", ""),
                reason = SecretRedactor.redact(obj.optString("reason", "")),
                requestedBy = obj.optString("requested_by", "self_management"),
                status = DeleteApprovalStatus.fromWire(obj.optString("status", "PENDING_OWNER_APPROVAL")),
                createdAt = obj.optString("created_at", "")
            )
        }
        return list
    }

    private fun parseAudit(root: JSONObject?): List<AuditLogUiEntry> {
        val arr: JSONArray = root?.optJSONArray("audit") ?: return emptyList()
        val list = mutableListOf<AuditLogUiEntry>()
        for (i in 0 until arr.length()) {
            val obj = arr.optJSONObject(i) ?: continue
            list += AuditLogUiEntry(
                id = obj.optString("entry_id", "audit-$i"),
                ts = obj.optString("ts", ""),
                component = obj.optString("component", ""),
                action = obj.optString("action", ""),
                outcome = obj.optString("outcome", ""),
                details = SecretRedactor.redact(obj.optString("details_redacted", ""))
            )
        }
        return list
    }
}
