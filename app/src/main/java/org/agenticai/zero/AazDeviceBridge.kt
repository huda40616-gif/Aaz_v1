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
 * Polling loopback saja dengan token lokal dari SecretVault (tidak
 * ditanam di APK). Mendaftarkan status AccessibilityService, mengambil
 * aksi perangkat yang sudah disetujui Owner (atau sesi terpercaya),
 * menjalankannya lewat AazDeviceControlService, dan melaporkan hasil.
 * Tanpa token, bridge diam (tidak mencoba tanpa autentikasi).
 */
object AazDeviceBridge {

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private var job: Job? = null

    @Synchronized
    fun start(context: Context) {
        if (job?.isActive == true) return
        val appContext = context.applicationContext
        job = scope.launch { loop(appContext) }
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
            try {
                if (vault.loadGatewayToken().isNotBlank()) {
                    if (tick % REGISTER_EVERY_TICKS == 0) {
                        client.registerDevice(
                            accessibilityEnabled = AazDeviceControlService.isEnabled,
                            currentPackage = AazDeviceControlService.lastPackage,
                            capabilities = AazDeviceControlService.CAPABILITIES,
                            appVersion = appVersion(context))
                    }
                    tick++
                    pollOnce(client)
                }
            } catch (e: Exception) {
                // Gateway belum jalan / token salah: coba lagi nanti,
                // jangan crash dan jangan log token.
            }
            delay(POLL_MS)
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
}
