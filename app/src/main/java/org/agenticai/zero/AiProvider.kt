package org.agenticai.zero

import java.io.BufferedReader
import java.io.InputStreamReader
import java.io.OutputStreamWriter
import java.net.HttpURLConnection
import java.net.SocketTimeoutException
import java.net.URL
import java.util.Locale
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject
import kotlin.coroutines.resume
import kotlin.coroutines.resumeWithException

enum class AiProviderKind(val label: String) {
    DIRECT_HTTP_WITH_FALLBACK("Smart Router (FreeLLMAPI -> llama.cpp -> Contoh)"),
    OPENAI_COMPATIBLE_HTTP("Endpoint AI Langsung (Ketat)"),
    FIREBASE_REQUIRED_PLACEHOLDER("Respons Contoh")
}

data class AiProviderConfig(
    val kind: AiProviderKind = AiProviderKind.DIRECT_HTTP_WITH_FALLBACK,
    val endpoint: String = DEFAULT_ENDPOINT,
    val llamaFallbackEndpoint: String = DEFAULT_LLAMA_FALLBACK_ENDPOINT,
    val enableOfflineLlamaFallback: Boolean = true,
    val apiKey: String = BuildConfig.FREELLMAPI_API_KEY,
    val customHeadersRaw: String = "",
    val model: String = DEFAULT_MODEL,
    val connectTimeoutMs: Int = 15_000,
    val readTimeoutMs: Int = 60_000,
    val gatewayRouteTarget: GatewayRouteTarget = GatewayRouteTarget.AUTO_SMART_ROUTER,
    val crushEndpoint: String = DEFAULT_CRUSH_ENDPOINT,
    val openCodeEndpoint: String = DEFAULT_OPENCODE_ENDPOINT,
    val enableCrushWorker: Boolean = true,
    val enableOpenCodeWorker: Boolean = true
) {
    fun parsedHeaders(): Map<String, String> {
        if (customHeadersRaw.isBlank()) return emptyMap()
        val result = linkedMapOf<String, String>()
        customHeadersRaw.lineSequence().forEach { line ->
            val trimmed = line.trim()
            val sep = trimmed.indexOf(':')
            if (sep > 0) {
                val key = trimmed.substring(0, sep).trim()
                val value = trimmed.substring(sep + 1).trim()
                if (key.isNotEmpty() && value.isNotEmpty()) {
                    result[key] = value
                }
            }
        }
        return result
    }

    companion object {
        const val DEFAULT_ENDPOINT = "http://127.0.0.1:3001/v1/chat/completions"
        const val DEFAULT_LLAMA_FALLBACK_ENDPOINT = "http://127.0.0.1:8080/v1/chat/completions"
        const val DEFAULT_CRUSH_ENDPOINT = "http://127.0.0.1:3003/v1/chat/completions"
        const val DEFAULT_OPENCODE_ENDPOINT = "http://127.0.0.1:4096/v1/chat/completions"
        const val DEFAULT_CONTROL_BASE_URL = "http://127.0.0.1:3002"
        const val DEFAULT_MODEL = "auto"
        const val LEGACY_FREE_MODEL = "nvidia/nemotron-3.5-lightning:free"
    }
}

/**
 * Pemilihan timeout HTTP untuk panggilan AI.
 *
 * Model lokal di tablet (llama.cpp di belakang FreeLLMAPI, keduanya loopback)
 * bisa butuh jauh lebih lama dari 30-60 detik untuk satu jawaban, jadi
 * endpoint localhost diberi read timeout minimal 300 detik dan connect
 * timeout 10 detik. Endpoint non-lokal memakai nilai konfigurasi apa adanya.
 */
object AiTimeouts {
    const val LOCAL_CONNECT_TIMEOUT_MS = 10_000
    const val LOCAL_READ_TIMEOUT_MS = 300_000

    private val LOCAL_HOSTS = setOf("127.0.0.1", "localhost", "::1", "[::1]")

