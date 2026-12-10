package org.agenticai.zero

import android.Manifest
import android.content.Context
import android.content.pm.PackageManager
import android.os.Build
import android.os.Environment
import androidx.compose.animation.Crossfade
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.Send
import androidx.compose.material.icons.filled.AccountTree
import androidx.compose.material.icons.filled.Autorenew
import androidx.compose.material.icons.filled.CheckCircle
import androidx.compose.material.icons.filled.ClearAll
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.Code
import androidx.compose.material.icons.filled.ContentCopy
import androidx.compose.material.icons.filled.EditNote
import androidx.compose.material.icons.filled.Folder
import androidx.compose.material.icons.filled.FolderOff
import androidx.compose.material.icons.filled.Forum
import androidx.compose.material.icons.filled.Layers
import androidx.compose.material.icons.filled.Lock
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.filled.Security
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material.icons.filled.Terminal
import androidx.compose.material.icons.filled.Visibility
import androidx.compose.material.icons.filled.Warning
import androidx.compose.material.icons.outlined.Description
import androidx.compose.material.icons.outlined.Hub
import androidx.compose.material.icons.outlined.Key
import androidx.compose.material.icons.outlined.Schedule
import androidx.compose.material.icons.outlined.Tune
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.minimumInteractiveComponentSize
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.core.content.ContextCompat
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.ViewModel
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.repeatOnLifecycle
import androidx.lifecycle.viewModelScope
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.agenticai.zero.ui.theme.JetBrainsMonoFontFamily
import org.json.JSONArray
import org.json.JSONObject

object GuidedBridgeConstants {
    const val PACKAGE_ID: String = "org.agenticai.zero"
    const val SHARED_DIR_PATH: String = "/storage/emulated/0/guided_bridge"
    const val ANDROID_SRC_DIR_NAME: String = "android_src"
    const val DEFAULT_IPC_CHANNEL: String = "aaz.runtime.snapshot.v1"
    const val DEFAULT_UID_PIN: Int = -1
    const val FILE_INBOX_PROMPT: String = "inbox_prompt.txt"
    const val FILE_RESPONSE_MD: String = "response.md"
    const val FILE_LATEST_ANSWER: String = "latest_answer.txt"
    const val FILE_STATE_JSON: String = "state.json"
    const val FILE_SESSION_LOG: String = "session_log.md"
    const val FILE_LATEST_PATCH: String = "latest_patch.diff"
    const val FILE_PROMPT_CLAUDE: String = "prompt_for_claude.txt"
    const val FILE_DECISION_JSON: String = "decision.json"
    const val MAX_TEXT_PREVIEW_CHARS: Int = 12_000
    const val MAX_ANDROID_SRC_FILES: Int = 60
    const val AUTO_REFRESH_INTERVAL_MS: Long = 3_000L
    const val WAITING_EXECUTION_STATUS: String = "Menunggu eksekusi jembatan AAZ..."
}

enum class DataSourceStatus {
    LIVE,
    MOCK,
    DISCONNECTED
}

enum class ArtifactTab(val label: String, val fileName: String) {
    RESPONSE("Jawaban", GuidedBridgeConstants.FILE_RESPONSE_MD),
    SESSION_LOG("Log", GuidedBridgeConstants.FILE_SESSION_LOG),
    LATEST_PATCH("Diff", GuidedBridgeConstants.FILE_LATEST_PATCH),
    PROMPT_FOR_CLAUDE("Prompt", GuidedBridgeConstants.FILE_PROMPT_CLAUDE),
    STATE_JSON("State", GuidedBridgeConstants.FILE_STATE_JSON),
    ANDROID_SRC("android_src/", GuidedBridgeConstants.ANDROID_SRC_DIR_NAME)
}

data class IpcRuntimeConfig(
    val channelName: String = GuidedBridgeConstants.DEFAULT_IPC_CHANNEL,
    val uidPin: Int = GuidedBridgeConstants.DEFAULT_UID_PIN
) {
    val isUidPinEnabled: Boolean get() = uidPin >= 0
}

data class ArtifactFileStatus(
    val fileName: String,
    val exists: Boolean,
    val sizeBytes: Long,
    val lastModifiedLabel: String
)

data class ToolLayerDescriptor(
    val id: String,
    val title: String,
    val roleLabel: String,
    val entryPoints: List<String>,
    val statusBadge: String,
    val description: String
)

data class AndroidSrcFileEntry(
    val relativePath: String,
    val sizeBytes: Long,
    val lastModifiedLabel: String,
    val contentPreview: String
)

data class PromptSaveResult(
    val success: Boolean,
    val message: String,
    val writtenFiles: List<String> = emptyList(),
    val savedAtEpochMs: Long = 0L
)

data class GuidedBridgeState(
    val packageName: String = GuidedBridgeConstants.PACKAGE_ID,
    val isReadOnlyTelemetry: Boolean = true,
    val dataSourceStatus: DataSourceStatus = DataSourceStatus.DISCONNECTED,
    val hasStoragePermission: Boolean = false,
    val showMockPreview: Boolean = false,
    val isRefreshing: Boolean = false,
    val isSavingPrompt: Boolean = false,
    val isWaitingBridgeExecution: Boolean = false,
    val autoRefreshEnabled: Boolean = true,
    val lastSubmittedInboxEpochMs: Long = 0L,
    val responseSignature: String = "",
    val baselineResponseSignatureAtSubmit: String = "",
    val bridgeDirectoryPath: String = GuidedBridgeConstants.SHARED_DIR_PATH,
    val promptInput: String = "",
    val targetInput: String = "",
    val syncPromptForClaude: Boolean = true,
    val copyAsBridgeCommand: Boolean = false,
    val promptActionFeedback: String? = null,
    val promptActionIsError: Boolean = false,
    val responseText: String = "",
    val responseSourceFile: String = "Belum ada jawaban",
    val responseLastUpdated: String = "—",
    val isResponseViewCleared: Boolean = false,
    val responseActionFeedback: String? = null,
    val lastStep: String = "Awaiting state.json",
    val approvalId: String = "NONE",
    val taskSummary: String = "No active bridge.py task detected yet.",
    val decisionStatus: String = "UNAVAILABLE",
    val targetFiles: List<String> = emptyList(),
    val executedToolScripts: List<String> = listOf(
        "bridge.py (prepare / apply --yes / status)",
        "scripts/build_android_termux.sh",
        "android-app/"
    ),
    val updatedAt: String = "—",
    val lastRefreshedAt: String = "—",
    val ipcConfig: IpcRuntimeConfig = IpcRuntimeConfig(),
    val toolLayers: List<ToolLayerDescriptor> = emptyList(),
    val artifacts: List<ArtifactFileStatus> = emptyList(),
    val androidSrcFiles: List<AndroidSrcFileEntry> = emptyList(),
    val sessionLogExcerpt: String = "",
    val latestPatchDiffExcerpt: String = "",
    val promptForClaudeExcerpt: String = "",
    val rawStateJson: String = "",
    val statusDetail: String = "Checking storage access and shared bridge directory..."
)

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

    fun hasStorageReadPermission(context: Context): Boolean = hasStorageAccessPermission(context)
}

object GuidedBridgeStorageReader {

    private val trackedArtifactNames = listOf(
        GuidedBridgeConstants.FILE_INBOX_PROMPT,
        GuidedBridgeConstants.FILE_RESPONSE_MD,
        GuidedBridgeConstants.FILE_LATEST_ANSWER,
        GuidedBridgeConstants.FILE_STATE_JSON,
        GuidedBridgeConstants.FILE_SESSION_LOG,
        GuidedBridgeConstants.FILE_LATEST_PATCH,
        GuidedBridgeConstants.FILE_PROMPT_CLAUDE,
        GuidedBridgeConstants.FILE_DECISION_JSON
    )

    fun buildInboxPromptPayload(promptText: String, targetText: String = ""): String {
        val trimmedPrompt = promptText.trim()
        if (trimmedPrompt.isEmpty()) return ""
        val cleanTarget = targetText.trim()
            .removePrefix("target:")
            .removePrefix("TARGET:")
            .trim()
        if (cleanTarget.isEmpty()) return trimmedPrompt
        val alreadyHasTargetLine = trimmedPrompt.lines().any {
            it.trim().startsWith("target:", ignoreCase = true)
        }
        return if (alreadyHasTargetLine) {
            trimmedPrompt
        } else {
            "$trimmedPrompt\ntarget: $cleanTarget"
        }
    }

    fun savePromptToBridge(
        promptText: String,
        targetText: String = "",
        hasPermission: Boolean,
        alsoUpdatePromptForClaude: Boolean,
        bridgeDirPath: String = GuidedBridgeConstants.SHARED_DIR_PATH
    ): PromptSaveResult {
        val payload = buildInboxPromptPayload(promptText, targetText)
        if (payload.isEmpty()) {
            return PromptSaveResult(
                success = false,
                message = "Prompt masih kosong. Tulis perintah atau pertanyaan terlebih dahulu."
            )
        }
        if (!hasPermission) {
            return PromptSaveResult(
                success = false,
                message = "Izin penyimpanan belum diberikan. Buka pengaturan izin terlebih dahulu."
            )
        }

        val targetDir = resolveBridgeDirectory(bridgeDirPath)
        val dirReady = runCatching {
            if (!targetDir.exists()) targetDir.mkdirs() else targetDir.isDirectory
        }.getOrDefault(false)

        if (!dirReady || !targetDir.exists() || !targetDir.isDirectory) {
            return PromptSaveResult(
                success = false,
                message = "Gagal mengakses atau membuat direktori ${targetDir.absolutePath}."
            )
        }

        val writtenFiles = mutableListOf<String>()
        val inboxFile = File(targetDir, GuidedBridgeConstants.FILE_INBOX_PROMPT)
        val writeInboxResult = runCatching {
            inboxFile.writeText(payload + "\n", Charsets.UTF_8)
        }
        if (writeInboxResult.isFailure) {
            val reason = writeInboxResult.exceptionOrNull()?.localizedMessage ?: "I/O error"
            return PromptSaveResult(
                success = false,
                message = "Gagal menyimpan ${GuidedBridgeConstants.FILE_INBOX_PROMPT}: $reason"
            )
        }
        writtenFiles.add(inboxFile.name)

        var claudeWarning = ""
        if (alsoUpdatePromptForClaude) {
            val claudeFile = File(targetDir, GuidedBridgeConstants.FILE_PROMPT_CLAUDE)
            val claudeResult = runCatching {
                claudeFile.writeText(payload + "\n", Charsets.UTF_8)
            }
            if (claudeResult.isSuccess) {
                writtenFiles.add(claudeFile.name)
            } else {
                claudeWarning = " (catatan: gagal memperbarui ${claudeFile.name})"
            }
        }

        val savedEpochMs = System.currentTimeMillis()
        val savedTime = formatTimestamp(savedEpochMs)
        return PromptSaveResult(
            success = true,
            message = "${GuidedBridgeConstants.WAITING_EXECUTION_STATUS} (${writtenFiles.joinToString(" & ")} • ${payload.toByteArray().size} B • $savedTime$claudeWarning)",
            writtenFiles = writtenFiles,
            savedAtEpochMs = savedEpochMs
        )
    }

    fun formatBridgePrepareCommand(promptText: String, targetText: String = ""): String {
        val singleLine = promptText.trim().replace("\r\n", " ").replace("\n", " ")
        val escaped = singleLine.replace("\"", "\\\"")
        val cleanTarget = targetText.trim()
            .removePrefix("target:")
            .removePrefix("TARGET:")
            .trim()
            .ifEmpty { "workspace/contoh.txt" }
        return "python3 bridge.py prepare \"$escaped\" $cleanTarget"
    }

