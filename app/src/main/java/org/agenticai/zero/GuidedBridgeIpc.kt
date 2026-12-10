package org.agenticai.zero

import android.Manifest
import android.content.Context
import android.content.pm.PackageManager
import android.os.Build
import android.os.Environment
import androidx.core.content.ContextCompat
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import org.json.JSONArray
import org.json.JSONObject

object GuidedBridgeConstants {
    const val PACKAGE_ID: String = "org.agenticai.zero"
    const val SHARED_DIR_PATH: String = "/storage/emulated/0/guided_bridge"
    const val FILE_INBOX_PROMPT: String = "inbox_prompt.txt"
    const val FILE_STATUS_JSON: String = "status.json"
    const val FILE_EVENTS_JSONL: String = "events.jsonl"
    const val FILE_RESPONSE_MD: String = "response.md"
    const val FILE_CANCEL_FLAG: String = "cancel.flag"
    const val FILE_LATEST_ANSWER: String = "latest_answer.txt"
    const val FILE_STATE_JSON: String = "state.json"
    const val FILE_SESSION_LOG: String = "session_log.md"
    const val ACTIVE_POLL_INTERVAL_MS: Long = 350L
    const val IDLE_POLL_INTERVAL_MS: Long = 3_000L
    const val UI_TICK_INTERVAL_MS: Long = 100L
    const val MAX_TEXT_PREVIEW_CHARS: Int = 24_000
}

object GuidedBridgePermissionHelper {
    fun hasStorageAccessPermission(context: Context): Boolean {
        return if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            Environment.isExternalStorageManager()
        } else {
            val readGranted = ContextCompat.checkSelfPermission(
                context,
                Manifest.permission.READ_EXTERNAL_STORAGE
            ) == PackageManager.PERMISSION_GRANTED
            val writeGranted = ContextCompat.checkSelfPermission(
                context,
                Manifest.permission.WRITE_EXTERNAL_STORAGE
            ) == PackageManager.PERMISSION_GRANTED
            readGranted && writeGranted
        }
    }
}

sealed class BridgeIpcEvent {
    data class Log(
        val timeLabel: String,
        val agent: String,
        val message: String,
        val isError: Boolean
    ) : BridgeIpcEvent()

    data class AgentStatusUpdate(
        val agentName: String,
        val status: AgentStatus,
        val elapsedMs: Long
    ) : BridgeIpcEvent()

    data class StepChip(
        val stepIndex: Int,
        val agentName: String,
        val task: String,
        val output: String,
        val durationMs: Long
    ) : BridgeIpcEvent()

    data class ResultFinal(val text: String) : BridgeIpcEvent()
    data class Done(val totalMs: Long) : BridgeIpcEvent()
    data class Aborted(val message: String, val totalMs: Long) : BridgeIpcEvent()
    data class Failed(val message: String, val totalMs: Long) : BridgeIpcEvent()
}

data class PromptSubmitResult(
    val success: Boolean,
    val message: String,
    val runId: String = "",
    val baselineEventsCount: Int = 0,
    val baselineResponseStamp: String = ""
)

data class BridgeSnapshot(
    val available: Boolean,
    val daemonStatus: BridgeDaemonStatus,
    val newEvents: List<BridgeIpcEvent>,
    val nextEventOffset: Int,
    val responseText: String,
    val responseSourceLabel: String,
    val responseStamp: String,
    val responseIsError: Boolean
)

object GuidedBridgeIpc {

    private val timeFmt = SimpleDateFormat("HH:mm:ss", Locale.US)

    fun formatCurrentTime(): String = timeFmt.format(Date())

    fun resolveBridgeDirectory(requestedPath: String): File {
        val primary = File(requestedPath)
        if (primary.exists() && primary.isDirectory) return primary
        if (requestedPath == GuidedBridgeConstants.SHARED_DIR_PATH) {
            val externalDir = runCatching {
                File(Environment.getExternalStorageDirectory(), "guided_bridge")
            }.getOrNull()
            if (externalDir != null && externalDir.exists() && externalDir.isDirectory) {
                return externalDir
            }
        }
        return primary
    }

