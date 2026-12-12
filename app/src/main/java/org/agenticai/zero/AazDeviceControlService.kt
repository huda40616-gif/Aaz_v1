package org.agenticai.zero

import android.accessibilityservice.AccessibilityService
import android.accessibilityservice.GestureDescription
import android.content.Intent
import android.graphics.Bitmap
import android.graphics.Path
import android.graphics.Rect
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.util.Base64
import android.view.Display
import android.view.accessibility.AccessibilityEvent
import android.view.accessibility.AccessibilityNodeInfo
import java.io.ByteArrayOutputStream
import java.util.concurrent.CountDownLatch
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import org.json.JSONArray
import org.json.JSONObject

/**
 * Kontrol perangkat AAZ lewat AccessibilityService.
 *
 * Hanya aktif bila Owner mengaktifkannya sendiri di
 * Setelan > Aksesibilitas. Service ini tidak menerima perintah dari
 * jaringan: perintah datang dari AazDeviceBridge yang polling gateway
 * lokal 127.0.0.1:3002, dan mutasi perangkat sudah melewati approval
 * Owner / sesi terpercaya di gateway sebelum sampai ke sini.
 *
 * Pertahanan berlapis di sisi perangkat:
 * - tidak mengetik ke field password/PIN/OTP,
 * - tidak membuka aplikasi Setelan sistem,
 * - teks field password tidak pernah masuk snapshot.
 */
class AazDeviceControlService : AccessibilityService() {

    override fun onServiceConnected() {
        super.onServiceConnected()
        instance = this
        AazDeviceBridge.start(applicationContext)
    }

    override fun onAccessibilityEvent(event: AccessibilityEvent?) {
        val pkg = event?.packageName?.toString()
        if (!pkg.isNullOrBlank()) lastPackage = pkg
    }

    override fun onInterrupt() = Unit

    override fun onDestroy() {
        if (instance === this) instance = null
        super.onDestroy()
    }

    // --- snapshot -------------------------------------------------------
    fun snapshot(): JSONObject {
        val root = rootInActiveWindow
            ?: return JSONObject().apply {
                put("package", lastPackage ?: JSONObject.NULL)
                put("nodes", JSONArray())
                put("detail", "Tidak ada jendela aktif.")
            }
        val nodes = JSONArray()
        // BFS dengan ref jalur indeks anak: stabil untuk snapshot ini,
        // dapat di-resolve ulang dari root selama UI belum berubah.
        val queue = ArrayDeque<Pair<AccessibilityNodeInfo, String>>()
        queue.add(root to "0")
        var visited = 0
        while (queue.isNotEmpty() && visited < MAX_NODES) {
            val (node, ref) = queue.removeFirst()
            visited++
            val bounds = Rect()
            node.getBoundsInScreen(bounds)
            val isPassword = node.isPassword
            nodes.put(JSONObject().apply {
                put("ref", ref)
                put("text", if (isPassword) JSONObject.NULL
                    else node.text?.toString()?.take(MAX_TEXT) ?: JSONObject.NULL)
                put("content_description",
                    node.contentDescription?.toString()?.take(MAX_TEXT) ?: JSONObject.NULL)
                put("class_name", node.className?.toString() ?: JSONObject.NULL)
                put("package", node.packageName?.toString() ?: JSONObject.NULL)
                put("view_id", node.viewIdResourceName ?: JSONObject.NULL)
                put("bounds", JSONObject().apply {
                    put("left", bounds.left); put("top", bounds.top)
                    put("right", bounds.right); put("bottom", bounds.bottom)
                })
                put("clickable", node.isClickable)
                put("editable", node.isEditable)
                put("password", isPassword)
                put("enabled", node.isEnabled)
                put("focused", node.isFocused)
                put("scrollable", node.isScrollable)
                put("checkable", node.isCheckable)
                if (node.isCheckable) put("checked", node.isChecked)
            })
            if (ref.count { it == '.' } < MAX_DEPTH) {
                for (i in 0 until node.childCount) {
                    node.getChild(i)?.let { queue.add(it to "$ref.$i") }
                }
            }
        }
        return JSONObject().apply {
            put("package", root.packageName?.toString() ?: lastPackage ?: JSONObject.NULL)
            put("nodes", nodes)
            put("truncated", queue.isNotEmpty())
        }
    }

