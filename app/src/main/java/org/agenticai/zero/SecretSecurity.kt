package org.agenticai.zero

import android.content.Context
import android.content.SharedPreferences
import androidx.security.crypto.EncryptedSharedPreferences
import androidx.security.crypto.MasterKey
import java.security.MessageDigest

/**
 * Redaksi kredensial global untuk UI, log kerja, salinan hasil, dan audit SQLite
 * agar token/API key (termasuk kunci aktif yang tersimpan di SecureStore/SecretVault)
 * tidak pernah bocor sebagai teks mentah.
 */
object SecretRedactor {
    private val bearerRegex = Regex("""(?i)\bBearer\s+[A-Za-z0-9._~+/=-]{8,}""")
    private val knownPrefixRegex = Regex(
        """(?i)\b(?:freellmapi-[0-9a-f]{12,}|sk-[A-Za-z0-9_-]{12,}|hf_[A-Za-z0-9]{12,}|gh[pousr]_[A-Za-z0-9]{16,}|AIza[0-9A-Za-z_-]{16,})\b"""
    )
    private val keyValueRegex = Regex(
        """(?i)\b(api[_-]?key|access[_-]?token|auth[_-]?token|refresh[_-]?token|client[_-]?secret|password|passwd|secret)\s*[:=]\s*["']?([^\s"',;]{4,})"""
    )

    fun redact(input: String?, extraSecret: String? = null): String {
        if (input.isNullOrEmpty()) return ""
        var out = bearerRegex.replace(input, "Bearer [REDACTED]")
        out = knownPrefixRegex.replace(out, "[REDACTED]")
        out = keyValueRegex.replace(out) { mr -> "${mr.groupValues[1]}=[REDACTED]" }
        val activeSecret = extraSecret?.trim().orEmpty()
        if (activeSecret.length >= 4) {
            out = out.replace(activeSecret, "[REDACTED]")
        }
        return out
    }
}

object Endpoint {
    fun redact(text: String?, activeApiKey: String = ""): String =
        SecretRedactor.redact(text, activeApiKey)
}

/**
 * Penyimpanan terenkripsi khusus kredensial (EncryptedSharedPreferences + Android Keystore AES256-GCM).
 * State sesi UI tidak pernah disimpan di sini; hanya token API opsional yang diset oleh Owner.
 */
class SecretVault(context: Context) {

    private val appContext = context.applicationContext

    @Suppress("DEPRECATION")
    private val prefs: SharedPreferences? by lazy {
        try {
            val masterKey = MasterKey.Builder(appContext)
                .setKeyScheme(MasterKey.KeyScheme.AES256_GCM)
                .build()
            EncryptedSharedPreferences.create(
                appContext,
                VAULT_FILE_NAME,
                masterKey,
                EncryptedSharedPreferences.PrefKeyEncryptionScheme.AES256_SIV,
                EncryptedSharedPreferences.PrefValueEncryptionScheme.AES256_GCM
            )
        } catch (e: Exception) {
            null
        }
    }

    @Volatile
    private var inMemoryFallbackKey: String = ""

    @Volatile
    private var inMemoryGatewayToken: String = ""

    fun loadApiKey(defaultFallback: String = BuildConfig.FREELLMAPI_API_KEY): String {
        val stored = try {
            prefs?.getString(KEY_API_TOKEN, null)
        } catch (e: Exception) {
            null
        } ?: inMemoryFallbackKey
        return stored.takeIf { it.isNotBlank() } ?: defaultFallback
    }

    fun saveApiKey(apiKey: String) {
        val trimmed = apiKey.trim()
        inMemoryFallbackKey = trimmed
        try {
            prefs?.edit()?.apply {
                if (trimmed.isEmpty()) remove(KEY_API_TOKEN) else putString(KEY_API_TOKEN, trimmed)
                apply()
            }
        } catch (e: Exception) {
            // Fallback di memori sudah diperbarui agar aplikasi tetap berjalan aman
        }
    }

    /** Token lokal Secure Runtime Gateway (127.0.0.1:3002), terpisah dari API key provider. */
    fun loadGatewayToken(): String {
        val stored = try {
            prefs?.getString(KEY_GATEWAY_TOKEN, null)
        } catch (e: Exception) {
            null
        } ?: inMemoryGatewayToken
        return stored.orEmpty()
    }

    fun saveGatewayToken(token: String) {
        val trimmed = token.trim()
        inMemoryGatewayToken = trimmed
        try {
            prefs?.edit()?.apply {
                if (trimmed.isEmpty()) remove(KEY_GATEWAY_TOKEN)
                else putString(KEY_GATEWAY_TOKEN, trimmed)
                apply()
            }
        } catch (e: Exception) {
            // Fallback memori sudah diperbarui.
        }
    }

    fun clearApiKey() {
        inMemoryFallbackKey = ""
        try {
            prefs?.edit()?.remove(KEY_API_TOKEN)?.apply()
        } catch (e: Exception) {
            // Abaikan bila store terenkripsi belum tersedia pada perangkat uji
        }
    }

    companion object {
        private const val VAULT_FILE_NAME = "aaz_v2_secret_vault"
        private const val KEY_API_TOKEN = "freellmapi_api_key"
        private const val KEY_GATEWAY_TOKEN = "aaz_gateway_token"
    }
}

/**
 * Antarmuka kompatibel SecureStore untuk membaca/menyimpan API key secara terenkripsi.
 */
object SecureStore {
    @Volatile
    private var cachedVault: SecretVault? = null

    private fun vault(ctx: Context): SecretVault {
        val appCtx = ctx.applicationContext
        return cachedVault ?: synchronized(this) {
            cachedVault ?: SecretVault(appCtx).also { cachedVault = it }
        }
    }

    fun getApiKey(ctx: Context): String = vault(ctx).loadApiKey("")

    fun setApiKey(ctx: Context, value: String) = vault(ctx).saveApiKey(value)
}

/**
 * Jembatan integritas buffer berkecepatan tinggi: menggunakan library C++/ARM64 opsional (`aaz_native`)
 * bila dikompilasi dengan NDK, dan otomatis beralih ke implementasi JVM SHA-256 murni.
 */
object FastIntegrityBridge {
    private val nativeLoaded: Boolean = try {
        System.loadLibrary("aaz_native")
        true
    } catch (e: UnsatisfiedLinkError) {
        false
    } catch (e: SecurityException) {
        false
    }

    private external fun nativeFastDigest64(payload: ByteArray): Long

    fun isNativeActive(): Boolean = nativeLoaded

    fun digestHex(text: String): String {
        val bytes = text.toByteArray(Charsets.UTF_8)
        if (nativeLoaded) {
            val fast = try {
                nativeFastDigest64(bytes)
            } catch (e: Exception) {
                null
            }
            if (fast != null) {
                return java.lang.Long.toHexString(fast)
            }
        }
        val sha = MessageDigest.getInstance("SHA-256").digest(bytes)
        return sha.take(8).joinToString("") { "%02x".format(it) }
    }
}