    fun isLocalhostUrl(url: String): Boolean {
        val host = runCatching { URL(url.trim()).host }.getOrNull()
            ?.trim()
            ?.lowercase(Locale.ROOT)
            .orEmpty()
        return host in LOCAL_HOSTS
    }

    fun effectiveConnectTimeoutMs(config: AiProviderConfig, url: String): Int =
        if (isLocalhostUrl(url)) LOCAL_CONNECT_TIMEOUT_MS else config.connectTimeoutMs

    fun effectiveReadTimeoutMs(config: AiProviderConfig, url: String): Int =
        if (isLocalhostUrl(url)) {
            maxOf(config.readTimeoutMs, LOCAL_READ_TIMEOUT_MS)
        } else {
            config.readTimeoutMs
        }
}

data class AiCompletionRequest(
    val systemPrompt: String,
    val userPrompt: String,
    val expectJson: Boolean = false,
    val config: AiProviderConfig
)

data class AiCompletionOutput(
    val text: String,
    val usedFallback: Boolean = false,
    val fallbackReason: String? = null,
    val usedOfflineLlama: Boolean = false,
    val workerUsed: String = ""
)

sealed class AiProviderException(
    val code: String,
    message: String,
    cause: Throwable? = null
) : Exception(message, cause) {
    class ServiceUnavailable(
        message: String = "Layanan AI belum tersedia.",
        cause: Throwable? = null
    ) : AiProviderException("service_unavailable", message, cause)

    class NotGranted(
        message: String = "Izin belum diberikan untuk mengakses layanan AI.",
        cause: Throwable? = null
    ) : AiProviderException("not_granted", message, cause)

    class RateLimited(
        message: String = "Terlalu banyak permintaan. Silakan coba beberapa saat lagi.",
        cause: Throwable? = null
    ) : AiProviderException("rate_limited", message, cause)

    class Aborted(
        message: String = "Dihentikan oleh pengguna",
        cause: Throwable? = null
    ) : AiProviderException("aborted", message, cause)
}

interface AiServiceProvider {
    val providerId: String
    suspend fun generate(request: AiCompletionRequest): String

    suspend fun generateWithMetadata(request: AiCompletionRequest): AiCompletionOutput {
        return AiCompletionOutput(
            text = generate(request),
            usedFallback = false,
            fallbackReason = null
        )
    }
}

/**
 * Implementasi HTTP OpenAI-compatible langsung dari Android tanpa bergantung pada bridge file.
 * Mengirim POST ke endpoint (default http://127.0.0.1:3001/v1/chat/completions) dengan body:
 * {"model": "auto", "messages": [{"role": "user", "content": "..."}]}.
 * Memastikan cleartext HTTP hanya ke 127.0.0.1 / localhost dan seluruh pesan galat diredaksi.
 */
