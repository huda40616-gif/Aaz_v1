package org.agenticai.zero

import android.content.Context
import android.content.SharedPreferences
import org.json.JSONArray
import org.json.JSONObject

/** Satu baris riwayat tugas gateway yang bertahan melewati restart aplikasi. */
data class GatewayTaskHistoryItem(
    val taskId: String,
    val goal: String,
    val mode: String,
    val department: String,
    val status: String,
    val summary: String,
    val createdAtEpochMs: Long
)

/**
 * Persistensi non-secret Studio: konfigurasi provider (tanpa API key),
 * mode terakhir, dan riwayat tugas gateway. Secret tetap hanya di
 * [SecretVault] terenkripsi; file ini tidak pernah menulis kredensial.
 * SharedPreferences privat aplikasi (bukan penyimpanan eksternal).
 */
class StudioPersistence(context: Context) {

    private val prefs: SharedPreferences =
        context.applicationContext.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)

    fun saveProviderConfig(config: AiProviderConfig, mode: StudioMode) {
        prefs.edit()
            .putString(KEY_CONFIG_JSON, encodeProviderConfig(config))
            .putString(KEY_MODE, mode.wireValue)
            .apply()
    }

    /** Konfigurasi tersimpan; apiKey selalu kosong (diisi dari Secret Vault). */
    fun loadProviderConfig(): AiProviderConfig? =
        decodeProviderConfig(prefs.getString(KEY_CONFIG_JSON, null))

    fun loadMode(): StudioMode? = when (prefs.getString(KEY_MODE, null)) {
        StudioMode.ZERO.wireValue -> StudioMode.ZERO
        StudioMode.MULTI.wireValue -> StudioMode.MULTI
        else -> null
    }

    fun loadTaskHistory(): List<GatewayTaskHistoryItem> =
        decodeTaskHistory(prefs.getString(KEY_HISTORY_JSON, null))

    fun saveTaskHistory(items: List<GatewayTaskHistoryItem>) {
        prefs.edit().putString(KEY_HISTORY_JSON, encodeTaskHistory(items)).apply()
    }

    companion object {
        private const val PREFS_NAME = "aaz_studio_persistence"
        private const val KEY_CONFIG_JSON = "provider_config_json"
        private const val KEY_MODE = "studio_mode"
        private const val KEY_HISTORY_JSON = "gateway_task_history_json"
        const val MAX_HISTORY = 50

        /** Encode tanpa apiKey/customHeaders (bisa memuat kredensial). */
        fun encodeProviderConfig(config: AiProviderConfig): String = JSONObject().apply {
            put("kind", config.kind.name)
            put("endpoint", config.endpoint)
            put("llamaFallbackEndpoint", config.llamaFallbackEndpoint)
            put("enableOfflineLlamaFallback", config.enableOfflineLlamaFallback)
            put("model", config.model)
            put("connectTimeoutMs", config.connectTimeoutMs)
            put("readTimeoutMs", config.readTimeoutMs)
            put("gatewayRouteTarget", config.gatewayRouteTarget.name)
            put("crushEndpoint", config.crushEndpoint)
            put("openCodeEndpoint", config.openCodeEndpoint)
            put("enableCrushWorker", config.enableCrushWorker)
            put("enableOpenCodeWorker", config.enableOpenCodeWorker)
        }.toString()

        fun decodeProviderConfig(raw: String?): AiProviderConfig? {
            if (raw.isNullOrBlank()) return null
            val obj = runCatching { JSONObject(raw) }.getOrNull() ?: return null
            val defaults = AiProviderConfig()
            return AiProviderConfig(
                kind = runCatching {
                    AiProviderKind.valueOf(obj.optString("kind", defaults.kind.name))
                }.getOrDefault(defaults.kind),
                endpoint = obj.optString("endpoint", defaults.endpoint),
                llamaFallbackEndpoint =
                    obj.optString("llamaFallbackEndpoint", defaults.llamaFallbackEndpoint),
                enableOfflineLlamaFallback =
                    obj.optBoolean("enableOfflineLlamaFallback", defaults.enableOfflineLlamaFallback),
                apiKey = "",
                customHeadersRaw = "",
                model = obj.optString("model", defaults.model),
                connectTimeoutMs = obj.optInt("connectTimeoutMs", defaults.connectTimeoutMs),
                readTimeoutMs = obj.optInt("readTimeoutMs", defaults.readTimeoutMs),
                gatewayRouteTarget = runCatching {
                    GatewayRouteTarget.valueOf(
                        obj.optString("gatewayRouteTarget", defaults.gatewayRouteTarget.name)
                    )
                }.getOrDefault(defaults.gatewayRouteTarget),
                crushEndpoint = obj.optString("crushEndpoint", defaults.crushEndpoint),
                openCodeEndpoint = obj.optString("openCodeEndpoint", defaults.openCodeEndpoint),
                enableCrushWorker = obj.optBoolean("enableCrushWorker", defaults.enableCrushWorker),
                enableOpenCodeWorker =
                    obj.optBoolean("enableOpenCodeWorker", defaults.enableOpenCodeWorker)
            )
        }

        fun encodeTaskHistory(items: List<GatewayTaskHistoryItem>): String {
            val arr = JSONArray()
            items.take(MAX_HISTORY).forEach { item ->
                arr.put(JSONObject().apply {
                    put("taskId", item.taskId)
                    put("goal", SecretRedactor.redact(item.goal).take(500))
                    put("mode", item.mode)
                    put("department", item.department)
                    put("status", item.status)
                    put("summary", SecretRedactor.redact(item.summary).take(500))
                    put("createdAtEpochMs", item.createdAtEpochMs)
                })
            }
            return arr.toString()
        }

        fun decodeTaskHistory(raw: String?): List<GatewayTaskHistoryItem> {
            if (raw.isNullOrBlank()) return emptyList()
            val arr = runCatching { JSONArray(raw) }.getOrNull() ?: return emptyList()
            val out = mutableListOf<GatewayTaskHistoryItem>()
            for (i in 0 until minOf(arr.length(), MAX_HISTORY)) {
                val obj = arr.optJSONObject(i) ?: continue
                out += GatewayTaskHistoryItem(
                    taskId = obj.optString("taskId", ""),
                    goal = obj.optString("goal", ""),
                    mode = obj.optString("mode", ""),
                    department = obj.optString("department", ""),
                    status = obj.optString("status", ""),
                    summary = obj.optString("summary", ""),
                    createdAtEpochMs = obj.optLong("createdAtEpochMs", 0L)
                )
            }
            return out
        }
    }
}