    /**
     * Menulis berkas secara atomik: tulis ke `.tmp`, flush, lalu ganti nama (`renameTo`)
     * agar daemon Python tidak pernah membaca berkas yang setengah tertulis.
     */
    fun atomicWriteText(targetFile: File, content: String): Result<Unit> {
        return runCatching {
            val parent = targetFile.parentFile
                ?: throw IllegalStateException("Direktori induk tidak valid untuk ${targetFile.name}")
            if (!parent.exists() && !parent.mkdirs()) {
                throw IllegalStateException("Gagal membuat direktori ${parent.absolutePath}")
            }
            val tmpFile = File(parent, "${targetFile.name}.tmp")
            tmpFile.outputStream().use { out ->
                out.write(content.toByteArray(Charsets.UTF_8))
                out.flush()
                runCatching { out.fd.sync() }
            }
            if (!tmpFile.renameTo(targetFile)) {
                if (targetFile.exists()) {
                    targetFile.delete()
                }
                if (!tmpFile.renameTo(targetFile)) {
                    tmpFile.copyTo(targetFile, overwrite = true)
                    tmpFile.delete()
                }
            }
        }
    }

    fun buildInboxPayload(
        mode: StudioMode,
        goal: String,
        agents: List<AgentProfile>,
        runId: String
    ): String {
        val trimmedGoal = goal.trim()
        if (mode == StudioMode.ZERO) {
            return trimmedGoal + "\n"
        }
        val activeArray = JSONArray()
        agents.forEach { ag ->
            activeArray.put(
                JSONObject().apply {
                    put("id", ag.id)
                    put("name", ag.name)
                    put("role", ag.role)
                    put("active", ag.active)
                }
            )
        }
        return buildString {
            appendLine("# run_id: $runId")
            appendLine("# agents_json: $activeArray")
            append("/multi ")
            append(trimmedGoal)
            append('\n')
        }
    }

    fun writeInboxPromptAtomic(
        bridgeDirPath: String,
        mode: StudioMode,
        goal: String,
        agents: List<AgentProfile>,
        runId: String,
        hasPermission: Boolean
    ): PromptSubmitResult {
        val cleanGoal = goal.trim()
        if (cleanGoal.isEmpty()) {
            return PromptSubmitResult(
                success = false,
                message = "Masukkan tujuan terlebih dahulu sebelum menjalankan."
            )
        }
        if (!hasPermission) {
            return PromptSubmitResult(
                success = false,
                message = "Izin penyimpanan belum diberikan untuk menulis ke $bridgeDirPath."
            )
        }
        val dir = resolveBridgeDirectory(bridgeDirPath)
        val cancelFile = File(dir, GuidedBridgeConstants.FILE_CANCEL_FLAG)
        if (cancelFile.exists()) {
            runCatching { cancelFile.delete() }
        }

        val eventsFile = File(dir, GuidedBridgeConstants.FILE_EVENTS_JSONL)
        val baselineEvents = countFileLines(eventsFile)
        val responseFile = File(dir, GuidedBridgeConstants.FILE_RESPONSE_MD)
        val baselineStamp = fileStamp(responseFile)

        val payload = buildInboxPayload(mode = mode, goal = cleanGoal, agents = agents, runId = runId)
        val inboxFile = File(dir, GuidedBridgeConstants.FILE_INBOX_PROMPT)
        val writeRes = atomicWriteText(inboxFile, payload)
        if (writeRes.isFailure) {
            val detail = writeRes.exceptionOrNull()?.localizedMessage ?: "kesalahan I/O"
            return PromptSubmitResult(
                success = false,
                message = "Gagal menulis inbox_prompt.txt secara atomik: $detail"
            )
        }

        return PromptSubmitResult(
            success = true,
            message = "Perintah dikirim ke ${inboxFile.name}. Menunggu eksekusi bridge_daemon.py...",
            runId = runId,
            baselineEventsCount = baselineEvents,
            baselineResponseStamp = baselineStamp
        )
    }