class OpenAiCompatibleHttpProvider(
    private val ioDispatcher: CoroutineDispatcher = Dispatchers.IO
) : AiServiceProvider {

    override val providerId: String = "openai_compatible_http"

    override suspend fun generate(request: AiCompletionRequest): String = withContext(ioDispatcher) {
        val rawEndpoint = request.config.endpoint.trim()
        if (rawEndpoint.isEmpty()) {
            throw AiProviderException.ServiceUnavailable("Endpoint AI belum dikonfigurasi.")
        }

        val resolvedUrl = resolveChatCompletionsUrl(rawEndpoint)
        if (!EndpointSecurityValidator.isAllowedEndpointUrl(resolvedUrl)) {
            throw AiProviderException.ServiceUnavailable(
                "Endpoint ditolak oleh kebijakan keamanan: cleartext HTTP hanya diizinkan untuk 127.0.0.1 atau localhost."
            )
        }

        val combinedUserContent = buildCombinedUserContent(request.systemPrompt, request.userPrompt)
        val payload = buildChatCompletionsPayload(
            model = request.config.model.ifBlank { AiProviderConfig.DEFAULT_MODEL },
            userContent = combinedUserContent
        )

        val connection = try {
            (URL(resolvedUrl).openConnection() as HttpURLConnection).apply {
                requestMethod = "POST"
                connectTimeout = AiTimeouts.effectiveConnectTimeoutMs(request.config, resolvedUrl)
                readTimeout = AiTimeouts.effectiveReadTimeoutMs(request.config, resolvedUrl)
                doInput = true
                doOutput = true
                setRequestProperty("Content-Type", "application/json")
                setRequestProperty("Accept", "application/json")
                if (request.config.apiKey.isNotBlank()) {
                    setRequestProperty("Authorization", "Bearer ${request.config.apiKey.trim()}")
                }
                request.config.parsedHeaders().forEach { (k, v) ->
                    setRequestProperty(k, v)
                }
            }
        } catch (e: Exception) {
            throw AiProviderException.ServiceUnavailable(
                SecretRedactor.redact(
                    "Gagal membuka koneksi ke $resolvedUrl (${e.localizedMessage ?: "URL atau jaringan tidak valid"})."
                ),
                e
            )
        }

        suspendCancellableCoroutine { cont ->
            cont.invokeOnCancellation {
                runCatching { connection.disconnect() }
            }
            try {
                OutputStreamWriter(connection.outputStream, Charsets.UTF_8).use { writer ->
                    writer.write(payload.toString())
                    writer.flush()
                }

                val statusCode = connection.responseCode
                val stream = if (statusCode == HttpURLConnection.HTTP_OK) {
                    connection.inputStream
                } else {
                    connection.errorStream
                }
                val rawBody = stream?.use { input ->
                    BufferedReader(InputStreamReader(input, Charsets.UTF_8)).readText()
                }.orEmpty()

                if (statusCode == 401 || statusCode == 403) {
                    val detail = SecretRedactor.redact(extractErrorMessage(rawBody))
                    val suffix = if (detail.isNotBlank()) ": $detail" else ""
                    val keyHint = if (request.config.apiKey.isBlank() ||
                        request.config.apiKey == "MY_FREELLMAPI_API_KEY"
                    ) {
                        " Pastikan FREELLMAPI_API_KEY sudah diisi di brankas terenkripsi atau Secrets."
                    } else {
                        ""
                    }
                    throw AiProviderException.NotGranted(
                        "Status HTTP $statusCode (otorisasi ditolak)$suffix.$keyHint".trim()
                    )
                }
                if (statusCode == 429) {
                    val detail = SecretRedactor.redact(extractErrorMessage(rawBody))
                    val suffix = if (detail.isNotBlank()) ": $detail" else ""
                    throw AiProviderException.RateLimited(
                        "Status HTTP 429 (terlalu banyak permintaan)$suffix."
                    )
                }
                if (statusCode != HttpURLConnection.HTTP_OK) {
                    val detail = SecretRedactor.redact(extractErrorMessage(rawBody))
                    if (statusCode == 503 && FreeLlmSetup.isNoProviderKeyError(detail)) {
                        // Jujur + bisa ditindaklanjuti Owner, bukan error mentah.
                        throw AiProviderException.ServiceUnavailable(
                            FreeLlmSetup.friendlyNoProviderKeyMessage(
                                "Status HTTP 503 dari $resolvedUrl: $detail"
                            )
                        )
                    }
                    val suffix = if (detail.isNotBlank()) ": $detail" else ""
                    throw AiProviderException.ServiceUnavailable(
                        "Status HTTP $statusCode dari $resolvedUrl$suffix."
                    )
                }

                val content = extractChatCompletionText(rawBody)
                if (content.isBlank()) {
                    throw AiProviderException.ServiceUnavailable(
                        "Respons HTTP 200 dari $resolvedUrl tidak berisi teks pada choices[0].message.content."
                    )
                }
                if (cont.isActive) {
                    cont.resume(content)
                }
            } catch (ce: CancellationException) {
                if (cont.isActive) cont.resumeWithException(ce)
            } catch (pe: AiProviderException) {
                if (cont.isActive) cont.resumeWithException(pe)
            } catch (ste: SocketTimeoutException) {
                val mapped = if (cont.isCancelled) {
                    AiProviderException.Aborted("Dihentikan oleh pengguna", ste)
                } else {
                    AiProviderException.ServiceUnavailable(
                        "Timeout menunggu respons dari $resolvedUrl (${ste.localizedMessage ?: "batas waktu habis"}).",
                        ste
                    )
                }
                if (cont.isActive) cont.resumeWithException(mapped)
            } catch (e: Exception) {
                val mapped = if (cont.isCancelled) {
                    AiProviderException.Aborted("Dihentikan oleh pengguna", e)
                } else {
                    AiProviderException.ServiceUnavailable(
                        SecretRedactor.redact(
                            "Gagal terhubung ke $resolvedUrl (${e.localizedMessage ?: e.javaClass.simpleName})."
                        ),
                        e
                    )
                }
                if (cont.isActive) cont.resumeWithException(mapped)
            } finally {
                runCatching { connection.disconnect() }
            }
        }
    }

    companion object {
        fun buildCombinedUserContent(systemPrompt: String, userPrompt: String): String {
            val sys = systemPrompt.trim()
            val usr = userPrompt.trim()
            return when {
                sys.isEmpty() -> usr
                usr.isEmpty() -> sys
                else -> "$sys\n\n$usr"
            }
        }

        fun buildChatCompletionsPayload(model: String, userContent: String): JSONObject {
            return JSONObject().apply {
                put("model", model.ifBlank { AiProviderConfig.DEFAULT_MODEL })
                put(
                    "messages",
                    JSONArray().apply {
                        put(
                            JSONObject().apply {
                                put("role", "user")
                                put("content", userContent)
                            }
                        )
                    }
                )
            }
        }

        fun resolveChatCompletionsUrl(rawEndpoint: String): String {
            val trimmed = rawEndpoint.trim().trimEnd('/')
            return when {
                trimmed.endsWith("/chat/completions", ignoreCase = true) -> trimmed
                trimmed.endsWith("/v1", ignoreCase = true) -> "$trimmed/chat/completions"
                else -> "$trimmed/v1/chat/completions"
            }
        }

        fun extractChatCompletionText(rawJson: String): String {
            if (rawJson.isBlank()) return ""
            val root = runCatching { JSONObject(rawJson) }.getOrNull() ?: return ""
            val choices = root.optJSONArray("choices") ?: return ""
            if (choices.length() == 0) return ""
            val first = choices.optJSONObject(0) ?: return ""
            val msg = first.optJSONObject("message") ?: return ""
            return msg.optString("content", "").trim()
        }

        private fun extractErrorMessage(rawJson: String): String {
            val root = runCatching { JSONObject(rawJson) }.getOrNull() ?: return ""
            val errObj = root.optJSONObject("error")
            return errObj?.optString("message", "")?.trim()
                ?: root.optString("message", "").trim()
        }
    }
}