    fun loadSnapshot(
        hasPermission: Boolean,
        preferMockFallback: Boolean,
        bridgeDirPath: String = GuidedBridgeConstants.SHARED_DIR_PATH
    ): GuidedBridgeState {
        val nowLabel = formatTimestamp(System.currentTimeMillis())

        if (!hasPermission) {
            return if (preferMockFallback) {
                buildMockState(
                    hasPermission = false,
                    lastRefreshedAt = nowLabel,
                    detail = "MOCK FALLBACK ACTIVE: Izin penyimpanan belum diberikan. Aktifkan izin untuk membaca/menulis $bridgeDirPath."
                )
            } else {
                buildDisconnectedState(
                    hasPermission = false,
                    bridgeDirPath = bridgeDirPath,
                    lastRefreshedAt = nowLabel,
                    detail = "Izin penyimpanan diperlukan untuk menulis inbox_prompt.txt serta membaca response.md & state.json di $bridgeDirPath."
                )
            }
        }

        val bridgeDir = resolveBridgeDirectory(bridgeDirPath)
        val resolvedDirPath = bridgeDir.absolutePath
        if (!bridgeDir.exists() || !bridgeDir.isDirectory) {
            return if (preferMockFallback) {
                buildMockState(
                    hasPermission = true,
                    lastRefreshedAt = nowLabel,
                    detail = "MOCK FALLBACK ACTIVE: Direktori $resolvedDirPath belum ditemukan. Simpan prompt pertama atau jalankan bridge.py di Termux."
                )
            } else {
                buildDisconnectedState(
                    hasPermission = true,
                    bridgeDirPath = resolvedDirPath,
                    lastRefreshedAt = nowLabel,
                    detail = "Direktori $resolvedDirPath belum ditemukan. Jalankan bridge.py di Termux atau ketuk Simpan Prompt untuk membuatnya."
                )
            }
        }

        val artifactStatuses = trackedArtifactNames.map { fileName ->
            val file = File(bridgeDir, fileName)
            val exists = file.exists() && file.isFile
            ArtifactFileStatus(
                fileName = fileName,
                exists = exists,
                sizeBytes = if (exists) file.length() else 0L,
                lastModifiedLabel = if (exists) formatTimestamp(file.lastModified()) else "Missing"
            )
        }

        val androidSrcDir = File(bridgeDir, GuidedBridgeConstants.ANDROID_SRC_DIR_NAME)
        val androidSrcEntries = scanAndroidSrcFiles(androidSrcDir)

        val responseFile = File(bridgeDir, GuidedBridgeConstants.FILE_RESPONSE_MD)
        val latestAnswerFile = File(bridgeDir, GuidedBridgeConstants.FILE_LATEST_ANSWER)
        val stateFile = File(bridgeDir, GuidedBridgeConstants.FILE_STATE_JSON)
        val logFile = File(bridgeDir, GuidedBridgeConstants.FILE_SESSION_LOG)
        val diffFile = File(bridgeDir, GuidedBridgeConstants.FILE_LATEST_PATCH)
        val promptFile = File(bridgeDir, GuidedBridgeConstants.FILE_PROMPT_CLAUDE)
        val decisionFile = File(bridgeDir, GuidedBridgeConstants.FILE_DECISION_JSON)

        val responseMdText = readTextBounded(responseFile, tailLines = null)
        val latestAnswerText = readTextBounded(latestAnswerFile, tailLines = null)
        val rawState = readTextBounded(stateFile, tailLines = null)
        val logExcerpt = readTextBounded(logFile, tailLines = 120)
        val diffExcerpt = readTextBounded(diffFile, tailLines = null)
        val promptExcerpt = readTextBounded(promptFile, tailLines = null)
        val rawDecision = readTextBounded(decisionFile, tailLines = null)

        val outputSignature = buildOutputSignature(
            responseFile = responseFile,
            latestAnswerFile = latestAnswerFile,
            stateFile = stateFile,
            logFile = logFile
        )

        val resolvedResponse = resolveResponseContent(
            responseFile = responseFile,
            responseMdText = responseMdText,
            latestAnswerFile = latestAnswerFile,
            latestAnswerText = latestAnswerText,
            stateFile = stateFile,
            rawStateText = rawState,
            logFile = logFile,
            logExcerpt = logExcerpt
        )

        if (!stateFile.exists() || rawState.isBlank()) {
            return if (preferMockFallback) {
                buildMockState(
                    hasPermission = true,
                    lastRefreshedAt = nowLabel,
                    detail = "MOCK FALLBACK ACTIVE: state.json belum ada atau masih kosong di $resolvedDirPath."
                )
            } else {
                val hasAnyResponse = resolvedResponse.text.isNotBlank()
                val status = if (hasAnyResponse) DataSourceStatus.LIVE else DataSourceStatus.DISCONNECTED
                val layers = buildToolLayers(
                    dataSourceStatus = status,
                    lastStep = if (hasAnyResponse) "Response Ready" else "Waiting for state.json",
                    approvalId = "PENDING",
                    targetFiles = extractTargetsFromDiff(diffExcerpt),
                    executedScripts = defaultToolScripts(),
                    androidSrcCount = androidSrcEntries.size,
                    ipcConfig = IpcRuntimeConfig()
                )
                GuidedBridgeState(
                    packageName = GuidedBridgeConstants.PACKAGE_ID,
                    isReadOnlyTelemetry = true,
                    dataSourceStatus = status,
                    hasStoragePermission = true,
                    showMockPreview = false,
                    responseSignature = outputSignature,
                    bridgeDirectoryPath = resolvedDirPath,
                    responseText = resolvedResponse.text,
                    responseSourceFile = resolvedResponse.sourceLabel,
                    responseLastUpdated = resolvedResponse.updatedLabel,
                    lastStep = "Waiting for state.json",
                    approvalId = "PENDING",
                    taskSummary = "Direktori bersama tersedia, menunggu bridge.py menulis state.json.",
                    decisionStatus = parseDecisionFallback(rawDecision) ?: "NOT_READY",
                    targetFiles = extractTargetsFromDiff(diffExcerpt),
                    executedToolScripts = defaultToolScripts(),
                    updatedAt = "—",
                    lastRefreshedAt = nowLabel,
                    ipcConfig = IpcRuntimeConfig(),
                    toolLayers = layers,
                    artifacts = artifactStatuses,
                    androidSrcFiles = androidSrcEntries,
                    sessionLogExcerpt = logExcerpt.ifBlank { "No session_log.md entries available yet." },
                    latestPatchDiffExcerpt = diffExcerpt.ifBlank { "No latest_patch.diff available yet." },
                    promptForClaudeExcerpt = promptExcerpt.ifBlank { "No prompt_for_claude.txt available yet." },
                    rawStateJson = "state.json not found in $resolvedDirPath",
                    statusDetail = if (hasAnyResponse) {
                        "Membaca jawaban dari ${resolvedResponse.sourceLabel} di $resolvedDirPath (state.json belum tersedia)."
                    } else {
                        "Terhubung ke $resolvedDirPath, menunggu bridge.py menulis state.json atau response.md."
                    }
                )
            }
        }

        val parsedResult = runCatching { JSONObject(rawState) }
        val json = parsedResult.getOrNull()
        if (json == null) {
            val layers = buildToolLayers(
                dataSourceStatus = DataSourceStatus.DISCONNECTED,
                lastStep = "Parse Error",
                approvalId = "INVALID_JSON",
                targetFiles = emptyList(),
                executedScripts = defaultToolScripts(),
                androidSrcCount = androidSrcEntries.size,
                ipcConfig = IpcRuntimeConfig()
            )
            return GuidedBridgeState(
                packageName = GuidedBridgeConstants.PACKAGE_ID,
                isReadOnlyTelemetry = true,
                dataSourceStatus = DataSourceStatus.DISCONNECTED,
                hasStoragePermission = true,
                showMockPreview = false,
                responseSignature = outputSignature,
                bridgeDirectoryPath = resolvedDirPath,
                responseText = resolvedResponse.text,
                responseSourceFile = resolvedResponse.sourceLabel,
                responseLastUpdated = resolvedResponse.updatedLabel,
                lastStep = "Parse Error",
                approvalId = "INVALID_JSON",
                taskSummary = "state.json could not be parsed: ${parsedResult.exceptionOrNull()?.message ?: "Malformed JSON"}",
                decisionStatus = parseDecisionFallback(rawDecision) ?: "ERROR",
                targetFiles = emptyList(),
                executedToolScripts = defaultToolScripts(),
                updatedAt = formatTimestamp(stateFile.lastModified()),
                lastRefreshedAt = nowLabel,
                ipcConfig = IpcRuntimeConfig(),
                toolLayers = layers,
                artifacts = artifactStatuses,
                androidSrcFiles = androidSrcEntries,
                sessionLogExcerpt = logExcerpt.ifBlank { "No session_log.md entries available." },
                latestPatchDiffExcerpt = diffExcerpt.ifBlank { "No latest_patch.diff available." },
                promptForClaudeExcerpt = promptExcerpt.ifBlank { "No prompt_for_claude.txt available." },
                rawStateJson = rawState,
                statusDetail = "state.json exists but contains invalid JSON."
            )
        }

        val lastStep = parseStepLabel(json)

        val approvalId = firstNonBlankString(
            json,
            "last_approval_id", "approval_id", "approvalId", "latest_approval_id"
        ) ?: "NONE"

        val taskSummary = firstNonBlankString(
            json,
            "last_task", "task", "task_summary", "summary", "description", "goal"
        ) ?: "No task summary recorded in state.json."

        val decisionFromState = firstNonBlankString(
            json,
            "decision", "status", "approval_status", "state"
        )
        val decisionFromFile = parseDecisionFallback(rawDecision)
        val decisionStatus = decisionFromFile
            ?: decisionFromState
            ?: inferDecisionFromLogs(logExcerpt, diffExcerpt)

        val updatedAt = firstNonBlankString(
            json,
            "updated_at", "timestamp", "last_updated", "created_at"
        ) ?: formatTimestamp(stateFile.lastModified())

        val targetFiles = extractTargetFiles(json).ifEmpty {
            extractTargetsFromDiff(diffExcerpt)
        }
        val executedScripts = extractExecutedScripts(json)
        val ipcConfig = extractIpcConfig(json)
        val layers = buildToolLayers(
            dataSourceStatus = DataSourceStatus.LIVE,
            lastStep = lastStep,
            approvalId = approvalId,
            targetFiles = targetFiles,
            executedScripts = executedScripts,
            androidSrcCount = androidSrcEntries.size,
            ipcConfig = ipcConfig
        )

        return GuidedBridgeState(
            packageName = GuidedBridgeConstants.PACKAGE_ID,
            isReadOnlyTelemetry = true,
            dataSourceStatus = DataSourceStatus.LIVE,
            hasStoragePermission = true,
            showMockPreview = false,
            responseSignature = outputSignature,
            bridgeDirectoryPath = resolvedDirPath,
            responseText = resolvedResponse.text,
            responseSourceFile = resolvedResponse.sourceLabel,
            responseLastUpdated = resolvedResponse.updatedLabel,
            lastStep = lastStep,
            approvalId = approvalId,
            taskSummary = taskSummary,
            decisionStatus = decisionStatus,
            targetFiles = targetFiles,
            executedToolScripts = executedScripts,
            updatedAt = updatedAt,
            lastRefreshedAt = nowLabel,
            ipcConfig = ipcConfig,
            toolLayers = layers,
            artifacts = artifactStatuses,
            androidSrcFiles = androidSrcEntries,
            sessionLogExcerpt = logExcerpt.ifBlank { "session_log.md is empty or not synced yet." },
            latestPatchDiffExcerpt = diffExcerpt.ifBlank { "latest_patch.diff is empty or not synced yet." },
            promptForClaudeExcerpt = promptExcerpt.ifBlank { "prompt_for_claude.txt is empty or not synced yet." },
            rawStateJson = runCatching { json.toString(2) }.getOrDefault(rawState),
            statusDetail = "Tersinkronisasi langsung dengan $resolvedDirPath."
        )
    }

    private fun buildOutputSignature(
        responseFile: File,
        latestAnswerFile: File,
        stateFile: File,
        logFile: File
    ): String {
        fun fileTag(prefix: String, file: File): String {
            val exists = file.exists() && file.isFile
            return if (exists) "$prefix:${file.lastModified()}:${file.length()}" else "$prefix:0:0"
        }
        return listOf(
            fileTag("r", responseFile),
            fileTag("a", latestAnswerFile),
            fileTag("s", stateFile),
            fileTag("l", logFile)
        ).joinToString("|")
    }

    private data class ResolvedResponse(
        val text: String,
        val sourceLabel: String,
        val updatedLabel: String
    )

    private fun resolveResponseContent(
        responseFile: File,
        responseMdText: String,
        latestAnswerFile: File,
        latestAnswerText: String,
        stateFile: File,
        rawStateText: String,
        logFile: File,
        logExcerpt: String
    ): ResolvedResponse {
        val trimmedResponseMd = responseMdText.trim()
        val trimmedLatestAnswer = latestAnswerText.trim()
        val trimmedState = rawStateText.trim()
        val trimmedLog = logExcerpt.trim()

        return when {
            trimmedResponseMd.isNotEmpty() -> ResolvedResponse(
                text = responseMdText,
                sourceLabel = GuidedBridgeConstants.FILE_RESPONSE_MD,
                updatedLabel = formatTimestamp(responseFile.lastModified())
            )
            trimmedLatestAnswer.isNotEmpty() -> ResolvedResponse(
                text = latestAnswerText,
                sourceLabel = "${GuidedBridgeConstants.FILE_LATEST_ANSWER} (fallback)",
                updatedLabel = formatTimestamp(latestAnswerFile.lastModified())
            )
            trimmedState.isNotEmpty() && trimmedLog.isNotEmpty() -> {
                val formattedState = formatStateFallbackBlock(trimmedState)
                val latestTime = maxOf(stateFile.lastModified(), logFile.lastModified())
                ResolvedResponse(
                    text = "$formattedState\n\n--- ${GuidedBridgeConstants.FILE_SESSION_LOG} ---\n$trimmedLog",
                    sourceLabel = "${GuidedBridgeConstants.FILE_STATE_JSON} & ${GuidedBridgeConstants.FILE_SESSION_LOG} (fallback)",
                    updatedLabel = formatTimestamp(latestTime)
                )
            }
            trimmedState.isNotEmpty() -> ResolvedResponse(
                text = formatStateFallbackBlock(trimmedState),
                sourceLabel = "${GuidedBridgeConstants.FILE_STATE_JSON} (fallback)",
                updatedLabel = formatTimestamp(stateFile.lastModified())
            )
            trimmedLog.isNotEmpty() -> ResolvedResponse(
                text = logExcerpt,
                sourceLabel = "${GuidedBridgeConstants.FILE_SESSION_LOG} (fallback)",
                updatedLabel = formatTimestamp(logFile.lastModified())
            )
            else -> ResolvedResponse(
                text = "",
                sourceLabel = "Belum ada jawaban",
                updatedLabel = "—"
            )
        }
    }

    private fun formatStateFallbackBlock(rawState: String): String {
        val json = runCatching { JSONObject(rawState) }.getOrNull() ?: return rawState
        val step = parseStepLabel(json)
        val task = firstNonBlankString(json, "last_task", "task", "task_summary", "summary") ?: "—"
        val approval = firstNonBlankString(json, "last_approval_id", "approval_id", "approvalId") ?: "—"
        val pretty = runCatching { json.toString(2) }.getOrDefault(rawState)
        return buildString {
            appendLine("[Fallback ${GuidedBridgeConstants.FILE_STATE_JSON}]")
            appendLine("Step: $step")
            appendLine("Approval ID: $approval")
            appendLine("Task: $task")
            appendLine()
            append(pretty)
        }
    }

    private fun resolveBridgeDirectory(requestedPath: String): File {
        val primary = File(requestedPath)
        if (primary.exists() && primary.isDirectory) return primary
        if (requestedPath == GuidedBridgeConstants.SHARED_DIR_PATH) {
            val envDir = runCatching {
                File(Environment.getExternalStorageDirectory(), "guided_bridge")
            }.getOrNull()
            if (envDir != null && envDir.exists() && envDir.isDirectory) {
                return envDir
            }
        }
        return primary
    }

