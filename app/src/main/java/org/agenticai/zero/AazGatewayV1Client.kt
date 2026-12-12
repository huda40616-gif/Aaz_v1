package org.agenticai.zero

import java.io.BufferedReader
import java.io.InputStreamReader
import java.io.OutputStreamWriter
import java.net.HttpURLConnection
import java.net.URL
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject

/**
 * Klien Secure Runtime Gateway v1 (127.0.0.1:3002).
 *
 * Jalur eksekusi tugas sistem APK -> Gateway -> AAZ Core. Berbeda dari
 * jalur chat provider (FreeLLMAPI/llama.cpp). Token lokal wajib dikirim
 * sebagai Bearer; token disimpan pemanggil di penyimpanan aman Android
 * (lihat SecretSecurity) dan tidak pernah ditanam di APK.
 * File ini aditif: tidak mengubah UI, identitas, atau fitur existing.
 */
class AazGatewayV1Client(
    private val tokenProvider: () -> String,
    private val ioDispatcher: CoroutineDispatcher = Dispatchers.IO,
    private val gatewayBaseUrl: String = AiProviderConfig.DEFAULT_CONTROL_BASE_URL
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

    suspend fun submitTask(goal: String, department: String? = null): Result<JSONObject> =
        withContext(ioDispatcher) {
            runCatching {
                val body = JSONObject().apply {
                    put("goal", goal)
                    if (!department.isNullOrBlank()) put("department", department)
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
                put("capabilities", org.json.JSONArray(capabilities))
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
        require(EndpointSecurityValidator.isAllowedEndpointUrl(urlString)) {
            "Gateway harus berada di 127.0.0.1 atau localhost."
        }
        val conn = (URL(urlString).openConnection() as HttpURLConnection).apply {
            requestMethod = method
            connectTimeout = 2_500
            readTimeout = 5_000
            setRequestProperty("Accept", "application/json")
            if (authenticated) {
                val token = tokenProvider().trim()
                require(token.isNotEmpty()) { "Token gateway lokal belum disetel." }
                setRequestProperty("Authorization", "Bearer $token")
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
            if (code !in 200..299) error("Gateway HTTP $code")
            return JSONObject(text)
        } finally {
            runCatching { conn.disconnect() }
        }
    }
}