    private fun resolveRef(ref: String): AccessibilityNodeInfo? {
        val parts = ref.split(".").map { it.toIntOrNull() ?: return null }
        if (parts.isEmpty() || parts[0] != 0) return null
        var node = rootInActiveWindow ?: return null
        for (index in parts.drop(1)) {
            node = node.getChild(index) ?: return null
        }
        return node
    }

    // --- eksekusi aksi (dipanggil bridge dari thread IO) -----------------
    /** Mengembalikan (ok, detail, result). */
    fun perform(action: JSONObject): Triple<Boolean, String, JSONObject?> {
        return try {
            when (action.optString("type")) {
                "snapshot" -> Triple(true, "snapshot", JSONObject().put("snapshot", snapshot()))
                "tap" -> tap(action)
                "swipe" -> gesture(
                    action.getInt("x1"), action.getInt("y1"),
                    action.getInt("x2"), action.getInt("y2"),
                    action.optInt("duration_ms", 300))
                "scroll" -> scroll(action.optString("direction", "down"))
                "type_text" -> typeText(action.optString("text"))
                "open_app" -> openApp(action.optString("package"))
                "back" -> global(GLOBAL_ACTION_BACK, "back")
                "home" -> global(GLOBAL_ACTION_HOME, "home")
                "recents" -> global(GLOBAL_ACTION_RECENTS, "recents")
                "screenshot" -> screenshot()
                else -> Triple(false, "Jenis aksi tidak dikenal.", null)
            }
        } catch (e: Exception) {
            Triple(false, "Gagal: ${e.javaClass.simpleName}", null)
        }
    }

    private fun tap(action: JSONObject): Triple<Boolean, String, JSONObject?> {
        val ref = action.optString("ref")
        if (ref.isNotBlank()) {
            val node = resolveRef(ref)
                ?: return Triple(false, "Elemen ref=$ref tidak ditemukan (UI berubah?).", null)
            val bounds = Rect()
            node.getBoundsInScreen(bounds)
            if (bounds.isEmpty) return Triple(false, "Elemen tidak terlihat.", null)
            return gesture(bounds.centerX(), bounds.centerY(),
                bounds.centerX(), bounds.centerY(), TAP_MS)
        }
        val x = action.getInt("x")
        val y = action.getInt("y")
        return gesture(x, y, x, y, TAP_MS)
    }

    private fun scroll(direction: String): Triple<Boolean, String, JSONObject?> {
        val metrics = resources.displayMetrics
        val cx = metrics.widthPixels / 2
        val cy = metrics.heightPixels / 2
        val dx = metrics.widthPixels / 3
        val dy = metrics.heightPixels / 3
        return when (direction) {
            "down" -> gesture(cx, cy + dy, cx, cy - dy, 350)
            "up" -> gesture(cx, cy - dy, cx, cy + dy, 350)
            "left" -> gesture(cx + dx, cy, cx - dx, cy, 350)
            "right" -> gesture(cx - dx, cy, cx + dx, cy, 350)
            else -> Triple(false, "Arah scroll tidak valid.", null)
        }
    }

    private fun gesture(
        x1: Int, y1: Int, x2: Int, y2: Int, durationMs: Int
    ): Triple<Boolean, String, JSONObject?> {
        val path = Path().apply {
            moveTo(x1.toFloat(), y1.toFloat())
            lineTo(x2.toFloat(), y2.toFloat())
        }
        val description = GestureDescription.Builder()
            .addStroke(GestureDescription.StrokeDescription(
                path, 0, durationMs.toLong().coerceIn(1, 2000)))
            .build()
        val latch = CountDownLatch(1)
        var completed = false
        val dispatched = dispatchGesture(description, object : GestureResultCallback() {
            override fun onCompleted(gestureDescription: GestureDescription?) {
                completed = true
                latch.countDown()
            }

            override fun onCancelled(gestureDescription: GestureDescription?) {
                latch.countDown()
            }
        }, Handler(Looper.getMainLooper()))
        if (!dispatched) return Triple(false, "Gesture ditolak sistem.", null)
        latch.await(3, TimeUnit.SECONDS)
        return Triple(completed, if (completed) "gesture selesai" else "gesture dibatalkan/timeout", null)
    }