    private fun parseStepLabel(json: JSONObject): String {
        val stepKeys = listOf("step", "last_step", "current_step", "phase", "command")
        for (key in stepKeys) {
            if (json.has(key) && !json.isNull(key)) {
                val raw = json.opt(key)
                if (raw is Number) {
                    return "Step ${raw.toInt()}"
                }
                val text = raw?.toString()?.trim().orEmpty()
                if (text.isNotEmpty() && !text.equals("null", ignoreCase = true)) {
                    val asInt = text.toIntOrNull()
                    return if (asInt != null) "Step $asInt" else text
                }
            }
        }
        return "Step 0"
    }

    private fun inferDecisionFromLogs(logExcerpt: String, diffExcerpt: String): String {
        val lowerLog = logExcerpt.lowercase(Locale.US)
        return when {
            lowerLog.contains("apply --yes") || lowerLog.contains("applied") -> "APPLIED"
            lowerLog.contains("prepare") || diffExcerpt.isNotBlank() -> "SYNCED"
            else -> "LIVE"
        }
    }

    private fun extractTargetsFromDiff(diffExcerpt: String): List<String> {
        if (diffExcerpt.isBlank()) return emptyList()
        val found = linkedSetOf<String>()
        diffExcerpt.lines().forEach { line ->
            when {
                line.startsWith("+++ b/") -> {
                    val path = line.removePrefix("+++ b/").trim()
                    if (path.isNotEmpty() && path != "/dev/null") found.add(path)
                }
                line.startsWith("--- a/") -> {
                    val path = line.removePrefix("--- a/").trim()
                    if (path.isNotEmpty() && path != "/dev/null") found.add(path)
                }
            }
        }
        return found.toList()
    }

    private fun scanAndroidSrcFiles(androidSrcDir: File): List<AndroidSrcFileEntry> {
        if (!androidSrcDir.exists() || !androidSrcDir.isDirectory || !androidSrcDir.canRead()) {
            return emptyList()
        }
        return runCatching {
            androidSrcDir.walkTopDown()
                .filter { it.isFile && it.canRead() }
                .take(GuidedBridgeConstants.MAX_ANDROID_SRC_FILES)
                .map { file ->
                    val relative = file.relativeTo(androidSrcDir).path
                    AndroidSrcFileEntry(
                        relativePath = relative,
                        sizeBytes = file.length(),
                        lastModifiedLabel = formatTimestamp(file.lastModified()),
                        contentPreview = readTextBounded(file, tailLines = null)
                            .ifBlank { "// Empty or unreadable file" }
                    )
                }
                .sortedBy { it.relativePath }
                .toList()
        }.getOrDefault(emptyList())
    }

    private fun buildToolLayers(
        dataSourceStatus: DataSourceStatus,
        lastStep: String,
        approvalId: String,
        targetFiles: List<String>,
        executedScripts: List<String>,
        androidSrcCount: Int,
        ipcConfig: IpcRuntimeConfig
    ): List<ToolLayerDescriptor> {
        val statusTag = when (dataSourceStatus) {
            DataSourceStatus.LIVE -> "LIVE"
            DataSourceStatus.MOCK -> "MOCK"
            DataSourceStatus.DISCONNECTED -> "OFFLINE"
        }

        val orchestrationPoints = listOf(
            "inbox_prompt.txt -> bridge.py",
            "bridge.py prepare \"<task>\" [targets...]",
            "bridge.py apply --yes",
            "bridge.py status"
        )

        val activeCodePoints = buildList {
            if (targetFiles.isNotEmpty()) {
                addAll(targetFiles.map { "target: $it" })
            } else {
                add("workspace/ (confined patch target)")
            }
            addAll(executedScripts)
            add(
                if (androidSrcCount > 0) {
                    "android_src/ ($androidSrcCount snapshot files)"
                } else {
                    "android_src/ (optional snapshot dir)"
                }
            )
        }

        val ipcPoints = listOf(
            "channel: ${ipcConfig.channelName}",
            "uid_pin: ${ipcConfig.uidPin} (${if (ipcConfig.isUidPinEnabled) "active" else "disabled by default"})",
            "inbox: inbox_prompt.txt • output: response.md"
        )

        return listOf(
            ToolLayerDescriptor(
                id = "orchestration",
                title = "1. Layer Orkestrasi Tool AAZ",
                roleLabel = "bridge.py (Termux Source of Truth)",
                entryPoints = orchestrationPoints,
                statusBadge = "$statusTag • $lastStep",
                description = "Menerima prompt dari inbox_prompt.txt / CLI, memvalidasi path workspace/, membuat Approval ID ($approvalId), dan menulis response.md serta log."
            ),
            ToolLayerDescriptor(
                id = "active_code",
                title = "2. Layer Kode & Artefak Aktif",
                roleLabel = "workspace/ • scripts/ • android-app/ • guided_bridge/",
                entryPoints = activeCodePoints,
                statusBadge = "${targetFiles.size} target • $androidSrcCount android_src",
                description = "Menghimpun berkas target workspace/, skrip build Termux, state.json, response.md, session_log.md, latest_patch.diff, dan snapshot android_src/."
            ),
            ToolLayerDescriptor(
                id = "runtime_ipc",
                title = "3. Layer Runtime & IPC Abstrak",
                roleLabel = "org.agenticai.zero (Prompt Inbox & Telemetry)",
                entryPoints = ipcPoints,
                statusBadge = "INBOX + READ-ONLY",
                description = "Menulis prompt ke inbox_prompt.txt / prompt_for_claude.txt dan memantau jawaban serta telemetri bridge.py secara aman."
            )
        )
    }

    private fun defaultToolScripts(): List<String> = listOf(
        "bridge.py",
        "scripts/build_android_termux.sh",
        "android-app/"
    )

    private fun extractExecutedScripts(json: JSONObject): List<String> {
        val list = mutableListOf<String>()
        val keys = listOf("scripts", "executed_files", "active_layers", "tools", "project_paths")
        for (key in keys) {
            val array = json.optJSONArray(key)
            if (array != null) {
                for (i in 0 until array.length()) {
                    val item = array.optString(i).trim()
                    if (item.isNotEmpty() && item != "null") {
                        list.add(item)
                    }
                }
            }
        }
        return if (list.isNotEmpty()) list.distinct() else defaultToolScripts()
    }

    private fun extractTargetFiles(json: JSONObject): List<String> {
        val list = mutableListOf<String>()
        val keys = listOf("targets", "target_files", "files", "allowed_targets")
        for (key in keys) {
            val array: JSONArray? = json.optJSONArray(key)
            if (array != null) {
                for (i in 0 until array.length()) {
                    val item = array.optString(i).trim()
                    if (item.isNotEmpty() && item != "null") {
                        list.add(item)
                    }
                }
                if (list.isNotEmpty()) return list
            }
        }
        val singleTarget = firstNonBlankString(json, "target", "target_file", "workspace_target")
        if (singleTarget != null) {
            list.add(singleTarget)
        }
        return list
    }

    private fun extractIpcConfig(json: JSONObject): IpcRuntimeConfig {
        val ipcObj = json.optJSONObject("ipc") ?: json.optJSONObject("ipc_config")
        val channel = ipcObj?.let {
            firstNonBlankString(it, "channel", "channel_name", "protocol")
        } ?: firstNonBlankString(json, "ipc_channel", "ipc_protocol")
            ?: GuidedBridgeConstants.DEFAULT_IPC_CHANNEL

        val uidPin = when {
            ipcObj != null && ipcObj.has("uid_pin") -> ipcObj.optInt("uid_pin", GuidedBridgeConstants.DEFAULT_UID_PIN)
            json.has("uid_pin") -> json.optInt("uid_pin", GuidedBridgeConstants.DEFAULT_UID_PIN)
            else -> GuidedBridgeConstants.DEFAULT_UID_PIN
        }
        return IpcRuntimeConfig(channelName = channel, uidPin = uidPin)
    }

    private fun parseDecisionFallback(rawDecision: String): String? {
        if (rawDecision.isBlank()) return null
        return runCatching {
            val obj = JSONObject(rawDecision)
            firstNonBlankString(obj, "decision", "status", "action", "result")
        }.getOrNull()
    }

    private fun firstNonBlankString(json: JSONObject, vararg keys: String): String? {
        for (key in keys) {
            if (json.has(key) && !json.isNull(key)) {
                val value = json.optString(key, "").trim()
                if (value.isNotEmpty() && !value.equals("null", ignoreCase = true)) {
                    return value
                }
            }
        }
        return null
    }

    private fun readTextBounded(file: File, tailLines: Int?): String {
        if (!file.exists() || !file.isFile || !file.canRead()) return ""
        return runCatching {
            val raw = file.readText(Charsets.UTF_8)
            val sliced = if (tailLines != null) {
                val lines = raw.lines()
                if (lines.size > tailLines) {
                    "... (${lines.size - tailLines} earlier lines omitted)\n" +
                        lines.takeLast(tailLines).joinToString("\n")
                } else {
                    raw
                }
            } else {
                raw
            }
            if (sliced.length > GuidedBridgeConstants.MAX_TEXT_PREVIEW_CHARS) {
                sliced.take(GuidedBridgeConstants.MAX_TEXT_PREVIEW_CHARS) + "\n... (truncated)"
            } else {
                sliced
            }
        }.getOrDefault("")
    }

    private fun buildDisconnectedState(
        hasPermission: Boolean,
        bridgeDirPath: String,
        lastRefreshedAt: String,
        detail: String
    ): GuidedBridgeState {
        val layers = buildToolLayers(
            dataSourceStatus = DataSourceStatus.DISCONNECTED,
            lastStep = "DISCONNECTED",
            approvalId = "—",
            targetFiles = emptyList(),
            executedScripts = defaultToolScripts(),
            androidSrcCount = 0,
            ipcConfig = IpcRuntimeConfig()
        )
        return GuidedBridgeState(
            packageName = GuidedBridgeConstants.PACKAGE_ID,
            isReadOnlyTelemetry = true,
            dataSourceStatus = DataSourceStatus.DISCONNECTED,
            hasStoragePermission = hasPermission,
            showMockPreview = false,
            bridgeDirectoryPath = bridgeDirPath,
            responseText = "",
            responseSourceFile = "Belum ada jawaban",
            responseLastUpdated = "—",
            lastStep = "DISCONNECTED",
            approvalId = "—",
            taskSummary = "Data langsung belum tersedia. Berikan izin penyimpanan dan sinkronkan berkas dari bridge.py.",
            decisionStatus = "OFFLINE",
            targetFiles = emptyList(),
            executedToolScripts = defaultToolScripts(),
            updatedAt = "—",
            lastRefreshedAt = lastRefreshedAt,
            ipcConfig = IpcRuntimeConfig(),
            toolLayers = layers,
            artifacts = trackedArtifactNames.map {
                ArtifactFileStatus(it, exists = false, sizeBytes = 0L, lastModifiedLabel = "Unavailable")
            },
            androidSrcFiles = emptyList(),
            sessionLogExcerpt = "No live session_log.md loaded.",
            latestPatchDiffExcerpt = "No live latest_patch.diff loaded.",
            promptForClaudeExcerpt = "No live prompt_for_claude.txt loaded.",
            rawStateJson = "{\n  \"status\": \"DISCONNECTED\"\n}",
            statusDetail = detail
        )
    }

    private fun buildMockState(
        hasPermission: Boolean,
        lastRefreshedAt: String,
        detail: String
    ): GuidedBridgeState {
        val mockJson = """
            {
              "step": 5,
              "last_task": "[MOCK] Tambahkan baris keempat baris_keempat pada contoh.txt",
              "last_approval_id": "f2275ba5-1a65-45cb-ad1d-d6c29462584c"
            }
        """.trimIndent()

        val mockResponse = """
            # [MOCK] Hasil Eksekusi bridge.py
            Status: **APPLIED** pada `workspace/contoh.txt`
            Approval ID: `f2275ba5-1a65-45cb-ad1d-d6c29462584c`

            Ringkasan:
            - Baris keempat (`baris_keempat`) berhasil ditambahkan ke `workspace/contoh.txt`.
            - Ini adalah pratinjau MOCK (bukan data aktual dari `/storage/emulated/0/guided_bridge/response.md`).
        """.trimIndent()

        val mockAndroidSrc = listOf(
            AndroidSrcFileEntry(
                relativePath = "org/agenticai/zero/MainActivity.kt",
                sizeBytes = 3420L,
                lastModifiedLabel = "Mock Preview",
                contentPreview = """
                    // [MOCK PREVIEW] android_src/org/agenticai/zero/MainActivity.kt
                    package org.agenticai.zero

                    class MainActivity : ComponentActivity() {
                        // Manages Android 8-15 storage access & hosts GuidedBridgeAllInOne
                    }
                """.trimIndent()
            ),
            AndroidSrcFileEntry(
                relativePath = "scripts/build_android_termux.sh",
                sizeBytes = 910L,
                lastModifiedLabel = "Mock Preview",
                contentPreview = """
                    #!/data/data/com.termux/files/usr/bin/bash
                    # [MOCK PREVIEW] Termux preflight & CI handoff script
                    echo "Building via .github/workflows/build-android-apk.yml"
                """.trimIndent()
            )
        )

        val layers = buildToolLayers(
            dataSourceStatus = DataSourceStatus.MOCK,
            lastStep = "Step 5 (MOCK)",
            approvalId = "f2275ba5-1a65-45cb-ad1d-d6c29462584c",
            targetFiles = listOf("workspace/contoh.txt"),
            executedScripts = defaultToolScripts(),
            androidSrcCount = mockAndroidSrc.size,
            ipcConfig = IpcRuntimeConfig()
        )

        return GuidedBridgeState(
            packageName = GuidedBridgeConstants.PACKAGE_ID,
            isReadOnlyTelemetry = true,
            dataSourceStatus = DataSourceStatus.MOCK,
            hasStoragePermission = hasPermission,
            showMockPreview = true,
            bridgeDirectoryPath = GuidedBridgeConstants.SHARED_DIR_PATH,
            responseText = mockResponse,
            responseSourceFile = "response.md (MOCK)",
            responseLastUpdated = lastRefreshedAt,
            lastStep = "Step 5 (MOCK)",
            approvalId = "f2275ba5-1a65-45cb-ad1d-d6c29462584c",
            taskSummary = "[MOCK PREVIEW] Tambahkan baris keempat baris_keempat pada contoh.txt — bukan data aktual Termux.",
            decisionStatus = "SYNCED",
            targetFiles = listOf("workspace/contoh.txt"),
            executedToolScripts = defaultToolScripts(),
            updatedAt = "2026-12-09T15:30:00Z",
            lastRefreshedAt = lastRefreshedAt,
            ipcConfig = IpcRuntimeConfig(),
            toolLayers = layers,
            artifacts = trackedArtifactNames.map {
                ArtifactFileStatus(it, exists = false, sizeBytes = 0L, lastModifiedLabel = "Mock Preview")
            },
            androidSrcFiles = mockAndroidSrc,
            sessionLogExcerpt = """
                # AAZ Guided Bridge Session Log [MOCK]
                - [15:29:41] `prepare`: validated path `workspace/contoh.txt`
                - [15:29:42] generated approval_id `f2275ba5-1a65-45cb-ad1d-d6c29462584c`
                - [15:29:42] synced preview artifacts -> /storage/emulated/0/guided_bridge/
                - Waiting for `python3 bridge.py apply --yes` in Termux
            """.trimIndent(),
            latestPatchDiffExcerpt = """
                --- a/workspace/contoh.txt
                +++ b/workspace/contoh.txt
                @@ -1,2 +1,4 @@
                 AAZ Workspace Sample
                -Status: pending
                +Status: prepared via bridge.py
                +baris_keempat
            """.trimIndent(),
            promptForClaudeExcerpt = """
                [MOCK PROMPT EXCERPT]
                Task: Tambahkan baris keempat baris_keempat pada contoh.txt
                Approval ID: f2275ba5-1a65-45cb-ad1d-d6c29462584c
            """.trimIndent(),
            rawStateJson = mockJson,
            statusDetail = detail
        )
    }

