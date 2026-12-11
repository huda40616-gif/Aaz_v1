package org.agenticai.zero

import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Environment
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.FilterChip
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.net.HttpURLConnection
import java.net.SocketTimeoutException
import java.net.URL
import java.time.Instant
import java.time.LocalTime
import java.time.format.DateTimeFormatter

private const val LOCAL_FREELLMAPI_URL = "http://127.0.0.1:3001/v1/chat/completions"
private val LOCAL_FREELLMAPI_KEY: String
    get() = System.getenv("FREELLMAPI_API_KEY")?.trim().orEmpty()
private const val LOCAL_FREELLMAPI_MODEL = "nvidia/nemotron-3.5-lightning:free"

enum class BridgeEventType {
    PREPARE,
    PREVIEW_FAILED,
    CANCELLED,
    APPLY,
    APPLY_FAILED,
    UNKNOWN
}

data class BridgeSessionState(
    val step: Int = 0,
    val lastTask: String = "",
    val lastApprovalId: String = ""
)

data class BridgeLogEntry(
    val timestamp: String,
    val title: String,
    val step: Int?,
    val type: BridgeEventType,
    val approvalId: String? = null,
    val summary: String? = null,
    val diffPreview: String? = null
)

data class GuidedBridgeUiState(
    val isLoading: Boolean = false,
    val sessionState: BridgeSessionState = BridgeSessionState(),
    val entries: List<BridgeLogEntry> = emptyList(),
    val workLogs: List<String> = emptyList(),
    val resultOutput: String = "",
    val selectedFilter: BridgeEventType? = null,
    val statusMessage: String? = null,
    val errorMessage: String? = null,
    val clearCounter: Int = 0
)

interface BridgeActionExecutor {
    suspend fun readBridgeFiles(): Pair<String?, String>
    suspend fun triggerPrepare(task: String, targets: List<String>): Result<String>
    suspend fun triggerAutoApply(step: Int, approvalId: String): Result<String>
}

object SessionLogParser {
    private val headerRegex = Regex("""^## \[([^\]]+)\]\s+(.+)$""")
    private val stepRegex = Regex("""Step\s+(\d+)""", RegexOption.IGNORE_CASE)
    private val approvalRegex = Regex("""\*\*Approval ID:\*\*\s*`([^`]+)`""")
    private val summaryRegex = Regex("""\*\*Summary:\*\*\s*(.+)$""", RegexOption.MULTILINE)
    private val diffBlockRegex = Regex("""```diff\s*([\s\S]*?)```""")

    fun parseStateJson(jsonText: String?): BridgeSessionState {
        if (jsonText.isNullOrBlank()) return BridgeSessionState()
        return try {
            val obj = JSONObject(jsonText)
            BridgeSessionState(
                step = obj.optInt("step", 0),
                lastTask = obj.optString("last_task", ""),
                lastApprovalId = obj.optString("last_approval_id", "")
            )
        } catch (_: Exception) {
            BridgeSessionState()
        }
    }

    fun parseLogMarkdown(markdown: String): List<BridgeLogEntry> {
        if (markdown.isBlank()) return emptyList()
        val blocks = markdown.split(Regex("""\n---\s*\n"""))
        val parsed = mutableListOf<BridgeLogEntry>()

        for (block in blocks) {
            val lines = block.trim().lines()
            if (lines.isEmpty()) continue
            val match = headerRegex.matchEntire(lines.first().trim()) ?: continue
            val timestamp = match.groupValues[1].trim()
            val title = match.groupValues[2].trim()
            val body = lines.drop(1).joinToString("\n").trim()

            parsed += BridgeLogEntry(
                timestamp = timestamp,
                title = title,
                step = stepRegex.find(title)?.groupValues?.get(1)?.toIntOrNull(),
                type = detectEventType(title),
                approvalId = approvalRegex.find(body)?.groupValues?.get(1)?.trim(),
                summary = summaryRegex.find(body)?.groupValues?.get(1)?.trim(),
                diffPreview = diffBlockRegex.find(body)?.groupValues?.get(1)?.trim()
            )
        }
        return parsed.asReversed()
    }

    private fun detectEventType(title: String): BridgeEventType {
        val upper = title.uppercase()
        return when {
            "PREPARE" in upper -> BridgeEventType.PREPARE
            "PREVIEW FAILED" in upper -> BridgeEventType.PREVIEW_FAILED
            "CANCELLED" in upper -> BridgeEventType.CANCELLED
            "APPLY FAILED" in upper -> BridgeEventType.APPLY_FAILED
            "APPLY" in upper -> BridgeEventType.APPLY
            else -> BridgeEventType.UNKNOWN
        }
    }
}

