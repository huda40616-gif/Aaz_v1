package org.agenticai.zero

import android.Manifest
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.activity.viewModels
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import org.agenticai.zero.ui.theme.AazGuidedBridgeTheme

class MainActivity : ComponentActivity() {

    private val bridgeViewModel: GuidedBridgeViewModel by viewModels()
    private var hasStoragePermissionState by mutableStateOf(false)

    private val legacyStoragePermissionsLauncher = registerForActivityResult(
        ActivityResultContracts.RequestMultiplePermissions()
    ) { results ->
        val allGranted = results.values.all { it }
        val currentPermission = allGranted || GuidedBridgePermissionHelper.hasStorageAccessPermission(this)
        hasStoragePermissionState = currentPermission
        bridgeViewModel.refresh(currentPermission)
    }

    private val settingsPermissionLauncher = registerForActivityResult(
        ActivityResultContracts.StartActivityForResult()
    ) {
        val currentPermission = GuidedBridgePermissionHelper.hasStorageAccessPermission(this)
        hasStoragePermissionState = currentPermission
        bridgeViewModel.refresh(currentPermission)
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge(
            statusBarStyle = SystemBarStyle.dark(android.graphics.Color.TRANSPARENT),
            navigationBarStyle = SystemBarStyle.dark(android.graphics.Color.TRANSPARENT)
        )
        DisplayRefreshHelper.applyPreferredRefreshRate(this)

        hasStoragePermissionState = GuidedBridgePermissionHelper.hasStorageAccessPermission(this)
        bridgeViewModel.refresh(hasStoragePermissionState)

        if (!hasStoragePermissionState && Build.VERSION.SDK_INT < Build.VERSION_CODES.R) {
            runCatching {
                legacyStoragePermissionsLauncher.launch(
                    arrayOf(
                        Manifest.permission.READ_EXTERNAL_STORAGE,
                        Manifest.permission.WRITE_EXTERNAL_STORAGE
                    )
                )
            }
        }

        setContent {
            val lifecycleOwner = LocalLifecycleOwner.current
            DisposableEffect(lifecycleOwner) {
                val observer = LifecycleEventObserver { _, event ->
                    if (event == Lifecycle.Event.ON_RESUME) {
                        DisplayRefreshHelper.applyPreferredRefreshRate(this@MainActivity)
                        val updatedPermission = GuidedBridgePermissionHelper.hasStorageAccessPermission(
                            this@MainActivity
                        )
                        hasStoragePermissionState = updatedPermission
                        bridgeViewModel.refresh(updatedPermission)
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
                    onRequestStoragePermission = { requestStorageAccess() },
                    onOpenPermissionSettings = { openAppOrAllFilesSettings() }
                )
            }
        }
    }

    private fun requestStorageAccess() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            openAppOrAllFilesSettings()
        } else {
            val shouldOpenAppDetails = !shouldShowRequestPermissionRationale(
                Manifest.permission.WRITE_EXTERNAL_STORAGE
            ) && !shouldShowRequestPermissionRationale(
                Manifest.permission.READ_EXTERNAL_STORAGE
            )
            val launched = runCatching {
                legacyStoragePermissionsLauncher.launch(
                    arrayOf(
                        Manifest.permission.READ_EXTERNAL_STORAGE,
                        Manifest.permission.WRITE_EXTERNAL_STORAGE
                    )
                )
            }.isSuccess

            if (!launched || shouldOpenAppDetails) {
                if (!launched) openAppDetailsSettings()
            }
        }
    }

    private fun openAppOrAllFilesSettings() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            val appSpecificIntent = Intent(Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION).apply {
                data = Uri.fromParts("package", packageName, null)
            }
            val launchedSpecific = runCatching {
                settingsPermissionLauncher.launch(appSpecificIntent)
            }.isSuccess

            if (!launchedSpecific) {
                val launchedGeneral = runCatching {
                    settingsPermissionLauncher.launch(
                        Intent(Settings.ACTION_MANAGE_ALL_FILES_ACCESS_PERMISSION)
                    )
                }.isSuccess
                if (!launchedGeneral) {
                    openAppDetailsSettings()
                }
            }
        } else {
            openAppDetailsSettings()
        }
    }

    private fun openAppDetailsSettings() {
        runCatching {
            val intent = Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS).apply {
                data = Uri.fromParts("package", packageName, null)
            }
            settingsPermissionLauncher.launch(intent)
        }
    }
}
