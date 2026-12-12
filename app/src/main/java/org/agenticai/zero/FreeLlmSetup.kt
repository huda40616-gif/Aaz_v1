package org.agenticai.zero

import java.io.BufferedReader
import java.io.InputStreamReader
import java.net.HttpURLConnection
import java.net.URL
import org.json.JSONObject

/**
 * Bantuan setup FreeLLMAPI lokal (127.0.0.1:3001) untuk Owner.
 *
 * FreeLLMAPI hanya jembatan: ia tidak membawa API key sendiri. Tanpa key
 * provider yang ditambah Owner di dashboard, panggilan chat gagal HTTP 503
 * "No candidate model has a configured, usable provider key". Objek ini
 * hanya menampilkan petunjuk dan memeriksa status; ia TIDAK membuat key,
 * tidak menyimpan key, dan tidak mengklaim AI siap sebelum chat terbukti.
 */
object FreeLlmSetup {

    const val DASHBOARD_URL = "http://127.0.0.1:3001"
    const val MODELS_URL = "http://127.0.0.1:3001/v1/models"

    val INSTRUCTIONS: String =
        "AI belum jalan kalau FreeLLMAPI belum punya API key provider.\n" +
            "Cara menambahkannya (gratis, sekali saja):\n" +
            "1. Ketuk tombol \"Buka Dashboard FreeLLMAPI\".\n" +
            "2. Di dashboard, buka menu Providers atau API Keys.\n" +
            "3. Tempel API key provider GRATIS punyamu, lalu simpan.\n" +
            "4. Pilih model gratisnya, lalu kembali ke aplikasi ini.\n" +
            "5. Ketuk \"Cek Status AI\", lalu coba kirim prompt lagi.\n" +
            "Alternatif lokal tanpa key provider: jalankan llama.cpp di " +
            "Termux, lalu di dashboard menu Kunci/Keys tambah Custom " +
            "provider dengan Basis URL http://127.0.0.1:8080/v1, model " +
            "qwen2.5-3b-local, dan kunci API diisi \"local\".\n" +
            "Jangan bagikan API key ke siapa pun, termasuk ke chat. " +
            "Key hanya disimpan di dashboard FreeLLMAPI di tablet ini."

    /** True bila teks error menunjukkan belum ada provider key yang usable. */
    fun isNoProviderKeyError(text: String?): Boolean {
        if (text.isNullOrBlank()) return false
        val lower = text.lowercase()
        return lower.contains("no candidate model") ||
            lower.contains("no key configured") ||
            lower.contains("usable provider key") ||
            lower.contains("add provider api keys") ||
            (lower.contains("503") && lower.contains("provider"))
    }

    /**
     * Pesan jujur berbahasa Indonesia sederhana untuk error 503/no key.
     * Ini BUKAN jawaban AI dan tidak menyembunyikan kegagalan.
     */
    fun friendlyNoProviderKeyMessage(detail: String? = null): String {
        val cleanDetail = SecretRedactor.redact(detail.orEmpty()).trim()
        return buildString {
            appendLine("AI belum bisa menjawab.")
            appendLine(
                "Penyebabnya: FreeLLMAPI di tablet ini hidup, tapi belum ada " +
                    "model yang bisa dipakai (error 503), karena API key " +
                    "provider belum ditambahkan dan custom provider lokal " +
                    "llama.cpp juga belum terdaftar."
            )
            appendLine()
            appendLine(INSTRUCTIONS)
            appendLine()
            append(
                "Setelah key gratis atau custom provider lokal llama.cpp " +
                    "ditambah dan disimpan, kirim prompt lagi. Sampai itu " +
                    "dilakukan, jawaban AI memang belum tersedia."
            )
            if (cleanDetail.isNotBlank()) {
                appendLine()
                appendLine()
                append("Detail teknis: $cleanDetail")
            }
        }.trim()
    }