    private fun typeText(text: String): Triple<Boolean, String, JSONObject?> {
        if (text.isEmpty()) return Triple(false, "Teks kosong.", null)
        val node = findFocus(AccessibilityNodeInfo.FOCUS_INPUT)
            ?: return Triple(false, "Tidak ada field input yang fokus.", null)
        if (node.isPassword) {
            return Triple(false, "Field password: mengetik ditolak.", null)
        }
        val hint = (node.hintText?.toString() ?: "") + " " +
            (node.contentDescription?.toString() ?: "")
        if (SENSITIVE_HINT.containsMatchIn(hint)) {
            return Triple(false, "Field terindikasi password/PIN/OTP: ditolak.", null)
        }
        if (!node.isEditable) return Triple(false, "Field fokus tidak dapat diedit.", null)
        val existing = node.text?.toString().orEmpty()
        val args = Bundle().apply {
            putCharSequence(
                AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE,
                existing + text)
        }
        val ok = node.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, args)
        return Triple(ok, if (ok) "teks diketik (${text.length} karakter)" else "set text gagal", null)
    }

    private fun openApp(packageName: String): Triple<Boolean, String, JSONObject?> {
        if (packageName in FORBIDDEN_PACKAGES) {
            return Triple(false, "Membuka Setelan sistem dilarang.", null)
        }
        val intent = packageManager.getLaunchIntentForPackage(packageName)
            ?: return Triple(false, "Aplikasi $packageName tidak ditemukan/tidak bisa dibuka.", null)
        intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        startActivity(intent)
        return Triple(true, "membuka $packageName", null)
    }

    private fun global(actionId: Int, name: String): Triple<Boolean, String, JSONObject?> {
        val ok = performGlobalAction(actionId)
        return Triple(ok, name, null)
    }

    private fun screenshot(): Triple<Boolean, String, JSONObject?> {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.R) {
            return Triple(false,
                "Screenshot AccessibilityService butuh Android 11+; gunakan snapshot UI.", null)
        }
        val latch = CountDownLatch(1)
        var encoded: String? = null
        var error: String? = null
        takeScreenshot(Display.DEFAULT_DISPLAY, Executors.newSingleThreadExecutor(),
            object : TakeScreenshotCallback {
                override fun onSuccess(result: ScreenshotResult) {
                    try {
                        val hardware = Bitmap.wrapHardwareBuffer(
                            result.hardwareBuffer, result.colorSpace)
                        val bitmap = hardware?.copy(Bitmap.Config.ARGB_8888, false)
                        result.hardwareBuffer.close()
                        if (bitmap == null) {
                            error = "Bitmap screenshot kosong."
                        } else {
                            val scaled = if (bitmap.width > 720) {
                                Bitmap.createScaledBitmap(
                                    bitmap, 720,
                                    (bitmap.height * 720f / bitmap.width).toInt(), true)
                            } else bitmap
                            val out = ByteArrayOutputStream()
                            scaled.compress(Bitmap.CompressFormat.JPEG, 60, out)
                            encoded = Base64.encodeToString(out.toByteArray(), Base64.NO_WRAP)
                        }
                    } catch (e: Exception) {
                        error = "Screenshot gagal: ${e.javaClass.simpleName}"
                    } finally {
                        latch.countDown()
                    }
                }

                override fun onFailure(errorCode: Int) {
                    error = "Screenshot ditolak sistem (kode $errorCode)."
                    latch.countDown()
                }
            })
        latch.await(5, TimeUnit.SECONDS)
        val image = encoded ?: return Triple(false, error ?: "Screenshot timeout.", null)
        return Triple(true, "screenshot", JSONObject().apply {
            put("screenshot_jpeg_base64", image)
        })
    }

    companion object {
        @Volatile
        var instance: AazDeviceControlService? = null
            private set

        @Volatile
        var lastPackage: String? = null
            private set

        val isEnabled: Boolean get() = instance != null

        val CAPABILITIES = listOf(
            "snapshot", "tap", "swipe", "scroll", "type_text",
            "open_app", "back", "home", "recents", "screenshot")

        private const val MAX_NODES = 300
        private const val MAX_DEPTH = 30
        private const val MAX_TEXT = 200
        private const val TAP_MS = 80
        private val SENSITIVE_HINT = Regex(
            "(?i)password|kata\\s*sandi|\\bpin\\b|\\botp\\b|kode\\s*(verifikasi|otp)")
        private val FORBIDDEN_PACKAGES = setOf(
            "com.android.settings",
            "com.android.permissioncontroller",
            "com.google.android.permissioncontroller",
            "com.android.packageinstaller",
            "com.google.android.packageinstaller")
    }
}