    fun writeCancelFlagAtomic(bridgeDirPath: String, runId: String, hasPermission: Boolean) {
        if (!hasPermission) return
        val dir = resolveBridgeDirectory(bridgeDirPath)
        val flagFile = File(dir, GuidedBridgeConstants.FILE_CANCEL_FLAG)
        val body = JSONObject().apply {
            put("run_id", runId)
            put("reason", "Dihentikan oleh pengguna")
        }.toString() + "\n"
        atomicWriteText(flagFile, body)
    }

    fun readSnapshot(
        bridgeDirPath: String,
        hasPermission: Boolean,
        eventOffsetLines: Int
    ): BridgeSnapshot {
        if (!hasPermission) {
            return BridgeSnapshot(
                available = false,
                daemonStatus = BridgeDaemonStatus(status = "no_permission", step = "izin_diperlukan"),
                newEvents = emptyList(),
                nextEventOffset = eventOffsetLines,
                responseText = "",
                responseSourceLabel = "Izin penyimpanan belum diberikan",
                responseStamp = "",
                responseIsError = false
            )
        }

        val dir = resolveBridgeDirectory(bridgeDirPath)
        if (!dir.exists() || !dir.isDirectory) {
            return BridgeSnapshot(
                available = false,
                daemonStatus = BridgeDaemonStatus(status = "disconnected", step = "direktori_belum_ada"),
                newEvents = emptyList(),
                nextEventOffset = eventOffsetLines,
                responseText = "",
                responseSourceLabel = "Menunggu direktori bridge",
                responseStamp = "",
                responseIsError = false
            )
        }

        val statusFile = File(dir, GuidedBridgeConstants.FILE_STATUS_JSON)
        val eventsFile = File(dir, GuidedBridgeConstants.FILE_EVENTS_JSONL)
        val responseFile = File(dir, GuidedBridgeConstants.FILE_RESPONSE_MD)
        val latestAnswerFile = File(dir, GuidedBridgeConstants.FILE_LATEST_ANSWER)
        val stateFile = File(dir, GuidedBridgeConstants.FILE_STATE_JSON)
        val sessionLogFile = File(dir, GuidedBridgeConstants.FILE_SESSION_LOG)

        val daemonStatus = parseStatusJson(readTextSafe(statusFile))
        val (newEvents, nextOffset) = readIncrementalEvents(eventsFile, eventOffsetLines)
        val (respText, respSource, respStamp, respIsError) = resolveResponseOutput(
            responseFile = responseFile,
            latestAnswerFile = latestAnswerFile,
            stateFile = stateFile,
            sessionLogFile = sessionLogFile
        )

        return BridgeSnapshot(
            available = true,
            daemonStatus = daemonStatus,
            newEvents = newEvents,
            nextEventOffset = nextOffset,
            responseText = respText,
            responseSourceLabel = respSource,
            responseStamp = respStamp,
            responseIsError = respIsError
        )
    }

    private fun parseStatusJson(raw: String): BridgeDaemonStatus {
        if (raw.isBlank()) {
            return BridgeDaemonStatus(status = "idle", step = "menunggu", available = false)
        }
        return runCatching {
            val obj = JSONObject(raw)
            val proxyObj = obj.optJSONObject("proxy")
            BridgeDaemonStatus(
                status = obj.optString("status", "idle").trim().lowercase(Locale.ROOT),
                mode = obj.optString("mode", "").takeIf { it.isNotBlank() && it != "null" },
                step = obj.optString("step", "menunggu").trim(),
                ts = obj.optString("ts", ""),
                proxyHealthy = proxyObj?.optBoolean("healthy", false) ?: false,
                available = true
            )
        }.getOrElse {
            BridgeDaemonStatus(status = "idle", step = "status_tidak_valid", available = false)
        }
    }

    private fun readIncrementalEvents(eventsFile: File, offsetLines: Int): Pair<List<BridgeIpcEvent>, Int> {
        if (!eventsFile.exists() || !eventsFile.isFile || !eventsFile.canRead()) {
            return emptyList<BridgeIpcEvent>() to 0
        }
        val lines = runCatching {
            eventsFile.readLines(Charsets.UTF_8)
        }.getOrDefault(emptyList())

        val safeOffset = if (offsetLines < 0 || offsetLines > lines.size) 0 else offsetLines
        if (safeOffset >= lines.size) {
            return emptyList<BridgeIpcEvent>() to lines.size
        }

        val parsed = mutableListOf<BridgeIpcEvent>()
        for (i in safeOffset until lines.size) {
            val line = lines[i].trim()
            if (line.isEmpty()) continue
            parseSingleEventLine(line)?.let { parsed += it }
        }
        return parsed to lines.size
    }