class FirebaseRequiredPlaceholderProvider(
    private val simulatedDelayMs: Long = 350L
) : AiServiceProvider {

    override val providerId: String = "firebase_required_placeholder"

    override suspend fun generate(request: AiCompletionRequest): String {
        return generateSampleResponse(request = request, failureReason = null)
    }

    suspend fun generateSampleResponse(
        request: AiCompletionRequest,
        failureReason: String?
    ): String {
        if (simulatedDelayMs > 0L) {
            delay(simulatedDelayMs)
        }
        if (request.expectJson) {
            val agentMatches = Regex("^-\\s+([^:]+):", RegexOption.MULTILINE)
                .findAll(request.userPrompt)
                .map { it.groupValues[1].trim() }
                .filter { !it.equals("Perencana", ignoreCase = true) }
                .toList()
                .ifEmpty { listOf("Penulis") }

            val stepsArray = JSONArray()
            agentMatches.take(5).forEachIndexed { idx, agentName ->
                stepsArray.put(
                    JSONObject().apply {
                        put("agent", agentName)
                        put(
                            "task",
                            when {
                                agentName.equals("Peneliti", ignoreCase = true) ->
                                    "Kumpulkan poin inti dan konteks dari tujuan pengguna."
                                agentName.equals("Penulis", ignoreCase = true) ->
                                    "Susun jawaban terstruktur dan jelas berdasarkan hasil sebelumnya."
                                agentName.equals("Pengkritik", ignoreCase = true) ->
                                    "Tinjau kejelasan, akurasi, dan sempurnakan jawaban akhir."
                                else -> "Jalankan bagian kerja ke-${idx + 1} sesuai peran $agentName."
                            }
                        )
                    }
                )
            }
            return JSONObject().apply {
                put("steps", stepsArray)
            }.toString()
        }

        val goalLine = extractSectionValue(request.userPrompt, "Tujuan keseluruhan:")
            ?: request.userPrompt.lineSequence().firstOrNull { it.isNotBlank() }?.take(140)
            ?: "tujuan pengguna"

        val roleLine = extractSectionValue(request.systemPrompt, "Peran Anda:")
        val taskLine = extractSectionValue(request.userPrompt, "Tugas saat ini:")
        val prevLine = extractSectionValue(request.userPrompt, "Hasil langkah sebelumnya:")

        // Error 503/no provider key: tampilkan penjelasan + langkah setup,
        // bukan "Respons Contoh" mentah. Ini tetap kegagalan yang jujur,
        // bukan jawaban AI dan bukan keberhasilan simulasi.
        if (FreeLlmSetup.isNoProviderKeyError(failureReason)) {
            val reason = failureReason.orEmpty().trim()
            return if (reason.startsWith("AI belum bisa menjawab")) {
                reason
            } else {
                FreeLlmSetup.friendlyNoProviderKeyMessage(reason)
            }
        }

        return buildString {
            if (!failureReason.isNullOrBlank()) {
                appendLine("[AI belum menjawab - Gagal memanggil endpoint AI langsung]")
                appendLine("Alasan kegagalan: ${SecretRedactor.redact(failureReason)}")
            } else {
                appendLine("[Respons Contoh - Mode simulasi lokal]")
            }
            if (!roleLine.isNullOrBlank()) {
                appendLine("Peran: $roleLine")
            }
            if (!taskLine.isNullOrBlank()) {
                appendLine("Tugas: $taskLine")
            } else {
                appendLine("Tujuan: $goalLine")
            }
            if (!prevLine.isNullOrBlank() && !prevLine.startsWith("(Belum ada")) {
                appendLine("Konteks sebelumnya diringkas dan dilanjutkan ke tahap ini.")
            }
            append(
                "Catatan: Pastikan FreeLLMAPI berjalan di Termux, lalu buka " +
                    "dashboard ${FreeLlmSetup.DASHBOARD_URL} untuk menambah API key " +
                    "provider gratis (menu Providers/API Keys), atau daftarkan " +
                    "llama.cpp lokal sebagai Custom provider (Basis URL " +
                    "http://127.0.0.1:8080/v1, model qwen2.5-3b-local, " +
                    "kunci API isi \"local\")."
            )
        }.trim()
    }

    private fun extractSectionValue(text: String, header: String): String? {
        val idx = text.indexOf(header)
        if (idx == -1) return null
        val after = text.substring(idx + header.length).trimStart('\n', '\r', ' ')
        return after.lineSequence().firstOrNull { it.isNotBlank() }?.trim()
    }
}

