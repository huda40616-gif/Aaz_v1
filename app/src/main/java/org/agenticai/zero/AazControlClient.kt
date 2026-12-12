package org.agenticai.zero

import java.net.HttpURLConnection
import java.net.URL
import java.util.Locale
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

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

/**
 * Probe kesehatan loopback tanpa kredensial (GET saja).
 *
 * Klien control server v2 lama (endpoint /v2/ tanpa autentikasi, termasuk heal dan
 * delete execute) SENGAJA dihapus dari APK: semua governance sekarang lewat
 * [AazGatewayV1Client] dengan Bearer token. Jangan tambahkan lagi endpoint
 * mutasi tanpa autentikasi di sini.
 */
class AazControlClient(
    private val ioDispatcher: CoroutineDispatcher = Dispatchers.IO
) {

    suspend fun probeEndpoint(
        serviceId: String,
        label: String,
        urlString: String,
        bearerToken: String = ""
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
                if (bearerToken.isNotBlank()) {
                    setRequestProperty(
                        "Authorization",
                        AazGatewayV1Client.authorizationHeader(bearerToken)
                    )
                }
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
                detail = when {
                    ok -> "Aktif (HTTP $code)"
                    code == 401 || code == 403 ->
                        "HTTP $code: token ditolak; perbarui token gateway di AAZ Device Control."
                    else -> "Status HTTP $code"
                }
            )
        } catch (ex: Exception) {
            val latency = maxOf(0L, System.currentTimeMillis() - started)
            val detail = SecretRedactor.redact(ex.javaClass.simpleName)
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
}