    internal fun parseSingleEventLine(rawLine: String): BridgeIpcEvent? {
        val obj = runCatching { JSONObject(rawLine) }.getOrNull() ?: return null
        val type = obj.optString("event", "").trim()
        val detail = obj.optJSONObject("detail")
        val timeStr = extractClockLabel(obj.optString("ts", ""))

        return when (type) {
            "log" -> BridgeIpcEvent.Log(
                timeLabel = timeStr,
                agent = detail?.optString("agent", "sistem").orEmpty().ifBlank { "sistem" }.lowercase(Locale.ROOT),
                message = detail?.optString("message", "").orEmpty(),
                isError = detail?.optBoolean("is_error", false) ?: false
            )
            "agent_status" -> BridgeIpcEvent.AgentStatusUpdate(
                agentName = detail?.optString("agent", "").orEmpty(),
                status = AgentStatus.fromWire(detail?.optString("status", "siap")),
                elapsedMs = detail?.optLong("elapsed_ms", -1L) ?: -1L
            )
            "step_chip" -> BridgeIpcEvent.StepChip(
                stepIndex = detail?.optInt("step", 1) ?: 1,
                agentName = detail?.optString("agent", "Agen").orEmpty(),
                task = detail?.optString("task", "").orEmpty(),
                output = detail?.optString("output", "").orEmpty(),
                durationMs = detail?.optLong("duration_ms", 0L) ?: 0L
            )
            "result_final" -> BridgeIpcEvent.ResultFinal(
                text = detail?.optString("text", "").orEmpty()
            )
            "prompt_received" -> {
                val summary = detail?.optString("prompt_summary", "").orEmpty()
                val modeLabel = obj.optString("mode", "zero")
                BridgeIpcEvent.Log(
                    timeLabel = timeStr,
                    agent = "sistem",
                    message = "Prompt diterima ($modeLabel): $summary",
                    isError = false
                )
            }
            "zero_agent_started" -> BridgeIpcEvent.Log(
                timeLabel = timeStr,
                agent = "model",
                message = "Memproses tujuan secara langsung (Zero agent)...",
                isError = false
            )
            "multi_planner_started" -> BridgeIpcEvent.Log(
                timeLabel = timeStr,
                agent = "perencana",
                message = "Meminta rencana langkah (maksimal 5 langkah)...",
                isError = false
            )
            "planner_fallback_to_zero", "planner_fallback" -> BridgeIpcEvent.Log(
                timeLabel = timeStr,
                agent = "sistem",
                message = detail?.optString(
                    "message",
                    "Rencana JSON tidak valid atau kosong. Seluruh tugas dikirim ke agen aktif pertama."
                ).orEmpty(),
                isError = false
            )
            "multi_executor_step_started" -> {
                val agentName = detail?.optString("agent", "executor").orEmpty().lowercase(Locale.ROOT)
                val title = detail?.optString("title", "").orEmpty()
                BridgeIpcEvent.Log(
                    timeLabel = timeStr,
                    agent = agentName,
                    message = "Mulai langkah: $title",
                    isError = false
                )
            }
            "prompt_completed", "done" -> BridgeIpcEvent.Done(
                totalMs = ((detail?.optDouble("elapsed_sec", 0.0) ?: 0.0) * 1000.0).toLong()
                    .let { if (it > 0L) it else (detail?.optLong("total_ms", 0L) ?: 0L) }
            )
            "run_aborted", "aborted" -> BridgeIpcEvent.Aborted(
                message = detail?.optString("message", "Dihentikan oleh pengguna").orEmpty(),
                totalMs = detail?.optLong("total_ms", 0L) ?: 0L
            )
            "prompt_failed", "daemon_exception", "error" -> BridgeIpcEvent.Failed(
                message = StudioDefaults.translateErrorToIndonesian(
                    detail?.let { it.optString("error").ifBlank { it.optString("message") } }.orEmpty()
                ),
                totalMs = ((detail?.optDouble("elapsed_sec", 0.0) ?: 0.0) * 1000.0).toLong()
                    .let { if (it > 0L) it else (detail?.optLong("total_ms", 0L) ?: 0L) }
            )
            else -> null
        }
    }