    private fun formatTimestamp(epochMillis: Long): String {
        if (epochMillis <= 0L) return "—"
        return SimpleDateFormat("yyyy-MM-dd HH:mm:ss", Locale.US).format(Date(epochMillis))
    }
}

class GuidedBridgeViewModel(
    private val bridgeDirPath: String,
    private val ioDispatcher: CoroutineDispatcher = Dispatchers.IO
) : ViewModel() {
    constructor() : this(GuidedBridgeConstants.SHARED_DIR_PATH, Dispatchers.IO)

    private val _uiState = MutableStateFlow(GuidedBridgeState(bridgeDirectoryPath = bridgeDirPath))
    val uiState: StateFlow<GuidedBridgeState> = _uiState.asStateFlow()

    fun refresh(hasPermission: Boolean, isAutoRefresh: Boolean = false) {
        val current = _uiState.value
        val useMock = current.showMockPreview

        if (!isAutoRefresh) {
            _uiState.update { it.copy(isRefreshing = true, hasStoragePermission = hasPermission) }
        }
        viewModelScope.launch {
            val loaded = withContext(ioDispatcher) {
                GuidedBridgeStorageReader.loadSnapshot(
                    hasPermission = hasPermission,
                    preferMockFallback = useMock,
                    bridgeDirPath = bridgeDirPath
                )
            }
            val latestCurrent = _uiState.value
            val outputChangedSinceBaseline =
                latestCurrent.isWaitingBridgeExecution &&
                    !loaded.showMockPreview &&
                    loaded.dataSourceStatus == DataSourceStatus.LIVE &&
                    loaded.responseText.isNotBlank() &&
                    (
                        loaded.responseSignature != latestCurrent.baselineResponseSignatureAtSubmit ||
                            loaded.responseText != latestCurrent.responseText
                        )

            val outputChangedSincePrevious =
                loaded.responseSignature != latestCurrent.responseSignature &&
                    loaded.responseText.isNotBlank()

            val nextWaiting = if (outputChangedSinceBaseline) false else latestCurrent.isWaitingBridgeExecution
            val nextCleared = when {
                !isAutoRefresh -> false
                outputChangedSinceBaseline || outputChangedSincePrevious -> false
                else -> latestCurrent.isResponseViewCleared
            }
            val nextPromptFeedback = when {
                outputChangedSinceBaseline ->
                    "Eksekusi jembatan AAZ selesai — jawaban diperbarui (${loaded.responseSourceFile})."
                else -> latestCurrent.promptActionFeedback
            }
            val nextPromptFeedbackError = if (outputChangedSinceBaseline) {
                false
            } else {
                latestCurrent.promptActionIsError
            }
            val nextResponseFeedback = when {
                outputChangedSinceBaseline -> "Jawaban baru diterima dari ${loaded.responseSourceFile}."
                isAutoRefresh -> latestCurrent.responseActionFeedback
                else -> null
            }

            _uiState.value = loaded.copy(
                isRefreshing = false,
                isSavingPrompt = latestCurrent.isSavingPrompt,
                isWaitingBridgeExecution = nextWaiting,
                autoRefreshEnabled = latestCurrent.autoRefreshEnabled,
                lastSubmittedInboxEpochMs = latestCurrent.lastSubmittedInboxEpochMs,
                baselineResponseSignatureAtSubmit = latestCurrent.baselineResponseSignatureAtSubmit,
                promptInput = latestCurrent.promptInput,
                targetInput = latestCurrent.targetInput,
                syncPromptForClaude = latestCurrent.syncPromptForClaude,
                copyAsBridgeCommand = latestCurrent.copyAsBridgeCommand,
                promptActionFeedback = nextPromptFeedback,
                promptActionIsError = nextPromptFeedbackError,
                isResponseViewCleared = nextCleared,
                responseActionFeedback = nextResponseFeedback
            )
        }
    }

    fun updatePromptInput(newValue: String) {
        _uiState.update {
            it.copy(
                promptInput = newValue,
                promptActionFeedback = null,
                promptActionIsError = false
            )
        }
    }

    fun updateTargetInput(newValue: String) {
        _uiState.update {
            it.copy(
                targetInput = newValue,
                promptActionFeedback = null,
                promptActionIsError = false
            )
        }
    }

    fun setSyncPromptForClaude(enabled: Boolean) {
        _uiState.update { it.copy(syncPromptForClaude = enabled) }
    }

    fun setCopyAsBridgeCommand(enabled: Boolean) {
        _uiState.update { it.copy(copyAsBridgeCommand = enabled) }
    }

    fun setAutoRefreshEnabled(enabled: Boolean) {
        _uiState.update {
            it.copy(
                autoRefreshEnabled = enabled,
                responseActionFeedback = if (enabled) {
                    "Auto-refresh aktif (memeriksa setiap 3 detik saat layar aktif)."
                } else {
                    "Auto-refresh dijeda. Gunakan tombol Refresh untuk memuat ulang manual."
                }
            )
        }
    }

    fun notifyPromptCopied(message: String) {
        _uiState.update {
            it.copy(promptActionFeedback = message, promptActionIsError = false)
        }
    }

    fun notifyPromptActionError(message: String) {
        _uiState.update {
            it.copy(promptActionFeedback = message, promptActionIsError = true)
        }
    }

    fun savePrompt(hasPermission: Boolean) {
        val current = _uiState.value
        _uiState.update { it.copy(isSavingPrompt = true, promptActionFeedback = null) }
        viewModelScope.launch {
            val preSubmitSnapshot = withContext(ioDispatcher) {
                GuidedBridgeStorageReader.loadSnapshot(
                    hasPermission = hasPermission,
                    preferMockFallback = current.showMockPreview,
                    bridgeDirPath = bridgeDirPath
                )
            }
            val result = withContext(ioDispatcher) {
                GuidedBridgeStorageReader.savePromptToBridge(
                    promptText = current.promptInput,
                    targetText = current.targetInput,
                    hasPermission = hasPermission,
                    alsoUpdatePromptForClaude = current.syncPromptForClaude,
                    bridgeDirPath = bridgeDirPath
                )
            }
            val loaded = withContext(ioDispatcher) {
                GuidedBridgeStorageReader.loadSnapshot(
                    hasPermission = hasPermission,
                    preferMockFallback = current.showMockPreview,
                    bridgeDirPath = bridgeDirPath
                )
            }
            val latestCurrent = _uiState.value
            val waitingActive = result.success
            _uiState.value = loaded.copy(
                isSavingPrompt = false,
                isRefreshing = false,
                isWaitingBridgeExecution = waitingActive,
                autoRefreshEnabled = latestCurrent.autoRefreshEnabled,
                lastSubmittedInboxEpochMs = if (waitingActive) {
                    result.savedAtEpochMs
                } else {
                    latestCurrent.lastSubmittedInboxEpochMs
                },
                baselineResponseSignatureAtSubmit = if (waitingActive) {
                    preSubmitSnapshot.responseSignature
                } else {
                    latestCurrent.baselineResponseSignatureAtSubmit
                },
                promptInput = latestCurrent.promptInput,
                targetInput = latestCurrent.targetInput,
                syncPromptForClaude = latestCurrent.syncPromptForClaude,
                copyAsBridgeCommand = latestCurrent.copyAsBridgeCommand,
                promptActionFeedback = result.message,
                promptActionIsError = !result.success,
                isResponseViewCleared = latestCurrent.isResponseViewCleared,
                responseActionFeedback = if (waitingActive) {
                    GuidedBridgeConstants.WAITING_EXECUTION_STATUS
                } else {
                    latestCurrent.responseActionFeedback
                }
            )
        }
    }

    fun clearResponseView() {
        _uiState.update {
            it.copy(
                isResponseViewCleared = true,
                responseActionFeedback = "Tampilan jawaban dibersihkan. Tekan Refresh untuk memuat ulang berkas."
            )
        }
    }

    fun notifyResponseCopied() {
        _uiState.update {
            it.copy(responseActionFeedback = "Jawaban berhasil disalin ke clipboard.")
        }
    }

    fun setMockPreviewEnabled(enabled: Boolean, hasPermission: Boolean) {
        val current = _uiState.value
        _uiState.update { it.copy(showMockPreview = enabled, isRefreshing = true) }
        viewModelScope.launch {
            val loaded = withContext(ioDispatcher) {
                GuidedBridgeStorageReader.loadSnapshot(
                    hasPermission = hasPermission,
                    preferMockFallback = enabled,
                    bridgeDirPath = bridgeDirPath
                )
            }
            _uiState.value = loaded.copy(
                isRefreshing = false,
                isWaitingBridgeExecution = false,
                autoRefreshEnabled = current.autoRefreshEnabled,
                promptInput = current.promptInput,
                targetInput = current.targetInput,
                syncPromptForClaude = current.syncPromptForClaude,
                copyAsBridgeCommand = current.copyAsBridgeCommand,
                promptActionFeedback = current.promptActionFeedback,
                promptActionIsError = current.promptActionIsError,
                isResponseViewCleared = false
            )
        }
    }
}

@Composable
fun GuidedBridgeAllInOne(
    viewModel: GuidedBridgeViewModel,
    hasStoragePermission: Boolean,
    onRequestStoragePermission: () -> Unit,
    onOpenPermissionSettings: () -> Unit = onRequestStoragePermission,
    modifier: Modifier = Modifier
) {
    val state by viewModel.uiState.collectAsStateWithLifecycle()
    val lifecycleOwner = LocalLifecycleOwner.current

    LaunchedEffect(state.autoRefreshEnabled, hasStoragePermission, lifecycleOwner) {
        if (state.autoRefreshEnabled && hasStoragePermission) {
            lifecycleOwner.repeatOnLifecycle(Lifecycle.State.RESUMED) {
                while (isActive) {
                    delay(GuidedBridgeConstants.AUTO_REFRESH_INTERVAL_MS)
                    viewModel.refresh(hasStoragePermission, isAutoRefresh = true)
                }
            }
        }
    }

    GuidedBridgeDashboardScreen(
        state = state,
        hasStoragePermission = hasStoragePermission,
        onRefreshClick = { viewModel.refresh(hasStoragePermission, isAutoRefresh = false) },
        onGrantPermissionClick = onRequestStoragePermission,
        onOpenSettingsClick = onOpenPermissionSettings,
        onToggleMockFallback = { enableMock ->
            viewModel.setMockPreviewEnabled(enableMock, hasStoragePermission)
        },
        onPromptInputChange = { viewModel.updatePromptInput(it) },
        onTargetInputChange = { viewModel.updateTargetInput(it) },
        onToggleSyncPromptForClaude = { viewModel.setSyncPromptForClaude(it) },
        onToggleCopyAsBridgeCommand = { viewModel.setCopyAsBridgeCommand(it) },
        onToggleAutoRefresh = { viewModel.setAutoRefreshEnabled(it) },
        onSavePromptClick = { viewModel.savePrompt(hasStoragePermission) },
        onPromptCopied = { msg -> viewModel.notifyPromptCopied(msg) },
        onPromptError = { msg -> viewModel.notifyPromptActionError(msg) },
        onCopyResponseClick = { viewModel.notifyResponseCopied() },
        onClearResponseClick = { viewModel.clearResponseView() },
        modifier = modifier
    )
}

