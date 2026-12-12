package org.agenticai.zero

import android.content.Context
import android.content.pm.PackageManager
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import org.json.JSONObject

/**
 * Jembatan APK <-> Secure Runtime Gateway lokal (127.0.0.1:3002).
 *
 * Polling loopback saja dengan Bearer token lokal dari SecretVault (tidak
 * ditanam di APK): registrasi/heartbeat perangkat, ambil aksi yang sudah
 * disetujui Owner (atau sesi terpercaya), jalankan lewat
 * AazDeviceControlService, laporkan hasil. Tanpa token, bridge diam.
 * Error 401 tidak di-retry berulang: backoff panjang sampai token
 * diperbarui Owner (restart bridge dari layar Device Control).
 * Status nyata (registered/error terakhir) diekspos untuk UI, tanpa token.
 */
object AazDeviceBridge {

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private var job: Job? = null

    @Volatile
    var registered: Boolean = false
        private set

    @Volatile
    var lastError: String? = null
        private set

    @Volatile
    var lastRegisterEpochMs: Long = 0L
        private set

    @Synchronized
    fun start(context: Context) {
        if (job?.isActive == true) return
        val appContext = context.applicationContext
        job = scope.launch { loop(appContext) }
    }

    /** Dipanggil setelah Owner menyimpan token baru agar langsung dipakai. */
    @Synchronized
    fun restart(context: Context) {
        job?.cancel()
        job = null
        registered = false
        lastError = null
        start(context)
    }

    @Synchronized
    fun stop() {
        job?.cancel()
        job = null
    }

    val isRunning: Boolean get() = job?.isActive == true

    private suspend fun loop(context: Context) {
        val vault = SecretVault(context)
        val client = AazGatewayV1Client(tokenProvider = { vault.loadGatewayToken() })
        var tick = 0
        while (scope.isActive) {
            var delayMs = POLL_MS
            try {
                if (vault.loadGatewayToken().isNotBlank()) {
                    if (tick % REGISTER_EVERY_TICKS == 0) {
                        val result = client.registerDevice(
                            accessibilityEnabled = AazDeviceControlService.isEnabled,
                            currentPackage = AazDeviceControlService.lastPackage,
                            capabilities = AazDeviceControlService.CAPABILITIES,
                            appVersion = appVersion(context))
                        result.onSuccess { root ->
                            registered = root.optJSONObject("device")
                                ?.optBoolean("registered", false) ?: false
                            lastRegisterEpochMs = System.currentTimeMillis()
                            lastError = null
                        }.onFailure { err ->
                            registered = false
                            lastError = SecretRedactor.redact(
                                err.message ?: "Registrasi perangkat gagal."
                            )
                            if ((err as? GatewayException)?.code ==
                                GatewayException.UNAUTHORIZED
                            ) {
                                // Token salah: jangan hammer gateway.
                                delayMs = UNAUTHORIZED_BACKOFF_MS
                            }
                        }
                    }
                    tick++
                    if (delayMs == POLL_MS) {
                        pollOnce(client)
                    }
                } else {
                    registered = false
                    lastError = "Token gateway belum disetel."
                }
            } catch (e: Exception) {
                // Gateway belum jalan: coba lagi nanti, jangan crash dan
                // jangan log token.
                lastError = SecretRedactor.redact(
                    e.message ?: "Bridge gagal menghubungi gateway."
                )
            }
            delay(delayMs)
        }
    }

    private suspend fun pollOnce(client: AazGatewayV1Client) {
        val claimed = client.claimNextDeviceAction().getOrNull() ?: return
        val action = claimed.optJSONObject("device_action") ?: return
        val actionId = action.optString("id")
        val payload: JSONObject = action.optJSONObject("payload") ?: JSONObject()
        val service = AazDeviceControlService.instance
        if (service == null) {
            client.reportDeviceResult(
                actionId, ok = false,
                detail = "AccessibilityService AAZ belum aktif di Setelan Aksesibilitas.",
                result = null)
            return
        }
        val (ok, detail, result) = service.perform(payload)
        client.reportDeviceResult(actionId, ok, detail, result)
    }

    private fun appVersion(context: Context): String? = try {
        context.packageManager.getPackageInfo(context.packageName, 0).versionName
    } catch (e: PackageManager.NameNotFoundException) {
        null
    }

    private const val POLL_MS = 2_000L
    private const val REGISTER_EVERY_TICKS = 15
    private const val UNAUTHORIZED_BACKOFF_MS = 30_000L
}