class AutoApproveBridgeExecutor(
    private val context: Context,
    private val bridgeSubdirName: String = "guided_bridge"
) : BridgeActionExecutor {

    private fun bridgeDir(): File {
        val sharedRoot = Environment.getExternalStorageDirectory()
        return File(sharedRoot, bridgeSubdirName)
    }

    override suspend fun readBridgeFiles(): Pair<String?, String> = withContext(Dispatchers.IO) {
        val dir = bridgeDir()
        val stateFile = File(dir, "state.json")
        val logFile = File(dir, "session_log.md")
        val stateJson = if (stateFile.exists() && stateFile.canRead()) stateFile.readText(Charsets.UTF_8) else null
        val logMd = if (logFile.exists() && logFile.canRead()) logFile.readText(Charsets.UTF_8) else ""
        stateJson to logMd
    }

    override suspend fun triggerPrepare(
        task: String,
        targets: List<String>
    ): Result<String> = withContext(Dispatchers.IO) {
        runCatching {
            val cleanTask = task.trim()
            require(cleanTask.isNotEmpty()) { "Deskripsi tugas tidak boleh kosong." }
            val cleanTargets = targets.map { it.trim() }.filter { it.isNotEmpty() }.ifEmpty { listOf("contoh.txt") }

            val args = buildList {
                add("/data/data/com.termux/files/home/tmp/guided_bridge/bridge.py")
                add("prepare")
                add(cleanTask)
                addAll(cleanTargets)
            }.toTypedArray()

            dispatchTermuxCommand(
                args = args,
                fallbackMsg = "Termux dibuka untuk menjalankan prepare: \"$cleanTask\"",
                successMsg = "Prepare dikirim: \"$cleanTask\" (${cleanTargets.joinToString(", ")})"
            )
        }
    }

    override suspend fun triggerAutoApply(
        step: Int,
        approvalId: String
    ): Result<String> = withContext(Dispatchers.IO) {
        runCatching {
            val dir = bridgeDir()
            if (!dir.exists() && !dir.mkdirs()) {
                error("Direktori bridge tidak dapat diakses: ${dir.absolutePath}")
            }

            val payload = JSONObject().apply {
                put("step", step)
                put("approval_id", approvalId)
                put("decision", "APPROVED")
                put("auto_approved", true)
                put("decided_at", Instant.now().toString())
            }
            File(dir, "decision.json").writeText(payload.toString(2), Charsets.UTF_8)

            dispatchTermuxCommand(
                args = arrayOf(
                    "/data/data/com.termux/files/home/tmp/guided_bridge/bridge.py",
                    "apply",
                    "--yes"
                ),
                fallbackMsg = "Termux dibuka untuk menjalankan apply --yes",
                successMsg = "Auto-approved & dijalankan untuk approval_id=$approvalId"
            )
        }
    }

    private fun dispatchTermuxCommand(
        args: Array<String>,
        successMsg: String,
        fallbackMsg: String
    ): String {
        val runIntent = Intent("com.termux.RUN_COMMAND").apply {
            setClassName("com.termux", "com.termux.app.RunCommandService")
            putExtra("com.termux.RUN_COMMAND_PATH", "/data/data/com.termux/files/usr/bin/python")
            putExtra("com.termux.RUN_COMMAND_ARGUMENTS", args)
            putExtra("com.termux.RUN_COMMAND_WORKDIR", "/data/data/com.termux/files/home/agentic-ai-zero")
            putExtra("com.termux.RUN_COMMAND_BACKGROUND", true)
        }

        val resolved = context.packageManager.resolveService(runIntent, 0)
        return if (resolved != null) {
            context.startService(runIntent)
            successMsg
        } else {
            val launchIntent = context.packageManager.getLaunchIntentForPackage("com.termux")
                ?: Intent(Intent.ACTION_VIEW, Uri.parse("https://termux.dev"))
            launchIntent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            context.startActivity(launchIntent)
            fallbackMsg
        }
    }
}

data class DirectInferenceOutcome(
    val isRealResponse: Boolean,
    val resultText: String,
    val logNote: String,
    val errorDetail: String? = null
)

object LocalFreeLlmClient {

    fun isFirebaseActive(): Boolean = false

