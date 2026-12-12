package org.agenticai.zero

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.activity.viewModels
import androidx.compose.runtime.DisposableEffect
import androidx.core.content.ContextCompat
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import org.agenticai.zero.ui.theme.AazGuidedBridgeTheme

class MainActivity : ComponentActivity() {

    private val bridgeViewModel: GuidedBridgeViewModel by viewModels()
    // Tanpa izin penyimpanan luas: snapshot file IPC opsional tidak dipakai;
    // jalur utama gateway HTTP loopback + penyimpanan privat aplikasi.
    private val hasStoragePermissionState = false

    private val notificationPermissionLauncher = registerForActivityResult(
        ActivityResultContracts.RequestPermission()
    ) { granted ->
        if (granted) {
            startWatchdogServiceSafely()
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge(
            statusBarStyle = SystemBarStyle.dark(android.graphics.Color.TRANSPARENT),
            navigationBarStyle = SystemBarStyle.dark(android.graphics.Color.TRANSPARENT)
        )
        DisplayRefreshHelper.applyPreferredRefreshRate(this)

        bridgeViewModel.attachSecretVault(SecretVault(this))
        bridgeViewModel.attachPersistence(applicationContext)
        bridgeViewModel.attachApprovalRepository(
            ApprovalRepository(
                context = applicationContext,
                activeKeyProvider = { bridgeViewModel.uiState.value.providerConfig.apiKey }
            )
        )
        bridgeViewModel.startHealthMonitoring(applicationContext)
        // Bridge kontrol perangkat: diam tanpa token gateway, loopback saja.
        AazDeviceBridge.start(applicationContext)
        ensureNotificationsAndWatchdog()


        setContent {
            val lifecycleOwner = LocalLifecycleOwner.current
            DisposableEffect(lifecycleOwner) {
                val observer = LifecycleEventObserver { _, event ->
                    if (event == Lifecycle.Event.ON_RESUME) {
                        DisplayRefreshHelper.applyPreferredRefreshRate(this@MainActivity)
                        bridgeViewModel.refresh(hasStoragePermissionState)
                    }
                }
                lifecycleOwner.lifecycle.addObserver(observer)
                onDispose {
                    lifecycleOwner.lifecycle.removeObserver(observer)
                }
            }

            AazGuidedBridgeTheme {
                GuidedBridgeAllInOne(
                    viewModel = bridgeViewModel,
                    hasStoragePermission = hasStoragePermissionState,
                    onRequestStoragePermission = { bridgeViewModel.refresh(false) },
                    onOpenPermissionSettings = { bridgeViewModel.refresh(false) }
                )
            }
        }
    }

    private fun ensureNotificationsAndWatchdog() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            val granted = ContextCompat.checkSelfPermission(
                this,
                Manifest.permission.POST_NOTIFICATIONS
            ) == PackageManager.PERMISSION_GRANTED
            if (granted) {
                startWatchdogServiceSafely()
            } else {
                runCatching {
                    notificationPermissionLauncher.launch(Manifest.permission.POST_NOTIFICATIONS)
                }
            }
        } else {
            startWatchdogServiceSafely()
        }
    }

    private fun startWatchdogServiceSafely() {
        val started = runCatching {
            val svcIntent = Intent(this, AazWatchdogService::class.java)
            ContextCompat.startForegroundService(this, svcIntent)
            true
        }.getOrDefault(false)
        bridgeViewModel.setWatchdogRunning(started)
    }

}