    private fun extractClockLabel(isoTs: String): String {
        val tIndex = isoTs.indexOf('T')
        if (tIndex != -1 && isoTs.length >= tIndex + 9) {
            return isoTs.substring(tIndex + 1, tIndex + 9)
        }
        return formatCurrentTime()
    }

    private data class ResponseParts(
        val text: String,
        val sourceLabel: String,
        val stamp: String,
        val isError: Boolean
    )

    private fun resolveResponseOutput(
        responseFile: File,
        latestAnswerFile: File,
        stateFile: File,
        sessionLogFile: File
    ): ResponseParts {
        val respMd = readTextSafe(responseFile)
        if (respMd.isNotBlank()) {
            val (parsedText, isErr) = extractSectionFromResponseMd(respMd)
            return ResponseParts(
                text = parsedText,
                sourceLabel = GuidedBridgeConstants.FILE_RESPONSE_MD,
                stamp = fileStamp(responseFile),
                isError = isErr
            )
        }

        val latestAnswer = readTextSafe(latestAnswerFile)
        if (latestAnswer.isNotBlank()) {
            return ResponseParts(
                text = latestAnswer.trim(),
                sourceLabel = "${GuidedBridgeConstants.FILE_LATEST_ANSWER} (cadangan)",
                stamp = fileStamp(latestAnswerFile),
                isError = false
            )
        }

        val stateRaw = readTextSafe(stateFile)
        val logRaw = readTextSafe(sessionLogFile)
        if (stateRaw.isNotBlank() || logRaw.isNotBlank()) {
            val combined = buildString {
                if (stateRaw.isNotBlank()) {
                    appendLine(stateRaw.trim())
                }
                if (logRaw.isNotBlank()) {
                    if (isNotEmpty()) appendLine()
                    appendLine(logRaw.lines().takeLast(25).joinToString("\n"))
                }
            }.trim()
            val stamp = "${fileStamp(stateFile)}|${fileStamp(sessionLogFile)}"
            return ResponseParts(
                text = combined,
                sourceLabel = "state.json / session_log.md (cadangan)",
                stamp = stamp,
                isError = false
            )
        }

        return ResponseParts(
            text = "",
            sourceLabel = "response.md",
            stamp = "",
            isError = false
        )
    }

    internal fun extractSectionFromResponseMd(markdown: String): Pair<String, Boolean> {
        val errorMarker = "## Galat"
        val answerMarker = "## Jawaban"
        val errIdx = markdown.indexOf(errorMarker)
        if (errIdx != -1) {
            val body = markdown.substring(errIdx + errorMarker.length).trim()
            return StudioDefaults.translateErrorToIndonesian(body) to true
        }
        val ansIdx = markdown.indexOf(answerMarker)
        if (ansIdx != -1) {
            val body = markdown.substring(ansIdx + answerMarker.length).trim()
            return body to false
        }
        return markdown.trim() to false
    }

    private fun countFileLines(file: File): Int {
        if (!file.exists() || !file.isFile || !file.canRead()) return 0
        return runCatching { file.readLines(Charsets.UTF_8).size }.getOrDefault(0)
    }

    private fun fileStamp(file: File): String {
        return if (file.exists() && file.isFile) {
            "${file.lastModified()}:${file.length()}"
        } else {
            "0:0"
        }
    }

    private fun readTextSafe(file: File): String {
        if (!file.exists() || !file.isFile || !file.canRead()) return ""
        return runCatching {
            val text = file.readText(Charsets.UTF_8)
            if (text.length > GuidedBridgeConstants.MAX_TEXT_PREVIEW_CHARS) {
                text.take(GuidedBridgeConstants.MAX_TEXT_PREVIEW_CHARS) + "\n... (terpotong)"
            } else {
                text
            }
        }.getOrDefault("")
    }
}