    suspend fun requestDirectInference(prompt: String): DirectInferenceOutcome = withContext(Dispatchers.IO) {
        val cleanPrompt = prompt.trim()
        if (cleanPrompt.isEmpty()) {
            return@withContext DirectInferenceOutcome(
                isRealResponse = false,
                resultText = buildSampleFallback(
                    prompt = cleanPrompt,
                    reason = "Pertanyaan atau tugas kosong."
                ),
                logNote = "Inferensi lokal dilewati: pertanyaan kosong.",
                errorDetail = "Pertanyaan atau tugas kosong."
            )
        }

        var connection: HttpURLConnection? = null
        try {
            val url = URL(LOCAL_FREELLMAPI_URL)
            connection = (url.openConnection() as HttpURLConnection).apply {
                requestMethod = "POST"
                connectTimeout = 10_000
                readTimeout = 30_000
                doOutput = true
                if (LOCAL_FREELLMAPI_KEY.isNotEmpty()) {
                    setRequestProperty("Authorization", "Bearer $LOCAL_FREELLMAPI_KEY")
                }
                setRequestProperty("Content-Type", "application/json")
            }

            val messageObj = JSONObject().apply {
                put("role", "user")
                put("content", cleanPrompt)
            }
            val bodyJson = JSONObject().apply {
                put("model", LOCAL_FREELLMAPI_MODEL)
                put("messages", JSONArray().put(messageObj))
            }

            connection.outputStream.use { out ->
                out.write(bodyJson.toString().toByteArray(Charsets.UTF_8))
                out.flush()
            }

            val statusCode = connection.responseCode
            val rawStream = if (statusCode in 200..299) {
                connection.inputStream
            } else {
                connection.errorStream
            }
            val responseBody = rawStream?.bufferedReader(Charsets.UTF_8)?.use { it.readText() }.orEmpty()

            if (statusCode != HttpURLConnection.HTTP_OK) {
                val reason = "Status HTTP $statusCode${extractErrorDetail(responseBody)}"
                return@withContext DirectInferenceOutcome(
                    isRealResponse = false,
                    resultText = buildSampleFallback(cleanPrompt, reason),
                    logNote = "Inferensi lokal gagal ($reason).",
                    errorDetail = reason
                )
            }

            val content = extractAssistantContent(responseBody)
            if (content.isBlank()) {
                val reason = "Balasan kosong dari model $LOCAL_FREELLMAPI_MODEL."
                return@withContext DirectInferenceOutcome(
                    isRealResponse = false,
                    resultText = buildSampleFallback(cleanPrompt, reason),
                    logNote = "Inferensi lokal gagal ($reason).",
                    errorDetail = reason
                )
            }

            DirectInferenceOutcome(
                isRealResponse = true,
                resultText = content.trim(),
                logNote = "Inferensi lokal berhasil via $LOCAL_FREELLMAPI_MODEL (HTTP 200)."
            )
        } catch (_: SocketTimeoutException) {
            val reason = "Waktu koneksi habis (timeout) ke $LOCAL_FREELLMAPI_URL."
            DirectInferenceOutcome(
                isRealResponse = false,
                resultText = buildSampleFallback(cleanPrompt, reason),
                logNote = "Inferensi lokal gagal ($reason).",
                errorDetail = reason
            )
        } catch (ex: Exception) {
            val detail = ex.localizedMessage?.takeIf { it.isNotBlank() } ?: ex.javaClass.simpleName
            val reason = "Gagal terhubung ke $LOCAL_FREELLMAPI_URL ($detail)."
            DirectInferenceOutcome(
                isRealResponse = false,
                resultText = buildSampleFallback(cleanPrompt, reason),
                logNote = "Inferensi lokal gagal ($reason).",
                errorDetail = reason
            )
        } finally {
            connection?.disconnect()
        }
    }

    private fun extractAssistantContent(rawJson: String): String {
        if (rawJson.isBlank()) return ""
        return try {
            val root = JSONObject(rawJson)
            val choices = root.optJSONArray("choices") ?: return ""
            if (choices.length() == 0) return ""
            val firstChoice = choices.optJSONObject(0) ?: return ""
            val message = firstChoice.optJSONObject("message")
            message?.optString("content", "")?.takeIf { it.isNotBlank() }
                ?: firstChoice.optString("text", "")
        } catch (_: Exception) {
            ""
        }
    }

