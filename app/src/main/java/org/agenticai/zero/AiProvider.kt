package org.agenticai.zero

import java.io.BufferedReader
import java.io.InputStreamReader
import java.io.OutputStreamWriter
import java.net.HttpURLConnection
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
    FIREBASE_REQUIRED_PLACEHOLDER("Respons Contoh (Butuh Firebase)"),
    OPENAI_COMPATIBLE_HTTP("Endpoint AI Langsung (HTTP)")
}

data class AiProviderConfig(
    val kind: AiProviderKind = AiProviderKind.FIREBASE_REQUIRED_PLACEHOLDER,
    val endpoint: String = "http://127.0.0.1:3001/v1/chat/completions",
    val apiKey: String = "",
    val customHeadersRaw: String = "",
    val model: String = "gpt-4o-mini",
    val connectTimeoutMs: Int = 15_000,
    val readTimeoutMs: Int = 60_000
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
}

data class AiCompletionRequest(
    val systemPrompt: String,
    val userPrompt: String,
    val expectJson: Boolean = false,
    val config: AiProviderConfig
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
}

/**
 * Implementasi HTTP OpenAI-compatible langsung dari Android tanpa bergantung pada bridge file.
 * Mendukung endpoint lokal (misalnya Termux freellmapi http://127.0.0.1:3001/v1/chat/completions)
 * maupun endpoint penyedia AI eksternal yang dapat diganti lewat AiProviderConfig.
 */
class OpenAiCompatibleHttpProvider(
    private val ioDispatcher: CoroutineDispatcher = Dispatchers.IO
) : AiServiceProvider {

    override val providerId: String = "openai_compatible_http"

    override suspend fun generate(request: AiCompletionRequest): String = withContext(ioDispatcher) {
        val rawEndpoint = request.config.endpoint.trim()
        if (rawEndpoint.isEmpty()) {
            throw AiProviderException.ServiceUnavailable("Layanan AI belum tersedia.")
        }

        val resolvedUrl = resolveChatCompletionsUrl(rawEndpoint)
        val payload = JSONObject().apply {
            put("model", request.config.model.ifBlank { "gpt-4o-mini" })
            put("temperature", if (request.expectJson) 0.2 else 0.5)
            put(
                "messages",
                JSONArray().apply {
                    if (request.systemPrompt.isNotBlank()) {
                        put(
                            JSONObject().apply {
                                put("role", "system")
                                put("content", request.systemPrompt)
                            }
                        )
                    }
                    put(
                        JSONObject().apply {
                            put("role", "user")
                            put("content", request.userPrompt)
                        }
                    )
                }
            )
        }

        val connection = try {
            (URL(resolvedUrl).openConnection() as HttpURLConnection).apply {
                requestMethod = "POST"
                connectTimeout = request.config.connectTimeoutMs
                readTimeout = request.config.readTimeoutMs
                doInput = true
                doOutput = true
                setRequestProperty("Content-Type", "application/json; charset=utf-8")
                setRequestProperty("Accept", "application/json")
                if (request.config.apiKey.isNotBlank()) {
                    setRequestProperty("Authorization", "Bearer ${request.config.apiKey.trim()}")
                }
                request.config.parsedHeaders().forEach { (k, v) ->
                    setRequestProperty(k, v)
                }
            }
        } catch (e: Exception) {
            throw AiProviderException.ServiceUnavailable("Layanan AI belum tersedia.", e)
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
                val stream = if (statusCode in 200..299) connection.inputStream else connection.errorStream
                val rawBody = stream?.use { input ->
                    BufferedReader(InputStreamReader(input, Charsets.UTF_8)).readText()
                }.orEmpty()

                if (statusCode == 401 || statusCode == 403) {
                    throw AiProviderException.NotGranted("Izin belum diberikan untuk mengakses layanan AI.")
                }
                if (statusCode == 429) {
                    throw AiProviderException.RateLimited("Terlalu banyak permintaan. Silakan coba beberapa saat lagi.")
                }
                if (statusCode == 503 || statusCode == 502 || statusCode == 504 || statusCode !in 200..299) {
                    val detail = extractErrorMessage(rawBody)
                    val mapped = if (detail.isNotBlank()) {
                        StudioDefaults.translateErrorToIndonesian(detail)
                    } else {
                        "Layanan AI belum tersedia."
                    }
                    throw AiProviderException.ServiceUnavailable(mapped)
                }

                val content = extractChatCompletionText(rawBody)
                if (content.isBlank()) {
                    throw AiProviderException.ServiceUnavailable("Layanan AI tidak mengembalikan teks jawaban.")
                }
                if (cont.isActive) {
                    cont.resume(content)
                }
            } catch (ce: CancellationException) {
                if (cont.isActive) cont.resumeWithException(ce)
            } catch (pe: AiProviderException) {
                if (cont.isActive) cont.resumeWithException(pe)
            } catch (e: Exception) {
                val mapped = if (cont.isCancelled) {
                    AiProviderException.Aborted("Dihentikan oleh pengguna", e)
                } else {
                    AiProviderException.ServiceUnavailable("Layanan AI belum tersedia.", e)
                }
                if (cont.isActive) cont.resumeWithException(mapped)
            } finally {
                runCatching { connection.disconnect() }
            }
        }
    }

    companion object {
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
            val msg = first.optJSONObject("message")
            if (msg != null) {
                return msg.optString("content", "").trim()
            }
            return first.optString("text", "").trim()
        }

        private fun extractErrorMessage(rawJson: String): String {
            val root = runCatching { JSONObject(rawJson) }.getOrNull() ?: return ""
            val errObj = root.optJSONObject("error")
            return errObj?.optString("message", "")?.trim()
                ?: root.optString("message", "").trim()
        }
    }
}

