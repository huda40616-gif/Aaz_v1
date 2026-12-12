package org.agenticai.zero

import android.app.Activity
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.provider.Settings
import android.text.InputType
import android.view.ViewGroup
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast

/**
 * Layar kecil Owner untuk kontrol perangkat: status AccessibilityService,
 * token gateway lokal, dan jalan pintas ke Setelan Aksesibilitas.
 * Sengaja terpisah agar UI Agentic AI Studio existing tidak berubah.
 */
class AazDeviceControlActivity : Activity() {

    private lateinit var statusView: TextView
    private lateinit var gatewayStatusView: TextView
    private lateinit var tokenInput: EditText
    private lateinit var aiStatusView: TextView

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val vault = SecretVault(this)
        val layout = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(48, 48, 48, 48)
            layoutParams = ViewGroup.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.MATCH_PARENT)
        }
        layout.addView(TextView(this).apply {
            text = "AAZ Device Control"
            textSize = 22f
        })
        statusView = TextView(this).apply { textSize = 16f }
        layout.addView(statusView)
        layout.addView(TextView(this).apply {
            text = "Token gateway lokal (sama dengan AAZ_GATEWAY_TOKEN di Termux). " +
                "Token disimpan terenkripsi di perangkat ini, tidak ditanam di APK."
        })
        tokenInput = EditText(this).apply {
            hint = "Token gateway"
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_PASSWORD
            setText(vault.loadGatewayToken())
        }
        layout.addView(tokenInput)
        layout.addView(Button(this).apply {
            text = "Simpan token & mulai bridge"
            setOnClickListener {
                vault.saveGatewayToken(tokenInput.text.toString())
                AazDeviceBridge.restart(applicationContext)
                Toast.makeText(
                    this@AazDeviceControlActivity,
                    "Token tersimpan. Bridge polling 127.0.0.1:3002.",
                    Toast.LENGTH_SHORT).show()
                refreshStatus()
            }
        })
        gatewayStatusView = TextView(this).apply {
            text = "Status gateway/perangkat: belum dicek."
        }
        layout.addView(gatewayStatusView)
        layout.addView(Button(this).apply {
            text = "Cek status gateway & perangkat"
            setOnClickListener { checkGatewayStatus() }
        })
        layout.addView(Button(this).apply {
            text = "Buka Agentic AI studio"
            setOnClickListener {
                // Layar utama Studio berada di task terpisah (singleTask),
                // jadi ini selalu membuka Studio, bukan layar token ini.
                startActivity(Intent(
                    this@AazDeviceControlActivity, MainActivity::class.java)
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or
                        Intent.FLAG_ACTIVITY_CLEAR_TOP))
            }
        })
        layout.addView(Button(this).apply {
            text = "Buka Setelan Aksesibilitas"
            setOnClickListener {
                startActivity(Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS)
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
            }
        })
        layout.addView(TextView(this).apply {
            text = "Aktifkan \"AAZ Device Control\" di Setelan Aksesibilitas agar AAZ " +
                "bisa membaca layar dan menjalankan aksi yang sudah kamu setujui. " +
                "Kamu bisa mematikannya kapan saja dari Setelan yang sama."
        })

        // Panel setup AI: FreeLLMAPI butuh API key provider gratis dari
        // Owner di dashboard lokal. Tanpa itu chat gagal error 503.
        layout.addView(TextView(this).apply {
            text = "Setup AI (FreeLLMAPI)"
            textSize = 18f
        })
        layout.addView(TextView(this).apply { text = FreeLlmSetup.INSTRUCTIONS })
        layout.addView(Button(this).apply {
            text = "Buka Dashboard FreeLLMAPI"
            setOnClickListener {
                runCatching {
                    startActivity(Intent(
                        Intent.ACTION_VIEW, Uri.parse(FreeLlmSetup.DASHBOARD_URL))
                        .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
                }.onFailure {
                    Toast.makeText(
                        this@AazDeviceControlActivity,
                        "Browser tidak bisa dibuka. Buka manual: " +
                            FreeLlmSetup.DASHBOARD_URL,
                        Toast.LENGTH_LONG).show()
                }
            }
        })
        aiStatusView = TextView(this).apply {
            text = "Status AI: belum dicek. Ketuk \"Cek Status AI\"."
        }
        layout.addView(Button(this).apply {
            text = "Cek Status AI"
            setOnClickListener {
                aiStatusView.text = "Status AI: sedang memeriksa FreeLLMAPI..."
                Thread {
                    val result = FreeLlmSetup.checkStatusBlocking()
                    runOnUiThread { aiStatusView.text = result }
                }.start()
            }
        })
        layout.addView(aiStatusView)
        setContentView(ScrollView(this).apply { addView(layout) })
        AazDeviceBridge.start(applicationContext)
    }

    override fun onResume() {
        super.onResume()
        refreshStatus()
    }

    private fun refreshStatus() {
        val enabled = AazDeviceControlService.isEnabled
        val bridgeText = if (AazDeviceBridge.isRunning) "berjalan" else "berhenti"
        val registeredText = if (AazDeviceBridge.registered) {
            "perangkat TERDAFTAR di gateway"
        } else {
            "perangkat belum terdaftar di gateway"
        }
        statusView.text = if (enabled) {
            "Status: AccessibilityService AKTIF. Bridge: $bridgeText, $registeredText."
        } else {
            "Status: AccessibilityService BELUM aktif. Bridge: $bridgeText, " +
                "$registeredText. Aktifkan lewat tombol Setelan Aksesibilitas di bawah."
        }
    }

    /** Cek nyata GET /v1/health + GET /v1/device/status (Bearer). */
    private fun checkGatewayStatus() {
        gatewayStatusView.text = "Status gateway/perangkat: sedang memeriksa..."
        val vault = SecretVault(this)
        Thread {
            val client = AazGatewayV1Client(
                tokenProvider = { vault.loadGatewayToken() },
                ioDispatcher = kotlinx.coroutines.Dispatchers.IO
            )
            val message = kotlinx.coroutines.runBlocking {
                val health = client.health()
                if (health.isFailure) {
                    "Gateway OFFLINE: tidak terjangkau di 127.0.0.1:3002. " +
                        "Jalankan gateway di Termux (mis. aaz-on), lalu cek lagi."
                } else {
                    val deviceResult = client.deviceStatus()
                    deviceResult.fold(
                        onSuccess = { root ->
                            val device = root.optJSONObject("device")
                            val registered = device?.optBoolean("registered", false) ?: false
                            val accessibility =
                                device?.optBoolean("accessibility_enabled", false) ?: false
                            val lastSeen = device?.optString("last_seen_at", "").orEmpty()
                            if (registered) {
                                "Gateway HEALTHY. Perangkat TERDAFTAR" +
                                    (if (accessibility) ", AccessibilityService aktif" else ", AccessibilityService belum aktif") +
                                    (if (lastSeen.isNotBlank() && lastSeen != "null") ", terakhir terlihat $lastSeen." else ".")
                            } else {
                                "Gateway HEALTHY, tetapi perangkat BELUM terdaftar. " +
                                    "Simpan token yang benar lalu tunggu bridge mendaftar."
                            }
                        },
                        onFailure = { err ->
                            "Gateway hidup, tetapi status perangkat gagal: " +
                                SecretRedactor.redact(err.message ?: "error tidak diketahui")
                        }
                    )
                }
            }
            runOnUiThread {
                gatewayStatusView.text = message
                refreshStatus()
            }
        }.start()
    }
}