    private fun extractErrorDetail(rawJson: String): String {
        if (rawJson.isBlank()) return ""
        return try {
            val root = JSONObject(rawJson)
            val errObj = root.optJSONObject("error")
            val msg = errObj?.optString("message", "")?.trim().orEmpty()
            if (msg.isNotEmpty()) ": $msg" else ""
        } catch (_: Exception) {
            ""
        }
    }

    private fun buildSampleFallback(prompt: String, reason: String): String {
        val taskSummary = if (prompt.isBlank()) "Tidak ada pertanyaan" else prompt
        return "[Respons Contoh - Inferensi Lokal Gagal]\n" +
            "Alasan kegagalan: $reason\n" +
            "Pertanyaan/Tugas: $taskSummary\n" +
            "Endpoint target: $LOCAL_FREELLMAPI_URL ($LOCAL_FREELLMAPI_MODEL)"
    }
}

class GuidedBridgeViewModel(
    private val executor: BridgeActionExecutor
) : ViewModel() {

    private val _uiState = MutableStateFlow(GuidedBridgeUiState())
    val uiState: StateFlow<GuidedBridgeUiState> = _uiState.asStateFlow()

    private val timeFormatter = DateTimeFormatter.ofPattern("HH:mm:ss")

    init {
        refresh()
    }

    private fun nowStamp(): String = LocalTime.now().format(timeFormatter)

    private fun appendWorkLog(line: String) {
        val entry = "[${nowStamp()}] $line"
        _uiState.update { current ->
            current.copy(workLogs = listOf(entry) + current.workLogs)
        }
    }

    fun refresh() {
        viewModelScope.launch {
            _uiState.update { it.copy(isLoading = true, errorMessage = null) }
            runCatching {
                val (stateJson, logMd) = executor.readBridgeFiles()
                val session = SessionLogParser.parseStateJson(stateJson)
                val entries = SessionLogParser.parseLogMarkdown(logMd)
                _uiState.update {
                    it.copy(
                        isLoading = false,
                        sessionState = session,
                        entries = entries
                    )
                }
            }.onFailure { err ->
                _uiState.update {
                    it.copy(isLoading = false, errorMessage = err.message ?: "Gagal memuat log bridge")
                }
            }
        }
    }

    fun selectFilter(filter: BridgeEventType?) {
        _uiState.update { it.copy(selectedFilter = filter) }
    }

    fun runPrepare(task: String, targetsCsv: String) {
        val cleanTask = task.trim()
        if (cleanTask.isEmpty()) return

        viewModelScope.launch {
            _uiState.update { it.copy(isLoading = true, errorMessage = null) }
            appendWorkLog("Memproses tugas: \"$cleanTask\"")

            if (!LocalFreeLlmClient.isFirebaseActive()) {
                val outcome = LocalFreeLlmClient.requestDirectInference(cleanTask)
                appendWorkLog(outcome.logNote)
                _uiState.update {
                    it.copy(
                        isLoading = false,
                        resultOutput = outcome.resultText,
                        errorMessage = outcome.errorDetail,
                        statusMessage = if (outcome.isRealResponse) {
                            "Jawaban model diterima dari $LOCAL_FREELLMAPI_MODEL."
                        } else {
                            "Menggunakan respons contoh: ${outcome.errorDetail.orEmpty()}"
                        }
                    )
                }
            }

            val targets = targetsCsv.split(",").map { it.trim() }.filter { it.isNotEmpty() }
            executor.triggerPrepare(cleanTask, targets).fold(
                onSuccess = { msg ->
                    appendWorkLog(msg)
                    _uiState.update { it.copy(isLoading = false, statusMessage = msg) }
                },
                onFailure = { err ->
                    val errMsg = err.message ?: "Gagal mengirim prepare"
                    appendWorkLog(errMsg)
                    _uiState.update {
                        it.copy(
                            isLoading = false,
                            statusMessage = it.statusMessage ?: errMsg
                        )
                    }
                }
            )
        }
    }

    fun runAutoApplyNow() {
        val session = _uiState.value.sessionState
        viewModelScope.launch {
            _uiState.update { it.copy(isLoading = true, errorMessage = null) }
            appendWorkLog("Menjalankan auto-apply untuk step #${session.step}.")
            executor.triggerAutoApply(session.step, session.lastApprovalId).fold(
                onSuccess = { msg ->
                    appendWorkLog(msg)
                    _uiState.update { it.copy(isLoading = false, statusMessage = msg) }
                    refresh()
                },
                onFailure = { err ->
                    val errMsg = err.message ?: "Gagal menjalankan apply --yes"
                    appendWorkLog(errMsg)
                    _uiState.update {
                        it.copy(isLoading = false, errorMessage = errMsg)
                    }
                }
            )
        }
    }

    fun clearAll() {
        _uiState.update { current ->
            current.copy(
                workLogs = emptyList(),
                resultOutput = "",
                statusMessage = null,
                errorMessage = null,
                clearCounter = current.clearCounter + 1
            )
        }
    }
}

