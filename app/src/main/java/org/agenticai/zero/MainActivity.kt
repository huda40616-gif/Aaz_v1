package org.agenticai.zero

import android.Manifest
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import androidx.activity.ComponentActivity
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

    private val legacyReadPermissionLauncher = registerForActivityResult(
        ActivityResultContracts.RequestPermission()
    ) { granted ->
        val currentPermission = granted || GuidedBridgePermissionHelper.hasStorageReadPermission(this)
        hasStoragePermissionState = currentPermission
        bridgeViewModel.refresh(currentPermission)
    }

    private val allFilesAccessLauncher = registerForActivityResult(
        ActivityResultContracts.StartActivityForResult()
    ) {
        val currentPermission = GuidedBridgePermissionHelper.hasStorageReadPermission(this)
        hasStoragePermissionState = currentPermission
        bridgeViewModel.refresh(currentPermission)
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()

        hasStoragePermissionState = GuidedBridgePermissionHelper.hasStorageReadPermission(this)
        bridgeViewModel.refresh(hasStoragePermissionState)

        if (!hasStoragePermissionState && Build.VERSION.SDK_INT < Build.VERSION_CODES.R) {
            legacyReadPermissionLauncher.launch(Manifest.permission.READ_EXTERNAL_STORAGE)
        }

        setContent {
            val lifecycleOwner = LocalLifecycleOwner.current
            DisposableEffect(lifecycleOwner) {
                val observer = LifecycleEventObserver { _, event ->
                    if (event == Lifecycle.Event.ON_RESUME) {
                        val updatedPermission = GuidedBridgePermissionHelper.hasStorageReadPermission(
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
                    onRequestStoragePermission = { requestStorageAccess() }
                )
            }
        }
    }

    private fun requestStorageAccess() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            val appSpecificIntent = Intent(Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION).apply {
                data = Uri.fromParts("package", packageName, null)
            }
            val launchedSpecific = runCatching {
                allFilesAccessLauncher.launch(appSpecificIntent)
            }.isSuccess

            if (!launchedSpecific) {
                runCatching {
                    allFilesAccessLauncher.launch(
                        Intent(Settings.ACTION_MANAGE_ALL_FILES_ACCESS_PERMISSION)
                    )
                }
            }
        } else {
            runCatching {
                legacyReadPermissionLauncher.launch(Manifest.permission.READ_EXTERNAL_STORAGE)
            }
        }
    }
}