@Composable
fun GuidedBridgeDashboardScreen(
    state: GuidedBridgeState,
    hasStoragePermission: Boolean,
    onRefreshClick: () -> Unit,
    onGrantPermissionClick: () -> Unit,
    onOpenSettingsClick: () -> Unit,
    onToggleMockFallback: (Boolean) -> Unit,
    onPromptInputChange: (String) -> Unit,
    onTargetInputChange: (String) -> Unit,
    onToggleSyncPromptForClaude: (Boolean) -> Unit,
    onToggleCopyAsBridgeCommand: (Boolean) -> Unit,
    onToggleAutoRefresh: (Boolean) -> Unit,
    onSavePromptClick: () -> Unit,
    onPromptCopied: (String) -> Unit,
    onPromptError: (String) -> Unit,
    onCopyResponseClick: () -> Unit,
    onClearResponseClick: () -> Unit,
    modifier: Modifier = Modifier
) {
    var selectedTab by rememberSaveable { mutableStateOf(ArtifactTab.RESPONSE) }
    var selectedAndroidSrcIndex by rememberSaveable { mutableStateOf(0) }
    val colorScheme = MaterialTheme.colorScheme

    Scaffold(
        modifier = modifier.fillMaxSize(),
        containerColor = colorScheme.background,
        contentWindowInsets = WindowInsets.safeDrawing
    ) { innerPadding ->
        BoxWithConstraints(
            modifier = Modifier
                .fillMaxSize()
                .padding(innerPadding),
            contentAlignment = Alignment.TopCenter
        ) {
            val isWide = maxWidth >= 680.dp

            LazyColumn(
                modifier = Modifier
                    .widthIn(max = 840.dp)
                    .fillMaxSize()
                    .navigationBarsPadding(),
                contentPadding = PaddingValues(horizontal = 16.dp, vertical = 16.dp),
                verticalArrangement = Arrangement.spacedBy(16.dp)
            ) {
                item {
                    DashboardHeroHeader(
                        state = state,
                        onRefreshClick = onRefreshClick
                    )
                }

                if (!hasStoragePermission || state.dataSourceStatus != DataSourceStatus.LIVE) {
                    item {
                        ConnectionFallbackBanner(
                            state = state,
                            hasStoragePermission = hasStoragePermission,
                            onGrantPermissionClick = onGrantPermissionClick,
                            onOpenSettingsClick = onOpenSettingsClick,
                            onToggleMockFallback = onToggleMockFallback
                        )
                    }
                }

                item {
                    PromptComposerCard(
                        state = state,
                        hasStoragePermission = hasStoragePermission,
                        onPromptInputChange = onPromptInputChange,
                        onTargetInputChange = onTargetInputChange,
                        onToggleSyncPromptForClaude = onToggleSyncPromptForClaude,
                        onToggleCopyAsBridgeCommand = onToggleCopyAsBridgeCommand,
                        onSavePromptClick = onSavePromptClick,
                        onPromptCopied = onPromptCopied,
                        onPromptError = onPromptError
                    )
                }

                item {
                    ResponseOutputCard(
                        state = state,
                        onRefreshClick = onRefreshClick,
                        onToggleAutoRefresh = onToggleAutoRefresh,
                        onCopyResponseClick = onCopyResponseClick,
                        onClearResponseClick = onClearResponseClick
                    )
                }

                item {
                    TelemetrySummarySection(
                        state = state,
                        isWide = isWide
                    )
                }

                item {
                    MainToolLayersSection(layers = state.toolLayers)
                }

                item {
                    TargetFilesAndArtifactsCard(
                        state = state,
                        onOpenArtifactTab = { tab -> selectedTab = tab }
                    )
                }

                item {
                    ArtifactExcerptInspectorCard(
                        state = state,
                        selectedTab = selectedTab,
                        selectedAndroidSrcIndex = selectedAndroidSrcIndex,
                        onSelectTab = { selectedTab = it },
                        onSelectAndroidSrcIndex = { selectedAndroidSrcIndex = it }
                    )
                }

                item {
                    IpcConfigFooterCard(
                        ipcConfig = state.ipcConfig,
                        bridgeDirPath = state.bridgeDirectoryPath,
                        lastRefreshedAt = state.lastRefreshedAt
                    )
                }
            }
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun DashboardHeroHeader(
    state: GuidedBridgeState,
    onRefreshClick: () -> Unit
) {
    val colorScheme = MaterialTheme.colorScheme
    val statusColor = when (state.dataSourceStatus) {
        DataSourceStatus.LIVE -> colorScheme.secondary
        DataSourceStatus.MOCK -> colorScheme.tertiary
        DataSourceStatus.DISCONNECTED -> colorScheme.error
    }
    val statusContainer = when (state.dataSourceStatus) {
        DataSourceStatus.LIVE -> colorScheme.secondaryContainer
        DataSourceStatus.MOCK -> colorScheme.tertiaryContainer
        DataSourceStatus.DISCONNECTED -> colorScheme.errorContainer
    }
    val statusLabel = when (state.dataSourceStatus) {
        DataSourceStatus.LIVE -> stringResource(R.string.status_live)
        DataSourceStatus.MOCK -> stringResource(R.string.status_mock)
        DataSourceStatus.DISCONNECTED -> stringResource(R.string.status_disconnected)
    }

    Card(
        shape = RoundedCornerShape(20.dp),
        border = BorderStroke(1.dp, colorScheme.outline.copy(alpha = 0.65f)),
        colors = CardDefaults.cardColors(containerColor = colorScheme.surface)
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .background(
                    Brush.linearGradient(
                        colors = listOf(
                            colorScheme.surface,
                            colorScheme.primaryContainer.copy(alpha = 0.25f)
                        )
                    )
                )
                .padding(20.dp),
            verticalArrangement = Arrangement.spacedBy(14.dp)
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.Top
            ) {
                Column(
                    modifier = Modifier.weight(1f),
                    verticalArrangement = Arrangement.spacedBy(4.dp)
                ) {
                    Text(
                        text = stringResource(R.string.app_name),
                        style = MaterialTheme.typography.headlineMedium,
                        color = colorScheme.onSurface
                    )
                    Text(
                        text = stringResource(R.string.app_subtitle),
                        style = MaterialTheme.typography.bodyMedium,
                        color = colorScheme.onSurfaceVariant
                    )
                }

                Spacer(modifier = Modifier.width(12.dp))

                Button(
                    onClick = onRefreshClick,
                    enabled = !state.isRefreshing,
                    modifier = Modifier
                        .minimumInteractiveComponentSize()
                        .testTag("refresh_button"),
                    shape = RoundedCornerShape(14.dp),
                    colors = ButtonDefaults.buttonColors(
                        containerColor = colorScheme.primary,
                        contentColor = colorScheme.onPrimary
                    ),
                    contentPadding = PaddingValues(horizontal = 16.dp, vertical = 12.dp)
                ) {
                    if (state.isRefreshing) {
                        CircularProgressIndicator(
                            modifier = Modifier.size(18.dp),
                            strokeWidth = 2.dp,
                            color = colorScheme.onPrimary
                        )
                    } else {
                        Icon(
                            imageVector = Icons.Filled.Refresh,
                            contentDescription = stringResource(R.string.action_refresh),
                            modifier = Modifier.size(18.dp)
                        )
                    }
                    Spacer(modifier = Modifier.width(8.dp))
                    Text(
                        text = stringResource(R.string.action_refresh),
                        style = MaterialTheme.typography.titleSmall
                    )
                }
            }

            FlowRow(
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                StatusBadgePill(
                    text = statusLabel,
                    containerColor = statusContainer,
                    contentColor = statusColor,
                    leadingDot = true,
                    dotColor = statusColor
                )
                StatusBadgePill(
                    text = stringResource(R.string.read_only_badge),
                    containerColor = colorScheme.surfaceVariant,
                    contentColor = colorScheme.primary,
                    icon = Icons.Filled.Lock
                )
                StatusBadgePill(
                    text = state.packageName,
                    containerColor = colorScheme.surfaceVariant,
                    contentColor = colorScheme.onSurfaceVariant,
                    icon = Icons.Filled.Terminal
                )
            }
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun PromptComposerCard(
    state: GuidedBridgeState,
    hasStoragePermission: Boolean,
    onPromptInputChange: (String) -> Unit,
    onTargetInputChange: (String) -> Unit,
    onToggleSyncPromptForClaude: (Boolean) -> Unit,
    onToggleCopyAsBridgeCommand: (Boolean) -> Unit,
    onSavePromptClick: () -> Unit,
    onPromptCopied: (String) -> Unit,
    onPromptError: (String) -> Unit
) {
    val colorScheme = MaterialTheme.colorScheme
    @Suppress("DEPRECATION")
    val clipboardManager = LocalClipboardManager.current

    Card(
        shape = RoundedCornerShape(18.dp),
        border = BorderStroke(1.dp, colorScheme.primary.copy(alpha = 0.45f)),
        colors = CardDefaults.cardColors(containerColor = colorScheme.surface),
        modifier = Modifier.testTag("prompt_composer_card")
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp)
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    Icon(
                        imageVector = Icons.Filled.EditNote,
                        contentDescription = stringResource(R.string.title_prompt_composer),
                        tint = colorScheme.primary,
                        modifier = Modifier.size(22.dp)
                    )
                    Text(
                        text = stringResource(R.string.title_prompt_composer),
                        style = MaterialTheme.typography.titleMedium,
                        color = colorScheme.onSurface
                    )
                }
                Text(
                    text = GuidedBridgeConstants.FILE_INBOX_PROMPT,
                    style = MaterialTheme.typography.labelMedium,
                    color = colorScheme.primary
                )
            }

            OutlinedTextField(
                value = state.promptInput,
                onValueChange = onPromptInputChange,
                modifier = Modifier
                    .fillMaxWidth()
                    .heightIn(min = 120.dp, max = 240.dp)
                    .testTag("prompt_input_field"),
                placeholder = {
                    Text(
                        text = stringResource(R.string.hint_prompt_input),
                        style = MaterialTheme.typography.bodyMedium,
                        color = colorScheme.onSurfaceVariant
                    )
                },
                textStyle = MaterialTheme.typography.bodyLarge.copy(
                    fontFamily = JetBrainsMonoFontFamily,
                    fontSize = 13.sp,
                    lineHeight = 20.sp
                ),
                minLines = 4,
                maxLines = 8,
                shape = RoundedCornerShape(14.dp),
                colors = OutlinedTextFieldDefaults.colors(
                    focusedBorderColor = colorScheme.primary,
                    unfocusedBorderColor = colorScheme.outline.copy(alpha = 0.7f),
                    focusedContainerColor = colorScheme.surfaceVariant.copy(alpha = 0.35f),
                    unfocusedContainerColor = colorScheme.surfaceVariant.copy(alpha = 0.25f)
                )
            )

            OutlinedTextField(
                value = state.targetInput,
                onValueChange = onTargetInputChange,
                modifier = Modifier
                    .fillMaxWidth()
                    .testTag("target_input_field"),
                label = {
                    Text(
                        text = stringResource(R.string.label_target_input),
                        style = MaterialTheme.typography.labelMedium
                    )
                },
                placeholder = {
                    Text(
                        text = stringResource(R.string.hint_target_input),
                        style = MaterialTheme.typography.bodyMedium.copy(
                            fontFamily = JetBrainsMonoFontFamily,
                            fontSize = 12.sp
                        ),
                        color = colorScheme.onSurfaceVariant
                    )
                },
                leadingIcon = {
                    Icon(
                        imageVector = Icons.Filled.Folder,
                        contentDescription = null,
                        tint = colorScheme.primary,
                        modifier = Modifier.size(18.dp)
                    )
                },
                trailingIcon = {
                    if (state.targetInput.isNotEmpty()) {
                        IconButton(
                            onClick = { onTargetInputChange("") },
                            modifier = Modifier.minimumInteractiveComponentSize()
                        ) {
                            Icon(
                                imageVector = Icons.Filled.Close,
                                contentDescription = "Hapus target",
                                tint = colorScheme.onSurfaceVariant,
                                modifier = Modifier.size(18.dp)
                            )
                        }
                    }
                },
                supportingText = {
                    Text(
                        text = "Jika diisi, baris `target: ${state.targetInput.trim().ifEmpty { "workspace/contoh.txt" }}` otomatis disertakan di inbox_prompt.txt.",
                        style = MaterialTheme.typography.labelSmall,
                        color = colorScheme.onSurfaceVariant
                    )
                },
                textStyle = MaterialTheme.typography.bodyMedium.copy(
                    fontFamily = JetBrainsMonoFontFamily,
                    fontSize = 13.sp
                ),
                singleLine = true,
                shape = RoundedCornerShape(14.dp),
                colors = OutlinedTextFieldDefaults.colors(
                    focusedBorderColor = colorScheme.primary,
                    unfocusedBorderColor = colorScheme.outline.copy(alpha = 0.7f),
                    focusedContainerColor = colorScheme.surfaceVariant.copy(alpha = 0.3f),
                    unfocusedContainerColor = colorScheme.surfaceVariant.copy(alpha = 0.2f)
                )
            )

            FlowRow(
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalArrangement = Arrangement.spacedBy(6.dp)
            ) {
                FilterChip(
                    selected = state.syncPromptForClaude,
                    onClick = { onToggleSyncPromptForClaude(!state.syncPromptForClaude) },
                    label = {
                        Text(
                            text = "Sinkronkan prompt_for_claude.txt",
                            style = MaterialTheme.typography.labelMedium
                        )
                    },
                    modifier = Modifier.minimumInteractiveComponentSize(),
                    colors = FilterChipDefaults.filterChipColors(
                        selectedContainerColor = colorScheme.primaryContainer,
                        selectedLabelColor = colorScheme.onPrimaryContainer
                    )
                )
                FilterChip(
                    selected = state.copyAsBridgeCommand,
                    onClick = { onToggleCopyAsBridgeCommand(!state.copyAsBridgeCommand) },
                    label = {
                        Text(
                            text = "Salin sebagai perintah bridge.py",
                            style = MaterialTheme.typography.labelMedium
                        )
                    },
                    modifier = Modifier.minimumInteractiveComponentSize(),
                    colors = FilterChipDefaults.filterChipColors(
                        selectedContainerColor = colorScheme.secondaryContainer,
                        selectedLabelColor = colorScheme.onSecondaryContainer
                    )
                )
            }

            FlowRow(
                horizontalArrangement = Arrangement.spacedBy(10.dp),
                verticalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                Button(
                    onClick = onSavePromptClick,
                    enabled = !state.isSavingPrompt,
                    modifier = Modifier
                        .minimumInteractiveComponentSize()
                        .testTag("save_prompt_button"),
                    shape = RoundedCornerShape(12.dp),
                    colors = ButtonDefaults.buttonColors(
                        containerColor = colorScheme.primary,
                        contentColor = colorScheme.onPrimary
                    )
                ) {
                    if (state.isSavingPrompt) {
                        CircularProgressIndicator(
                            modifier = Modifier.size(18.dp),
                            strokeWidth = 2.dp,
                            color = colorScheme.onPrimary
                        )
                    } else {
                        Icon(
                            imageVector = Icons.AutoMirrored.Filled.Send,
                            contentDescription = null,
                            modifier = Modifier.size(18.dp)
                        )
                    }
                    Spacer(modifier = Modifier.width(8.dp))
                    Text(
                        text = stringResource(R.string.action_save_prompt),
                        style = MaterialTheme.typography.titleSmall
                    )
                }

                OutlinedButton(
                    onClick = {
                        val trimmed = state.promptInput.trim()
                        if (trimmed.isEmpty()) {
                            onPromptError("Belum ada teks prompt untuk disalin.")
                        } else {
                            val payload = if (state.copyAsBridgeCommand) {
                                GuidedBridgeStorageReader.formatBridgePrepareCommand(trimmed, state.targetInput)
                            } else {
                                GuidedBridgeStorageReader.buildInboxPromptPayload(trimmed, state.targetInput)
                            }
                            clipboardManager.setText(AnnotatedString(payload))
                            onPromptCopied(
                                if (state.copyAsBridgeCommand) {
                                    "Perintah bridge.py prepare disalin ke clipboard."
                                } else {
                                    "Teks prompt disalin ke clipboard."
                                }
                            )
                        }
                    },
                    modifier = Modifier
                        .minimumInteractiveComponentSize()
                        .testTag("copy_prompt_button"),
                    shape = RoundedCornerShape(12.dp),
                    border = BorderStroke(1.dp, colorScheme.outline)
                ) {
                    Icon(
                        imageVector = Icons.Filled.ContentCopy,
                        contentDescription = null,
                        tint = colorScheme.primary,
                        modifier = Modifier.size(18.dp)
                    )
                    Spacer(modifier = Modifier.width(8.dp))
                    Text(
                        text = stringResource(R.string.action_copy_command),
                        style = MaterialTheme.typography.titleSmall,
                        color = colorScheme.onSurface
                    )
                }
            }

            if (state.isWaitingBridgeExecution) {
                Surface(
                    shape = RoundedCornerShape(12.dp),
                    color = colorScheme.tertiaryContainer.copy(alpha = 0.5f),
                    border = BorderStroke(1.dp, colorScheme.tertiary.copy(alpha = 0.55f)),
                    modifier = Modifier.testTag("waiting_execution_banner")
                ) {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(horizontal = 12.dp, vertical = 10.dp),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(10.dp)
                    ) {
                        CircularProgressIndicator(
                            modifier = Modifier.size(16.dp),
                            strokeWidth = 2.dp,
                            color = colorScheme.tertiary
                        )
                        Text(
                            text = stringResource(R.string.status_waiting_bridge),
                            style = MaterialTheme.typography.titleSmall,
                            color = colorScheme.onSurface
                        )
                    }
                }
            }

            if (!hasStoragePermission) {
                Text(
                    text = "Catatan: Kirim / Simpan Perintah membutuhkan izin akses penyimpanan terlebih dahulu.",
                    style = MaterialTheme.typography.labelMedium,
                    color = colorScheme.error
                )
            }

            val feedback = state.promptActionFeedback
            if (!feedback.isNullOrBlank()) {
                val feedbackColor = if (state.promptActionIsError) colorScheme.error else colorScheme.secondary
                val feedbackContainer = if (state.promptActionIsError) {
                    colorScheme.errorContainer.copy(alpha = 0.55f)
                } else {
                    colorScheme.secondaryContainer.copy(alpha = 0.5f)
                }
                Surface(
                    shape = RoundedCornerShape(10.dp),
                    color = feedbackContainer,
                    border = BorderStroke(1.dp, feedbackColor.copy(alpha = 0.45f)),
                    modifier = Modifier.testTag("prompt_save_status")
                ) {
                    Text(
                        text = feedback,
                        style = MaterialTheme.typography.labelMedium,
                        color = colorScheme.onSurface,
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(horizontal = 12.dp, vertical = 8.dp)
                    )
                }
            }
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun ResponseOutputCard(
    state: GuidedBridgeState,
    onRefreshClick: () -> Unit,
    onToggleAutoRefresh: (Boolean) -> Unit,
    onCopyResponseClick: () -> Unit,
    onClearResponseClick: () -> Unit
) {
    val colorScheme = MaterialTheme.colorScheme
    @Suppress("DEPRECATION")
    val clipboardManager = LocalClipboardManager.current
    val displayedResponse = if (state.isResponseViewCleared) {
        ""
    } else {
        state.responseText
    }
    val hasDisplayableContent = displayedResponse.isNotBlank()

    Card(
        shape = RoundedCornerShape(18.dp),
        border = BorderStroke(1.dp, colorScheme.secondary.copy(alpha = 0.45f)),
        colors = CardDefaults.cardColors(containerColor = colorScheme.surface),
        modifier = Modifier.testTag("response_panel")
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp)
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Row(
                    modifier = Modifier.weight(1f),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    Icon(
                        imageVector = Icons.Filled.Forum,
                        contentDescription = stringResource(R.string.title_response_panel),
                        tint = colorScheme.secondary,
                        modifier = Modifier.size(20.dp)
                    )
                    Column {
                        Text(
                            text = stringResource(R.string.title_response_panel),
                            style = MaterialTheme.typography.titleMedium,
                            color = colorScheme.onSurface
                        )
                        Text(
                            text = "Sumber: ${state.responseSourceFile} • Update: ${state.responseLastUpdated}",
                            style = MaterialTheme.typography.labelSmall,
                            color = colorScheme.onSurfaceVariant,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis
                        )
                    }
                }

                IconButton(
                    onClick = onRefreshClick,
                    enabled = !state.isRefreshing,
                    modifier = Modifier
                        .minimumInteractiveComponentSize()
                        .testTag("response_refresh_button")
                ) {
                    if (state.isRefreshing) {
                        CircularProgressIndicator(
                            modifier = Modifier.size(18.dp),
                            strokeWidth = 2.dp,
                            color = colorScheme.primary
                        )
                    } else {
                        Icon(
                            imageVector = Icons.Filled.Refresh,
                            contentDescription = stringResource(R.string.action_refresh),
                            tint = colorScheme.primary
                        )
                    }
                }
            }

            FlowRow(
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalArrangement = Arrangement.spacedBy(6.dp)
            ) {
                FilterChip(
                    selected = state.autoRefreshEnabled,
                    onClick = { onToggleAutoRefresh(!state.autoRefreshEnabled) },
                    leadingIcon = {
                        Icon(
                            imageVector = Icons.Filled.Autorenew,
                            contentDescription = null,
                            modifier = Modifier.size(16.dp)
                        )
                    },
                    label = {
                        Text(
                            text = if (state.autoRefreshEnabled) {
                                "${stringResource(R.string.label_auto_refresh)} • Aktif"
                            } else {
                                "${stringResource(R.string.label_auto_refresh)} • Jeda"
                            },
                            style = MaterialTheme.typography.labelMedium
                        )
                    },
                    modifier = Modifier
                        .minimumInteractiveComponentSize()
                        .testTag("auto_refresh_toggle_chip"),
                    colors = FilterChipDefaults.filterChipColors(
                        selectedContainerColor = colorScheme.secondaryContainer,
                        selectedLabelColor = colorScheme.onSecondaryContainer
                    )
                )

                if (state.isWaitingBridgeExecution) {
                    StatusBadgePill(
                        text = stringResource(R.string.status_waiting_bridge),
                        containerColor = colorScheme.tertiaryContainer,
                        contentColor = colorScheme.tertiary,
                        leadingDot = true,
                        dotColor = colorScheme.tertiary
                    )
                }
            }

            Box(
                modifier = Modifier
                    .fillMaxWidth()
                    .heightIn(min = 110.dp)
                    .clip(RoundedCornerShape(12.dp))
                    .background(colorScheme.surfaceVariant.copy(alpha = 0.6f))
                    .border(
                        width = 1.dp,
                        color = colorScheme.outline.copy(alpha = 0.5f),
                        shape = RoundedCornerShape(12.dp)
                    )
                    .padding(14.dp)
            ) {
                if (hasDisplayableContent) {
                    SelectionContainer {
                        Text(
                            text = displayedResponse,
                            style = MaterialTheme.typography.bodyMedium.copy(
                                fontFamily = JetBrainsMonoFontFamily,
                                fontSize = 12.sp,
                                lineHeight = 19.sp
                            ),
                            color = colorScheme.onSurface,
                            modifier = Modifier.horizontalScroll(rememberScrollState())
                        )
                    }
                } else {
                    Text(
                        text = if (state.isResponseViewCleared) {
                            "Tampilan jawaban dibersihkan. Tekan Refresh untuk membaca ulang response.md / state.json / session_log.md."
                        } else {
                            "Belum ada jawaban di ${state.bridgeDirectoryPath}/response.md, state.json, maupun session_log.md. Kirim perintah atau jalankan bridge.py di Termux."
                        },
                        style = MaterialTheme.typography.bodyMedium,
                        color = colorScheme.onSurfaceVariant
                    )
                }
            }

            FlowRow(
                horizontalArrangement = Arrangement.spacedBy(10.dp),
                verticalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                OutlinedButton(
                    onClick = onRefreshClick,
                    enabled = !state.isRefreshing,
                    modifier = Modifier
                        .minimumInteractiveComponentSize()
                        .testTag("response_refresh_label_button"),
                    shape = RoundedCornerShape(12.dp),
                    border = BorderStroke(1.dp, colorScheme.primary.copy(alpha = 0.6f))
                ) {
                    Icon(
                        imageVector = Icons.Filled.Refresh,
                        contentDescription = null,
                        tint = colorScheme.primary,
                        modifier = Modifier.size(18.dp)
                    )
                    Spacer(modifier = Modifier.width(6.dp))
                    Text(
                        text = stringResource(R.string.action_refresh),
                        style = MaterialTheme.typography.titleSmall,
                        color = colorScheme.onSurface
                    )
                }

                Button(
                    onClick = {
                        if (hasDisplayableContent) {
                            clipboardManager.setText(AnnotatedString(displayedResponse))
                            onCopyResponseClick()
                        }
                    },
                    enabled = hasDisplayableContent,
                    modifier = Modifier
                        .minimumInteractiveComponentSize()
                        .testTag("copy_response_button"),
                    shape = RoundedCornerShape(12.dp),
                    colors = ButtonDefaults.buttonColors(
                        containerColor = colorScheme.secondary,
                        contentColor = colorScheme.onSecondary
                    )
                ) {
                    Icon(
                        imageVector = Icons.Filled.ContentCopy,
                        contentDescription = null,
                        modifier = Modifier.size(18.dp)
                    )
                    Spacer(modifier = Modifier.width(8.dp))
                    Text(
                        text = stringResource(R.string.action_copy_response),
                        style = MaterialTheme.typography.titleSmall
                    )
                }

                OutlinedButton(
                    onClick = onClearResponseClick,
                    enabled = hasDisplayableContent,
                    modifier = Modifier
                        .minimumInteractiveComponentSize()
                        .testTag("clear_response_view_button"),
                    shape = RoundedCornerShape(12.dp),
                    border = BorderStroke(1.dp, colorScheme.outline)
                ) {
                    Icon(
                        imageVector = Icons.Filled.ClearAll,
                        contentDescription = null,
                        tint = colorScheme.onSurfaceVariant,
                        modifier = Modifier.size(18.dp)
                    )
                    Spacer(modifier = Modifier.width(8.dp))
                    Text(
                        text = stringResource(R.string.action_clear_view),
                        style = MaterialTheme.typography.titleSmall,
                        color = colorScheme.onSurface
                    )
                }
            }

            val responseFeedback = state.responseActionFeedback
            if (!responseFeedback.isNullOrBlank()) {
                Text(
                    text = responseFeedback,
                    style = MaterialTheme.typography.labelMedium,
                    color = if (state.isWaitingBridgeExecution) colorScheme.tertiary else colorScheme.secondary
                )
            }
        }
    }
}