    /**
     * Ubah hasil GET /v1/models menjadi status yang mudah dipahami.
     * Daftar model yang muncul TIDAK membuktikan key sudah ada, jadi pesan
     * tetap mengarahkan ke setup bila chat masih gagal 503.
     */
    fun statusMessage(httpCode: Int, body: String): String {
        if (httpCode != HttpURLConnection.HTTP_OK) {
            val detail = SecretRedactor.redact(extractErrorMessage(body)).trim()
            return buildString {
                appendLine(
                    "FreeLLMAPI menjawab, tapi status AI belum siap " +
                        "(HTTP $httpCode)."
                )
                appendLine(INSTRUCTIONS)
                if (detail.isNotBlank()) {
                    appendLine()
                    append("Detail teknis: $detail")
                }
            }.trim()
        }
        val count = countModels(body)
        return when {
            count == null ->
                "FreeLLMAPI terhubung, tapi daftar modelnya tidak terbaca. " +
                    "Coba buka dashboard dan pastikan model gratis sudah dipilih.\n\n" +
                    INSTRUCTIONS
            count == 0 ->
                "FreeLLMAPI terhubung, tapi belum ada model yang tersedia. " +
                    "Ini biasanya karena API key provider belum ditambahkan.\n\n" +
                    INSTRUCTIONS
            else ->
                "FreeLLMAPI terhubung. Ada $count model terdaftar.\n" +
                    "Catatan: daftar model saja belum membuktikan API key sudah ada. " +
                    "Kalau kirim prompt masih gagal error 503, tambahkan API key " +
                    "provider gratis di dashboard seperti langkah di bawah.\n\n" +
                    INSTRUCTIONS
        }
    }

    fun unreachableMessage(reason: String? = null): String {
        val clean = SecretRedactor.redact(reason.orEmpty()).trim()
        return buildString {
            appendLine("FreeLLMAPI tidak terhubung di $DASHBOARD_URL.")
            appendLine(
                "Pastikan FreeLLMAPI sedang berjalan di Termux di tablet ini, " +
                    "lalu ketuk \"Cek Status AI\" lagi."
            )
            append(INSTRUCTIONS)
            if (clean.isNotBlank()) {
                appendLine()
                appendLine()
                append("Detail teknis: $clean")
            }
        }.trim()
    }

    /**
     * Pemeriksaan blocking; panggil dari thread latar / Dispatchers.IO.
     * Hanya membaca GET /v1/models di loopback, tanpa mengirim key apa pun.
     */
    fun checkStatusBlocking(timeoutMs: Int = 4_000): String {
        var connection: HttpURLConnection? = null
        return try {
            connection = (URL(MODELS_URL).openConnection() as HttpURLConnection).apply {
                requestMethod = "GET"
                connectTimeout = timeoutMs
                readTimeout = timeoutMs
                setRequestProperty("Accept", "application/json")
            }
            val code = connection.responseCode
            val stream = if (code == HttpURLConnection.HTTP_OK) {
                connection.inputStream
            } else {
                connection.errorStream
            }
            val body = stream?.use { input ->
                BufferedReader(InputStreamReader(input, Charsets.UTF_8)).readText()
            }.orEmpty()
            statusMessage(code, body)
        } catch (e: Exception) {
            unreachableMessage(e.localizedMessage ?: e.javaClass.simpleName)
        } finally {
            runCatching { connection?.disconnect() }
        }
    }

    private fun countModels(body: String): Int? {
        if (body.isBlank()) return null
        val root = runCatching { JSONObject(body) }.getOrNull() ?: return null
        val data = root.optJSONArray("data") ?: return null
        return data.length()
    }

    private fun extractErrorMessage(body: String): String {
        if (body.isBlank()) return ""
        val root = runCatching { JSONObject(body) }.getOrNull() ?: return ""
        val errObj = root.optJSONObject("error")
        return errObj?.optString("message", "")?.trim()
            ?: root.optString("message", "").trim()
    }
}
