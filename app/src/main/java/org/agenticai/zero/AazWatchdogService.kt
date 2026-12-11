package org.agenticai.zero

import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.Service
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.IBinder
import androidx.core.app.NotificationCompat
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch

/**
 * Layanan latar belakang ringan untuk memantau kesehatan FreeLLMAPI (127.0.0.1:3001)
 * dan memicu pemulihan otomatis di Termux tanpa mengonsumsi baterai berlebihan.
 */
class AazWatchdogService : Service() {

    private val serviceScope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private var watchdogJob: Job? = null
    private val controlClient = AazControlClient()

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        ensureNotificationChannel()
        val notification = NotificationCompat.Builder(this, CHANNEL_ID)
            .setContentTitle("AAZ v2 Penjaga Layanan")
            .setContentText("Memantau kesehatan FreeLLMAPI & memulihkan otomatis.")
            .setSmallIcon(android.R.drawable.stat_notify_sync)
            .setOngoing(true)
            .setSilent(true)
            .build()

        runCatching {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                startForeground(
                    NOTIFICATION_ID,
                    notification,
                    ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC
                )
            } else {
                startForeground(NOTIFICATION_ID, notification)
            }
        }

        if (watchdogJob?.isActive != true) {
            watchdogJob = serviceScope.launch {
                while (isActive) {
                    val primary = controlClient.probeEndpoint(
                        serviceId = "freellmapi",
                        label = "FreeLLMAPI",
                        urlString = "http://127.0.0.1:3001/health"
                    )
                    if (!primary.healthy) {
                        val healed = controlClient.triggerBackendAutoHeal()
                        if (healed.isFailure) {
                            controlClient.dispatchTermuxAutoRecover(applicationContext)
                        }
                    }
                    delay(WATCHDOG_INTERVAL_MS)
                }
            }
        }
        return START_NOT_STICKY
    }

    override fun onTimeout(startId: Int, fgsType: Int) {
        stopSelf(startId)
        super.onTimeout(startId, fgsType)
    }

    override fun onDestroy() {
        watchdogJob?.cancel()
        serviceScope.cancel()
        super.onDestroy()
    }

    private fun ensureNotificationChannel() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val manager = getSystemService(NotificationManager::class.java) ?: return
            val channel = NotificationChannel(
                CHANNEL_ID,
                "Pemantauan Layanan AAZ v2",
                NotificationManager.IMPORTANCE_LOW
            )
            manager.createNotificationChannel(channel)
        }
    }

    companion object {
        private const val CHANNEL_ID = "aaz_v2_watchdog_channel"
        private const val NOTIFICATION_ID = 2002
        private const val WATCHDOG_INTERVAL_MS = 20_000L
    }
}