@Composable
private fun StatusBadgePill(
    text: String,
    containerColor: Color,
    contentColor: Color,
    icon: ImageVector? = null,
    leadingDot: Boolean = false,
    dotColor: Color = contentColor
) {
    Surface(
        shape = RoundedCornerShape(10.dp),
        color = containerColor,
        border = BorderStroke(1.dp, contentColor.copy(alpha = 0.25f))
    ) {
        Row(
            modifier = Modifier.padding(horizontal = 10.dp, vertical = 6.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(6.dp)
        ) {
            if (leadingDot) {
                Box(
                    modifier = Modifier
                        .size(8.dp)
                        .clip(CircleShape)
                        .background(dotColor)
                )
            } else if (icon != null) {
                Icon(
                    imageVector = icon,
                    contentDescription = null,
                    tint = contentColor,
                    modifier = Modifier.size(14.dp)
                )
            }
            Text(
                text = text,
                style = MaterialTheme.typography.labelMedium,
                color = contentColor,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis
            )
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun ConnectionFallbackBanner(
    state: GuidedBridgeState,
    hasStoragePermission: Boolean,
    onGrantPermissionClick: () -> Unit,
    onOpenSettingsClick: () -> Unit,
    onToggleMockFallback: (Boolean) -> Unit
) {
    val colorScheme = MaterialTheme.colorScheme
    val isMock = state.dataSourceStatus == DataSourceStatus.MOCK
    val accentColor = if (isMock) colorScheme.tertiary else colorScheme.error
    val containerColor = if (isMock) colorScheme.tertiaryContainer else colorScheme.errorContainer
    val title = when {
        !hasStoragePermission -> "Izin Akses Penyimpanan Diperlukan"
        isMock -> "Mode Mock Fallback (Bukan Data Aktual)"
        else -> "Menunggu Sinkronisasi Termux Bridge"
    }

    Card(
        shape = RoundedCornerShape(16.dp),
        border = BorderStroke(1.dp, accentColor.copy(alpha = 0.5f)),
        colors = CardDefaults.cardColors(containerColor = containerColor.copy(alpha = 0.45f))
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp)
        ) {
            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(10.dp)
            ) {
                Icon(
                    imageVector = if (!hasStoragePermission) Icons.Filled.FolderOff else Icons.Filled.Warning,
                    contentDescription = title,
                    tint = accentColor,
                    modifier = Modifier.size(22.dp)
                )
                Text(
                    text = title,
                    style = MaterialTheme.typography.titleMedium,
                    color = colorScheme.onSurface
                )
            }

            Text(
                text = state.statusDetail,
                style = MaterialTheme.typography.bodyMedium,
                color = colorScheme.onSurfaceVariant
            )

            if (hasStoragePermission && !isMock) {
                Surface(
                    shape = RoundedCornerShape(10.dp),
                    color = colorScheme.surface.copy(alpha = 0.85f),
                    border = BorderStroke(1.dp, colorScheme.outline.copy(alpha = 0.5f))
                ) {
                    Text(
                        text = "Termux: python3 bridge.py prepare \"Update file\" workspace/contoh.txt",
                        style = MaterialTheme.typography.labelMedium,
                        color = colorScheme.primary,
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(horizontal = 12.dp, vertical = 8.dp)
                    )
                }
            }

            FlowRow(
                horizontalArrangement = Arrangement.spacedBy(10.dp),
                verticalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                if (!hasStoragePermission) {
                    Button(
                        onClick = onGrantPermissionClick,
                        modifier = Modifier
                            .minimumInteractiveComponentSize()
                            .testTag("grant_permission_button"),
                        shape = RoundedCornerShape(12.dp),
                        colors = ButtonDefaults.buttonColors(
                            containerColor = colorScheme.primary,
                            contentColor = colorScheme.onPrimary
                        )
                    ) {
                        Icon(
                            imageVector = Icons.Filled.Security,
                            contentDescription = null,
                            modifier = Modifier.size(18.dp)
                        )
                        Spacer(modifier = Modifier.width(8.dp))
                        Text(text = stringResource(R.string.action_grant_permission))
                    }

                    OutlinedButton(
                        onClick = onOpenSettingsClick,
                        modifier = Modifier
                            .minimumInteractiveComponentSize()
                            .testTag("open_permission_settings_button"),
                        shape = RoundedCornerShape(12.dp),
                        border = BorderStroke(1.dp, accentColor.copy(alpha = 0.6f))
                    ) {
                        Icon(
                            imageVector = Icons.Filled.Settings,
                            contentDescription = null,
                            tint = accentColor,
                            modifier = Modifier.size(18.dp)
                        )
                        Spacer(modifier = Modifier.width(8.dp))
                        Text(
                            text = "Setelan Aplikasi",
                            color = colorScheme.onSurface
                        )
                    }
                }

                OutlinedButton(
                    onClick = { onToggleMockFallback(!state.showMockPreview) },
                    modifier = Modifier
                        .minimumInteractiveComponentSize()
                        .testTag("toggle_mock_button"),
                    shape = RoundedCornerShape(12.dp),
                    border = BorderStroke(1.dp, accentColor.copy(alpha = 0.6f))
                ) {
                    Icon(
                        imageVector = Icons.Filled.Visibility,
                        contentDescription = null,
                        tint = accentColor,
                        modifier = Modifier.size(18.dp)
                    )
                    Spacer(modifier = Modifier.width(8.dp))
                    Text(
                        text = if (state.showMockPreview) {
                            stringResource(R.string.action_show_disconnected)
                        } else {
                            stringResource(R.string.action_use_mock)
                        },
                        color = colorScheme.onSurface
                    )
                }
            }
        }
    }
}

@Composable
private fun TelemetrySummarySection(
    state: GuidedBridgeState,
    isWide: Boolean
) {
    val colorScheme = MaterialTheme.colorScheme
    Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
        if (isWide) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(12.dp)
            ) {
                TelemetryMetricCard(
                    title = stringResource(R.string.label_last_step),
                    value = state.lastStep,
                    subtitle = "Decision: ${state.decisionStatus}",
                    icon = Icons.Filled.Terminal,
                    accent = colorScheme.primary,
                    modifier = Modifier.weight(1f)
                )
                TelemetryMetricCard(
                    title = stringResource(R.string.label_approval_id),
                    value = state.approvalId,
                    subtitle = "Updated: ${state.updatedAt}",
                    icon = Icons.Outlined.Key,
                    accent = colorScheme.secondary,
                    useMonospaceValue = true,
                    copyable = true,
                    modifier = Modifier.weight(1f)
                )
            }
        } else {
            TelemetryMetricCard(
                title = stringResource(R.string.label_last_step),
                value = state.lastStep,
                subtitle = "Decision: ${state.decisionStatus}",
                icon = Icons.Filled.Terminal,
                accent = colorScheme.primary,
                modifier = Modifier.fillMaxWidth()
            )
            TelemetryMetricCard(
                title = stringResource(R.string.label_approval_id),
                value = state.approvalId,
                subtitle = "Updated: ${state.updatedAt}",
                icon = Icons.Outlined.Key,
                accent = colorScheme.secondary,
                useMonospaceValue = true,
                copyable = true,
                modifier = Modifier.fillMaxWidth()
            )
        }

        Card(
            shape = RoundedCornerShape(16.dp),
            border = BorderStroke(1.dp, colorScheme.outline.copy(alpha = 0.6f)),
            colors = CardDefaults.cardColors(containerColor = colorScheme.surface)
        ) {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(16.dp),
                verticalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    Icon(
                        imageVector = Icons.Outlined.Description,
                        contentDescription = null,
                        tint = colorScheme.primary,
                        modifier = Modifier.size(18.dp)
                    )
                    Text(
                        text = stringResource(R.string.label_task_summary),
                        style = MaterialTheme.typography.titleSmall,
                        color = colorScheme.onSurfaceVariant
                    )
                }
                SelectionContainer {
                    Text(
                        text = state.taskSummary,
                        style = MaterialTheme.typography.bodyLarge,
                        color = colorScheme.onSurface
                    )
                }
            }
        }
    }
}