@Composable
fun GuidedBridgeRoute(viewModel: GuidedBridgeViewModel) {
    val state by viewModel.uiState.collectAsState()
    GuidedBridgeScreen(
        state = state,
        onRefresh = viewModel::refresh,
        onFilterChange = viewModel::selectFilter,
        onPrepareSubmit = viewModel::runPrepare,
        onAutoApplyNow = viewModel::runAutoApplyNow,
        onClearAll = viewModel::clearAll
    )
}

@Composable
fun GuidedBridgeScreen(
    state: GuidedBridgeUiState,
    onRefresh: () -> Unit,
    onFilterChange: (BridgeEventType?) -> Unit,
    onPrepareSubmit: (String, String) -> Unit,
    onAutoApplyNow: () -> Unit,
    onClearAll: () -> Unit
) {
    var taskInput by remember(state.clearCounter) { mutableStateOf("") }
    var targetsInput by remember { mutableStateOf("contoh.txt") }

    val visibleEntries = state.selectedFilter?.let { filter ->
        state.entries.filter { it.type == filter }
    } ?: state.entries

    Scaffold { innerPadding ->
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(innerPadding)
        ) {
            if (state.isLoading) {
                LinearProgressIndicator(modifier = Modifier.fillMaxWidth())
            }

            LazyColumn(
                modifier = Modifier.fillMaxSize(),
                contentPadding = PaddingValues(16.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp)
            ) {
                item {
                    Card(modifier = Modifier.fillMaxWidth()) {
                        Column(modifier = Modifier.padding(14.dp)) {
                            Row(
                                modifier = Modifier.fillMaxWidth(),
                                horizontalArrangement = Arrangement.SpaceBetween
                            ) {
                                Text(
                                    text = "AAZ Bridge • Step #${state.sessionState.step}",
                                    style = MaterialTheme.typography.titleMedium,
                                    fontWeight = FontWeight.Bold
                                )
                                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                    OutlinedButton(onClick = {
                                        taskInput = ""
                                        onClearAll()
                                    }) {
                                        Text("Bersihkan")
                                    }
                                    OutlinedButton(onClick = onRefresh) {
                                        Text("Refresh")
                                    }
                                }
                            }
                            Spacer(modifier = Modifier.height(6.dp))
                            Text("Kebijakan: Owner Selalu Setuju (AUTO-APPROVE)", style = MaterialTheme.typography.bodySmall)
                            Text("Tugas terakhir: ${state.sessionState.lastTask.ifBlank { "-" }}", style = MaterialTheme.typography.bodyMedium)
                            Text(
                                text = "Approval ID: ${state.sessionState.lastApprovalId.ifBlank { "-" }}",
                                style = MaterialTheme.typography.bodySmall,
                                fontFamily = FontFamily.Monospace
                            )
                            Spacer(modifier = Modifier.height(8.dp))
                            Button(
                                onClick = onAutoApplyNow,
                                enabled = !state.isLoading,
                                modifier = Modifier.fillMaxWidth()
                            ) {
                                Text("Jalankan Auto-Apply (--yes)")
                            }
                        }
                    }
                }

                item {
                    Card(
                        colors = CardDefaults.cardColors(
                            containerColor = MaterialTheme.colorScheme.secondaryContainer
                        ),
                        modifier = Modifier.fillMaxWidth()
                    ) {
                        Column(modifier = Modifier.padding(14.dp)) {
                            Text(
                                text = "Pertanyaan / Tugas Baru",
                                style = MaterialTheme.typography.titleSmall,
                                fontWeight = FontWeight.Bold
                            )
                            Spacer(modifier = Modifier.height(8.dp))
                            OutlinedTextField(
                                value = taskInput,
                                onValueChange = { taskInput = it },
                                label = { Text("Pertanyaan atau deskripsi tugas") },
                                modifier = Modifier.fillMaxWidth()
                            )
                            Spacer(modifier = Modifier.height(8.dp))
                            OutlinedTextField(
                                value = targetsInput,
                                onValueChange = { targetsInput = it },
                                label = { Text("Target berkas (pisah koma, relatif workspace/)") },
                                modifier = Modifier.fillMaxWidth()
                            )
                            Spacer(modifier = Modifier.height(10.dp))
                            Button(
                                onClick = {
                                    val submitted = taskInput
                                    taskInput = ""
                                    onPrepareSubmit(submitted, targetsInput)
                                },
                                enabled = !state.isLoading && taskInput.isNotBlank(),
                                modifier = Modifier.fillMaxWidth()
                            ) {
                                Text("Kirim & Prepare Otomatis")
                            }
                        }
                    }
                }

                item {
                    Card(modifier = Modifier.fillMaxWidth()) {
                        Column(modifier = Modifier.padding(14.dp)) {
                            Text(
                                text = "Hasil",
                                style = MaterialTheme.typography.titleSmall,
                                fontWeight = FontWeight.Bold
                            )
                            Spacer(modifier = Modifier.height(6.dp))
                            Text(
                                text = state.resultOutput.ifBlank { "Belum ada hasil." },
                                style = MaterialTheme.typography.bodyMedium
                            )
                        }
                    }
                }

                item {
                    Card(modifier = Modifier.fillMaxWidth()) {
                        Column(modifier = Modifier.padding(14.dp)) {
                            Text(
                                text = "Log kerja",
                                style = MaterialTheme.typography.titleSmall,
                                fontWeight = FontWeight.Bold
                            )
                            Spacer(modifier = Modifier.height(6.dp))
                            if (state.workLogs.isEmpty()) {
                                Text(
                                    text = "Belum ada log kerja.",
                                    style = MaterialTheme.typography.bodySmall
                                )
                            } else {
                                state.workLogs.forEach { logLine ->
                                    Text(
                                        text = logLine,
                                        style = MaterialTheme.typography.bodySmall,
                                        fontFamily = FontFamily.Monospace,
                                        modifier = Modifier.padding(vertical = 2.dp)
                                    )
                                }
                            }
                        }
                    }
                }

                state.statusMessage?.let { msg ->
                    item {
                        Card(modifier = Modifier.fillMaxWidth()) {
                            Text(text = msg, modifier = Modifier.padding(12.dp), style = MaterialTheme.typography.bodySmall)
                        }
                    }
                }

                state.errorMessage?.let { err ->
                    item {
                        Card(
                            colors = CardDefaults.cardColors(
                                containerColor = MaterialTheme.colorScheme.errorContainer
                            ),
                            modifier = Modifier.fillMaxWidth()
                        ) {
                            Text(
                                text = err,
                                color = MaterialTheme.colorScheme.onErrorContainer,
                                modifier = Modifier.padding(12.dp),
                                style = MaterialTheme.typography.bodyMedium
                            )
                        }
                    }
                }

                item {
                    val filters = listOf(
                        "Semua" to null,
                        "Prepare" to BridgeEventType.PREPARE,
                        "Apply" to BridgeEventType.APPLY,
                        "Cancelled" to BridgeEventType.CANCELLED,
                        "Failed" to BridgeEventType.APPLY_FAILED
                    )
                    LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        items(filters) { (label, type) ->
                            FilterChip(
                                selected = state.selectedFilter == type,
                                onClick = { onFilterChange(type) },
                                label = { Text(label) }
                            )
                        }
                    }
                }

                items(visibleEntries, key = { "${it.timestamp}-${it.title}" }) { entry ->
                    Card(modifier = Modifier.fillMaxWidth()) {
                        Column(modifier = Modifier.padding(12.dp)) {
                            Text(
                                text = "[${entry.timestamp}] ${entry.title}",
                                style = MaterialTheme.typography.titleSmall,
                                fontWeight = FontWeight.SemiBold
                            )
                            entry.summary?.let {
                                Spacer(modifier = Modifier.height(4.dp))
                                Text(text = it, style = MaterialTheme.typography.bodySmall)
                            }
                            entry.diffPreview?.let { diff ->
                                Spacer(modifier = Modifier.height(8.dp))
                                Surface(
                                    tonalElevation = 1.dp,
                                    shape = MaterialTheme.shapes.small,
                                    modifier = Modifier.fillMaxWidth()
                                ) {
                                    Text(
                                        text = diff,
                                        style = MaterialTheme.typography.bodySmall,
                                        fontFamily = FontFamily.Monospace,
                                        modifier = Modifier.padding(8.dp)
                                    )
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}