/**
 * Penyedia respons contoh berlabel jelas ketika penyiapan Firebase AI Logic ditolak
 * dan pengguna belum mengisi endpoint AI langsung.
 */
class FirebaseRequiredPlaceholderProvider(
    private val simulatedDelayMs: Long = 350L
) : AiServiceProvider {

    override val providerId: String = "firebase_required_placeholder"

    override suspend fun generate(request: AiCompletionRequest): String {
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
            ?: request.userPrompt.lineSequence().firstOrNull { it.isNotBlank() }?.take(120)
            ?: "tujuan pengguna"

        val roleLine = extractSectionValue(request.systemPrompt, "Peran Anda:")
        val taskLine = extractSectionValue(request.userPrompt, "Tugas saat ini:")
        val prevLine = extractSectionValue(request.userPrompt, "Hasil langkah sebelumnya:")

        return buildString {
            appendLine("[Respons Contoh - Fitur AI langsung memerlukan Firebase atau Endpoint AI Aktif]")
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
                "Catatan: Aktifkan Firebase AI Logic atau ubah pengaturan Penyedia AI ke endpoint HTTP " +
                    "(misalnya http://127.0.0.1:3001/v1) untuk memperoleh jawaban model secara nyata."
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
    private val placeholderProvider: AiServiceProvider = FirebaseRequiredPlaceholderProvider()
) : AiServiceProvider {

    override val providerId: String = "swappable_registry"

    override suspend fun generate(request: AiCompletionRequest): String {
        val activeProvider = when (request.config.kind) {
            AiProviderKind.OPENAI_COMPATIBLE_HTTP -> httpProvider
            AiProviderKind.FIREBASE_REQUIRED_PLACEHOLDER -> placeholderProvider
        }
        return try {
            activeProvider.generate(request)
        } catch (ce: CancellationException) {
            throw ce
        } catch (pe: AiProviderException) {
            throw pe
        } catch (e: Exception) {
            val lower = e.localizedMessage.orEmpty().lowercase(Locale.ROOT)
            when {
                lower.contains("401") || lower.contains("403") || lower.contains("not_granted") ->
                    throw AiProviderException.NotGranted(cause = e)
                lower.contains("429") || lower.contains("rate_limited") ->
                    throw AiProviderException.RateLimited(cause = e)
                else -> throw AiProviderException.ServiceUnavailable(cause = e)
            }
        }
    }
}