@Composable
private fun TelemetryMetricCard(
    title: String,
    value: String,
    subtitle: String,
    icon: ImageVector,
    accent: Color,
    useMonospaceValue: Boolean = false,
    copyable: Boolean = false,
    modifier: Modifier = Modifier
) {
    val colorScheme = MaterialTheme.colorScheme
    @Suppress("DEPRECATION")
    val clipboardManager = LocalClipboardManager.current
    var copiedIndicator by remember(value) { mutableStateOf(false) }

    Card(
        modifier = modifier,
        shape = RoundedCornerShape(16.dp),
        border = BorderStroke(1.dp, colorScheme.outline.copy(alpha = 0.6f)),
        colors = CardDefaults.cardColors(containerColor = colorScheme.surface)
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween
            ) {
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    Box(
                        modifier = Modifier
                            .size(28.dp)
                            .clip(RoundedCornerShape(8.dp))
                            .background(accent.copy(alpha = 0.15f)),
                        contentAlignment = Alignment.Center
                    ) {
                        Icon(
                            imageVector = icon,
                            contentDescription = title,
                            tint = accent,
                            modifier = Modifier.size(16.dp)
                        )
                    }
                    Text(
                        text = title,
                        style = MaterialTheme.typography.titleSmall,
                        color = colorScheme.onSurfaceVariant
                    )
                }

                if (copyable && value.isNotBlank() && value != "—" && value != "NONE") {
                    IconButton(
                        onClick = {
                            clipboardManager.setText(AnnotatedString(value))
                            copiedIndicator = true
                        },
                        modifier = Modifier
                            .minimumInteractiveComponentSize()
                            .testTag("copy_approval_id_button")
                    ) {
                        Icon(
                            imageVector = if (copiedIndicator) Icons.Filled.CheckCircle else Icons.Filled.ContentCopy,
                            contentDescription = "Copy $title",
                            tint = if (copiedIndicator) colorScheme.secondary else colorScheme.onSurfaceVariant,
                            modifier = Modifier.size(18.dp)
                        )
                    }
                }
            }

            SelectionContainer {
                Text(
                    text = value,
                    style = if (useMonospaceValue) {
                        MaterialTheme.typography.titleMedium.copy(
                            fontFamily = JetBrainsMonoFontFamily,
                            fontWeight = FontWeight.Bold
                        )
                    } else {
                        MaterialTheme.typography.titleLarge
                    },
                    color = colorScheme.onSurface
                )
            }

            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(6.dp)
            ) {
                Icon(
                    imageVector = Icons.Outlined.Schedule,
                    contentDescription = null,
                    tint = colorScheme.onSurfaceVariant,
                    modifier = Modifier.size(14.dp)
                )
                Text(
                    text = subtitle,
                    style = MaterialTheme.typography.labelMedium,
                    color = colorScheme.onSurfaceVariant,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis
                )
            }
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun MainToolLayersSection(layers: List<ToolLayerDescriptor>) {
    val colorScheme = MaterialTheme.colorScheme
    Card(
        shape = RoundedCornerShape(16.dp),
        border = BorderStroke(1.dp, colorScheme.outline.copy(alpha = 0.6f)),
        colors = CardDefaults.cardColors(containerColor = colorScheme.surface),
        modifier = Modifier.testTag("main_layers_card")
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp)
        ) {
            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                Icon(
                    imageVector = Icons.Filled.Layers,
                    contentDescription = "Layer Utama Tool AAZ",
                    tint = colorScheme.primary,
                    modifier = Modifier.size(20.dp)
                )
                Text(
                    text = "Layer Utama & Arsitektur Tool AAZ",
                    style = MaterialTheme.typography.titleMedium,
                    color = colorScheme.onSurface
                )
            }

            layers.forEachIndexed { index, layer ->
                val accent = when (index) {
                    0 -> colorScheme.primary
                    1 -> colorScheme.secondary
                    else -> colorScheme.tertiary
                }
                Surface(
                    shape = RoundedCornerShape(12.dp),
                    color = colorScheme.surfaceVariant.copy(alpha = 0.45f),
                    border = BorderStroke(1.dp, accent.copy(alpha = 0.35f))
                ) {
                    Column(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(12.dp),
                        verticalArrangement = Arrangement.spacedBy(8.dp)
                    ) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            Column(modifier = Modifier.weight(1f)) {
                                Text(
                                    text = layer.title,
                                    style = MaterialTheme.typography.titleSmall,
                                    color = colorScheme.onSurface
                                )
                                Text(
                                    text = layer.roleLabel,
                                    style = MaterialTheme.typography.labelSmall,
                                    color = accent
                                )
                            }
                            Spacer(modifier = Modifier.width(8.dp))
                            Surface(
                                shape = RoundedCornerShape(8.dp),
                                color = accent.copy(alpha = 0.14f)
                            ) {
                                Text(
                                    text = layer.statusBadge,
                                    style = MaterialTheme.typography.labelSmall,
                                    color = accent,
                                    modifier = Modifier.padding(horizontal = 8.dp, vertical = 4.dp)
                                )
                            }
                        }

                        Text(
                            text = layer.description,
                            style = MaterialTheme.typography.bodyMedium,
                            color = colorScheme.onSurfaceVariant
                        )

                        FlowRow(
                            horizontalArrangement = Arrangement.spacedBy(6.dp),
                            verticalArrangement = Arrangement.spacedBy(6.dp)
                        ) {
                            layer.entryPoints.forEach { entry ->
                                Surface(
                                    shape = RoundedCornerShape(8.dp),
                                    color = colorScheme.surface.copy(alpha = 0.9f),
                                    border = BorderStroke(1.dp, colorScheme.outline.copy(alpha = 0.4f))
                                ) {
                                    Text(
                                        text = entry,
                                        style = MaterialTheme.typography.labelSmall,
                                        color = colorScheme.onSurface,
                                        modifier = Modifier.padding(horizontal = 8.dp, vertical = 4.dp)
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

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun TargetFilesAndArtifactsCard(
    state: GuidedBridgeState,
    onOpenArtifactTab: (ArtifactTab) -> Unit
) {
    val colorScheme = MaterialTheme.colorScheme
    Card(
        shape = RoundedCornerShape(16.dp),
        border = BorderStroke(1.dp, colorScheme.outline.copy(alpha = 0.6f)),
        colors = CardDefaults.cardColors(containerColor = colorScheme.surface)
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp)
        ) {
            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                Icon(
                    imageVector = Icons.Filled.AccountTree,
                    contentDescription = null,
                    tint = colorScheme.secondary,
                    modifier = Modifier.size(18.dp)
                )
                Text(
                    text = "Kode & Artefak yang Dijalankan Tool",
                    style = MaterialTheme.typography.titleMedium,
                    color = colorScheme.onSurface
                )
            }

            if (state.targetFiles.isNotEmpty()) {
                Text(
                    text = "Target Workspace Aktif",
                    style = MaterialTheme.typography.titleSmall,
                    color = colorScheme.onSurfaceVariant
                )
                FlowRow(
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    state.targetFiles.forEach { target ->
                        Surface(
                            shape = RoundedCornerShape(8.dp),
                            color = colorScheme.primaryContainer.copy(alpha = 0.55f),
                            border = BorderStroke(1.dp, colorScheme.primary.copy(alpha = 0.35f))
                        ) {
                            Text(
                                text = target,
                                style = MaterialTheme.typography.labelMedium,
                                color = colorScheme.onPrimaryContainer,
                                modifier = Modifier.padding(horizontal = 10.dp, vertical = 6.dp)
                            )
                        }
                    }
                }
            } else {
                Text(
                    text = "No target paths reported in state.json (all bridge.py edits remain confined to workspace/).",
                    style = MaterialTheme.typography.bodyMedium,
                    color = colorScheme.onSurfaceVariant
                )
            }

            Text(
                text = "Skrip & Direktori Proyek Tool",
                style = MaterialTheme.typography.titleSmall,
                color = colorScheme.onSurfaceVariant
            )
            FlowRow(
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                state.executedToolScripts.forEach { scriptPath ->
                    Surface(
                        shape = RoundedCornerShape(8.dp),
                        color = colorScheme.surfaceVariant.copy(alpha = 0.7f),
                        border = BorderStroke(1.dp, colorScheme.outline.copy(alpha = 0.45f))
                    ) {
                        Text(
                            text = scriptPath,
                            style = MaterialTheme.typography.labelSmall,
                            color = colorScheme.onSurface,
                            modifier = Modifier.padding(horizontal = 10.dp, vertical = 6.dp)
                        )
                    }
                }
            }

            HorizontalDivider(color = colorScheme.outline.copy(alpha = 0.4f))

            Text(
                text = "${stringResource(R.string.label_artifacts)} (Ketuk untuk pratinjau)",
                style = MaterialTheme.typography.titleSmall,
                color = colorScheme.onSurfaceVariant
            )
            FlowRow(
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                state.artifacts.forEach { artifact ->
                    val targetTab = when (artifact.fileName) {
                        GuidedBridgeConstants.FILE_RESPONSE_MD,
                        GuidedBridgeConstants.FILE_LATEST_ANSWER -> ArtifactTab.RESPONSE
                        GuidedBridgeConstants.FILE_SESSION_LOG -> ArtifactTab.SESSION_LOG
                        GuidedBridgeConstants.FILE_LATEST_PATCH -> ArtifactTab.LATEST_PATCH
                        GuidedBridgeConstants.FILE_PROMPT_CLAUDE,
                        GuidedBridgeConstants.FILE_INBOX_PROMPT -> ArtifactTab.PROMPT_FOR_CLAUDE
                        GuidedBridgeConstants.FILE_STATE_JSON -> ArtifactTab.STATE_JSON
                        else -> null
                    }
                    val chipColor = if (artifact.exists) colorScheme.secondary else colorScheme.onSurfaceVariant
                    val bgColor = if (artifact.exists) {
                        colorScheme.secondaryContainer.copy(alpha = 0.4f)
                    } else {
                        colorScheme.surfaceVariant.copy(alpha = 0.55f)
                    }
                    Surface(
                        shape = RoundedCornerShape(10.dp),
                        color = bgColor,
                        border = BorderStroke(1.dp, chipColor.copy(alpha = 0.3f)),
                        modifier = if (targetTab != null) {
                            Modifier
                                .minimumInteractiveComponentSize()
                                .clickable { onOpenArtifactTab(targetTab) }
                        } else {
                            Modifier
                        }
                    ) {
                        Row(
                            modifier = Modifier.padding(horizontal = 10.dp, vertical = 6.dp),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(6.dp)
                        ) {
                            Icon(
                                imageVector = if (artifact.exists) Icons.Filled.CheckCircle else Icons.Filled.Code,
                                contentDescription = null,
                                tint = chipColor,
                                modifier = Modifier.size(14.dp)
                            )
                            Text(
                                text = if (artifact.exists) {
                                    "${artifact.fileName} (${artifact.sizeBytes} B)"
                                } else {
                                    artifact.fileName
                                },
                                style = MaterialTheme.typography.labelSmall,
                                color = chipColor
                            )
                        }
                    }
                }

                val hasAndroidSrc = state.androidSrcFiles.isNotEmpty()
                val srcColor = if (hasAndroidSrc) colorScheme.primary else colorScheme.onSurfaceVariant
                val srcBg = if (hasAndroidSrc) {
                    colorScheme.primaryContainer.copy(alpha = 0.45f)
                } else {
                    colorScheme.surfaceVariant.copy(alpha = 0.55f)
                }
                Surface(
                    shape = RoundedCornerShape(10.dp),
                    color = srcBg,
                    border = BorderStroke(1.dp, srcColor.copy(alpha = 0.35f)),
                    modifier = Modifier
                        .minimumInteractiveComponentSize()
                        .clickable { onOpenArtifactTab(ArtifactTab.ANDROID_SRC) }
                        .testTag("artifact_android_src_chip")
                ) {
                    Row(
                        modifier = Modifier.padding(horizontal = 10.dp, vertical = 6.dp),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(6.dp)
                    ) {
                        Icon(
                            imageVector = Icons.Filled.Folder,
                            contentDescription = null,
                            tint = srcColor,
                            modifier = Modifier.size(14.dp)
                        )
                        Text(
                            text = "android_src/ (${state.androidSrcFiles.size} file)",
                            style = MaterialTheme.typography.labelSmall,
                            color = srcColor
                        )
                    }
                }
            }
        }
    }
}

@Composable
private fun ArtifactExcerptInspectorCard(
    state: GuidedBridgeState,
    selectedTab: ArtifactTab,
    selectedAndroidSrcIndex: Int,
    onSelectTab: (ArtifactTab) -> Unit,
    onSelectAndroidSrcIndex: (Int) -> Unit
) {
    val colorScheme = MaterialTheme.colorScheme
    val safeSrcIndex = selectedAndroidSrcIndex.coerceIn(
        0,
        (state.androidSrcFiles.size - 1).coerceAtLeast(0)
    )
    val activeSrcFile = state.androidSrcFiles.getOrNull(safeSrcIndex)

    Card(
        shape = RoundedCornerShape(16.dp),
        border = BorderStroke(1.dp, colorScheme.outline.copy(alpha = 0.6f)),
        colors = CardDefaults.cardColors(containerColor = colorScheme.surface)
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp)
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Text(
                    text = "Code & Artifact Inspector",
                    style = MaterialTheme.typography.titleMedium,
                    color = colorScheme.onSurface
                )
                Text(
                    text = when {
                        selectedTab == ArtifactTab.ANDROID_SRC && activeSrcFile != null -> activeSrcFile.relativePath
                        selectedTab == ArtifactTab.RESPONSE -> state.responseSourceFile
                        else -> selectedTab.fileName
                    },
                    style = MaterialTheme.typography.labelMedium,
                    color = colorScheme.primary,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis
                )
            }

            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .horizontalScroll(rememberScrollState()),
                horizontalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                ArtifactTab.entries.forEach { tab ->
                    val isSelected = tab == selectedTab
                    val labelText = if (tab == ArtifactTab.ANDROID_SRC) {
                        "android_src (${state.androidSrcFiles.size})"
                    } else {
                        tab.label
                    }
                    FilterChip(
                        selected = isSelected,
                        onClick = { onSelectTab(tab) },
                        label = {
                            Text(
                                text = labelText,
                                style = MaterialTheme.typography.titleSmall
                            )
                        },
                        modifier = Modifier
                            .minimumInteractiveComponentSize()
                            .testTag("tab_${tab.name.lowercase()}"),
                        colors = FilterChipDefaults.filterChipColors(
                            selectedContainerColor = colorScheme.primaryContainer,
                            selectedLabelColor = colorScheme.onPrimaryContainer
                        )
                    )
                }
            }

            if (selectedTab == ArtifactTab.ANDROID_SRC && state.androidSrcFiles.isNotEmpty()) {
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .horizontalScroll(rememberScrollState()),
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    state.androidSrcFiles.forEachIndexed { index, entry ->
                        val selected = index == safeSrcIndex
                        FilterChip(
                            selected = selected,
                            onClick = { onSelectAndroidSrcIndex(index) },
                            label = {
                                Text(
                                    text = "${entry.relativePath} (${entry.sizeBytes} B)",
                                    style = MaterialTheme.typography.labelSmall
                                )
                            },
                            modifier = Modifier.minimumInteractiveComponentSize(),
                            colors = FilterChipDefaults.filterChipColors(
                                selectedContainerColor = colorScheme.secondaryContainer,
                                selectedLabelColor = colorScheme.onSecondaryContainer
                            )
                        )
                    }
                }
            }

            Box(
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(12.dp))
                    .background(colorScheme.surfaceVariant.copy(alpha = 0.65f))
                    .border(
                        width = 1.dp,
                        color = colorScheme.outline.copy(alpha = 0.5f),
                        shape = RoundedCornerShape(12.dp)
                    )
                    .padding(14.dp)
            ) {
                Crossfade(
                    targetState = selectedTab to safeSrcIndex,
                    label = "artifact_tab_crossfade"
                ) { (activeTab, srcIdx) ->
                    val tabText = when (activeTab) {
                        ArtifactTab.RESPONSE -> state.responseText.ifBlank {
                            "Belum ada jawaban di response.md, latest_answer.txt, atau session_log.md."
                        }
                        ArtifactTab.SESSION_LOG -> state.sessionLogExcerpt
                        ArtifactTab.LATEST_PATCH -> state.latestPatchDiffExcerpt
                        ArtifactTab.PROMPT_FOR_CLAUDE -> state.promptForClaudeExcerpt
                        ArtifactTab.STATE_JSON -> state.rawStateJson
                        ArtifactTab.ANDROID_SRC -> {
                            state.androidSrcFiles.getOrNull(srcIdx)?.contentPreview
                                ?: "Belum ada snapshot berkas di ${state.bridgeDirectoryPath}/android_src/."
                        }
                    }
                    SelectionContainer {
                        if (activeTab == ArtifactTab.LATEST_PATCH) {
                            DiffHighlightedText(
                                diffText = tabText,
                                addColor = colorScheme.secondary,
                                removeColor = colorScheme.error,
                                hunkColor = colorScheme.primary,
                                defaultColor = colorScheme.onSurface
                            )
                        } else {
                            Text(
                                text = tabText.ifBlank { "No content available." },
                                style = MaterialTheme.typography.bodyMedium.copy(
                                    fontFamily = JetBrainsMonoFontFamily,
                                    fontSize = 12.sp,
                                    lineHeight = 18.sp
                                ),
                                color = colorScheme.onSurface,
                                modifier = Modifier.horizontalScroll(rememberScrollState())
                            )
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun DiffHighlightedText(
    diffText: String,
    addColor: Color,
    removeColor: Color,
    hunkColor: Color,
    defaultColor: Color
) {
    val styled = buildAnnotatedString {
        diffText.ifBlank { "No diff content available." }.lines().forEachIndexed { index, line ->
            if (index > 0) append("\n")
            val lineColor = when {
                line.startsWith("+") && !line.startsWith("+++") -> addColor
                line.startsWith("-") && !line.startsWith("---") -> removeColor
                line.startsWith("@@") || line.startsWith("diff ") -> hunkColor
                else -> defaultColor
            }
            withStyle(SpanStyle(color = lineColor)) {
                append(line)
            }
        }
    }
    Text(
        text = styled,
        style = MaterialTheme.typography.bodyMedium.copy(
            fontFamily = JetBrainsMonoFontFamily,
            fontSize = 12.sp,
            lineHeight = 18.sp
        ),
        modifier = Modifier.horizontalScroll(rememberScrollState())
    )
}

@Composable
private fun IpcConfigFooterCard(
    ipcConfig: IpcRuntimeConfig,
    bridgeDirPath: String,
    lastRefreshedAt: String
) {
    val colorScheme = MaterialTheme.colorScheme
    Card(
        shape = RoundedCornerShape(16.dp),
        border = BorderStroke(1.dp, colorScheme.outline.copy(alpha = 0.6f)),
        colors = CardDefaults.cardColors(containerColor = colorScheme.surface)
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp)
        ) {
            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                Icon(
                    imageVector = Icons.Outlined.Hub,
                    contentDescription = null,
                    tint = colorScheme.primary,
                    modifier = Modifier.size(18.dp)
                )
                Text(
                    text = stringResource(R.string.label_ipc_config),
                    style = MaterialTheme.typography.titleMedium,
                    color = colorScheme.onSurface
                )
            }

            IpcKeyValueRow(
                icon = Icons.Outlined.Tune,
                label = "Abstract Channel",
                value = ipcConfig.channelName
            )
            IpcKeyValueRow(
                icon = Icons.Outlined.Key,
                label = "UID Pin",
                value = if (ipcConfig.isUidPinEnabled) {
                    "${ipcConfig.uidPin} (Active)"
                } else {
                    "${ipcConfig.uidPin} (Disabled by default)"
                }
            )
            IpcKeyValueRow(
                icon = Icons.Outlined.Description,
                label = "Bridge Directory",
                value = bridgeDirPath
            )
            IpcKeyValueRow(
                icon = Icons.Outlined.Schedule,
                label = "Last Refreshed",
                value = lastRefreshedAt
            )
        }
    }
}

@Composable
private fun IpcKeyValueRow(
    icon: ImageVector,
    label: String,
    value: String
) {
    val colorScheme = MaterialTheme.colorScheme
    Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically
    ) {
        Row(
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(6.dp)
        ) {
            Icon(
                imageVector = icon,
                contentDescription = null,
                tint = colorScheme.onSurfaceVariant,
                modifier = Modifier.size(15.dp)
            )
            Text(
                text = label,
                style = MaterialTheme.typography.bodyMedium,
                color = colorScheme.onSurfaceVariant
            )
        }
        Spacer(modifier = Modifier.width(12.dp))
        Text(
            text = value,
            style = MaterialTheme.typography.labelMedium,
            color = colorScheme.onSurface,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis
        )
    }
}