class SwappableAiProviderRegistry(
    private val httpProvider: AiServiceProvider = OpenAiCompatibleHttpProvider(),
    private val placeholderProvider: FirebaseRequiredPlaceholderProvider = FirebaseRequiredPlaceholderProvider()
) : AiServiceProvider {

    override val providerId: String = "swappable_registry"

    override suspend fun generate(request: AiCompletionRequest): String {
        return generateWithMetadata(request).text
    }

    override suspend fun generateWithMetadata(request: AiCompletionRequest): AiCompletionOutput {
        return when (request.config.kind) {
            AiProviderKind.DIRECT_HTTP_WITH_FALLBACK -> {
                try {
                    val realText = httpProvider.generate(request)
                    AiCompletionOutput(
                        text = realText,
                        usedFallback = false,
                        fallbackReason = null,
                        usedOfflineLlama = false
                    )
                } catch (ce: CancellationException) {
                    throw ce
                } catch (aborted: AiProviderException.Aborted) {
                    throw aborted
                } catch (primaryEx: Exception) {
                    val primaryReason = SecretRedactor.redact(
                        primaryEx.message?.takeIf { it.isNotBlank() }
                            ?: "Layanan FreeLLMAPI langsung tidak dapat dijangkau."
                    )

                    val llamaEndpoint = request.config.llamaFallbackEndpoint.trim()
                    if (request.config.enableOfflineLlamaFallback &&
                        llamaEndpoint.isNotEmpty() &&
                        llamaEndpoint != request.config.endpoint.trim()
                    ) {
                        val llamaAttempt = runCatching {
                            httpProvider.generate(
                                request.copy(
                                    // Timeout tidak dipersempit di sini: model lokal
                                    // butuh waktu lama, AiTimeouts yang memutuskan
                                    // berdasarkan host endpoint.
                                    config = request.config.copy(
                                        endpoint = llamaEndpoint,
                                        apiKey = ""
                                    )
                                )
                            )
                        }
                        if (llamaAttempt.isSuccess) {
                            return AiCompletionOutput(
                                text = llamaAttempt.getOrThrow(),
                                usedFallback = false,
                                fallbackReason = "Menggunakan fallback offline llama.cpp karena primary gagal: $primaryReason",
                                usedOfflineLlama = true
                            )
                        }
                    }

                    val fallbackText = placeholderProvider.generateSampleResponse(
                        request = request,
                        failureReason = primaryReason
                    )
                    AiCompletionOutput(
                        text = fallbackText,
                        usedFallback = true,
                        fallbackReason = primaryReason,
                        usedOfflineLlama = false
                    )
                }
            }
            AiProviderKind.OPENAI_COMPATIBLE_HTTP -> {
                val realText = try {
                    httpProvider.generate(request)
                } catch (ce: CancellationException) {
                    throw ce
                } catch (pe: AiProviderException) {
                    throw pe
                } catch (e: Exception) {
                    throw mapUnexpectedException(e)
                }
                AiCompletionOutput(text = realText, usedFallback = false, fallbackReason = null)
            }
            AiProviderKind.FIREBASE_REQUIRED_PLACEHOLDER -> {
                val reason = "Mode Respons Contoh dipilih pada pengaturan Penyedia AI."
                val sampleText = placeholderProvider.generateSampleResponse(
                    request = request,
                    failureReason = reason
                )
                AiCompletionOutput(
                    text = sampleText,
                    usedFallback = true,
                    fallbackReason = reason
                )
            }
        }
    }

    private fun mapUnexpectedException(e: Exception): AiProviderException {
        val lower = e.localizedMessage.orEmpty().lowercase(Locale.ROOT)
        return when {
            lower.contains("401") || lower.contains("403") || lower.contains("not_granted") ->
                AiProviderException.NotGranted(cause = e)
            lower.contains("429") || lower.contains("rate_limited") ->
                AiProviderException.RateLimited(cause = e)
            else -> AiProviderException.ServiceUnavailable(cause = e)
        }
    }
}
