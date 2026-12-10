package org.agenticai.zero

import java.io.File
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.test.StandardTestDispatcher
import kotlinx.coroutines.test.advanceUntilIdle
import kotlinx.coroutines.test.resetMain
import kotlinx.coroutines.test.runTest
import kotlinx.coroutines.test.setMain
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

@OptIn(ExperimentalCoroutinesApi::class)
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35])
class GuidedBridgeUnitTest {

    @Test
    fun `missing permission returns disconnected fallback and rejects prompt write safely`() {
        val state = GuidedBridgeStorageReader.loadSnapshot(
            hasPermission = false,
            preferMockFallback = false,
            bridgeDirPath = "/nonexistent/guided_bridge"
        )
        assertEquals(DataSourceStatus.DISCONNECTED, state.dataSourceStatus)
        assertTrue(state.isReadOnlyTelemetry)
        assertFalse(state.hasStoragePermission)
        assertEquals(3, state.toolLayers.size)

        val saveResult = GuidedBridgeStorageReader.savePromptToBridge(
            promptText = "Test prompt",
            targetText = "workspace/contoh.txt",
            hasPermission = false,
            alsoUpdatePromptForClaude = true,
            bridgeDirPath = "/nonexistent/guided_bridge"
        )
        assertFalse(saveResult.success)
    }

    @Test
    fun `writes optional target line to inbox_prompt and resolves response fallbacks`() {
        val tempDir = createTempDirCompat()
        try {
            val saveResult = GuidedBridgeStorageReader.savePromptToBridge(
                promptText = "Tambahkan baris keempat baris_keempat pada contoh.txt",
                targetText = "workspace/contoh.txt",
                hasPermission = true,
                alsoUpdatePromptForClaude = true,
                bridgeDirPath = tempDir.absolutePath
            )
            assertTrue(saveResult.success)
            assertTrue(saveResult.message.contains("Menunggu eksekusi jembatan AAZ..."))

            val expectedPayload = "Tambahkan baris keempat baris_keempat pada contoh.txt\ntarget: workspace/contoh.txt"
            assertEquals(expectedPayload, File(tempDir, "inbox_prompt.txt").readText().trim())
            assertEquals(expectedPayload, File(tempDir, "prompt_for_claude.txt").readText().trim())

            File(tempDir, "state.json").writeText(
                """
                {
                  "step": 5,
                  "last_task": "Tambahkan baris keempat baris_keempat pada contoh.txt",
                  "last_approval_id": "f2275ba5-1a65-45cb-ad1d-d6c29462584c"
                }
                """.trimIndent()
            )
            File(tempDir, "session_log.md").writeText("- applied patch via bridge.py apply --yes")

            // Fallback to state.json & session_log.md when response.md & latest_answer.txt are absent
            val stateAndLogFallback = GuidedBridgeStorageReader.loadSnapshot(
                hasPermission = true,
                preferMockFallback = false,
                bridgeDirPath = tempDir.absolutePath
            )
            assertEquals(DataSourceStatus.LIVE, stateAndLogFallback.dataSourceStatus)
            assertEquals("state.json & session_log.md (fallback)", stateAndLogFallback.responseSourceFile)
            assertTrue(stateAndLogFallback.responseText.contains("Step: Step 5"))
            assertTrue(stateAndLogFallback.responseText.contains("applied patch via bridge.py apply --yes"))

            // Fallback to latest_answer.txt when response.md is absent
            File(tempDir, "latest_answer.txt").writeText("Jawaban dari latest_answer.txt")
            val fallbackAnswerState = GuidedBridgeStorageReader.loadSnapshot(
                hasPermission = true,
                preferMockFallback = false,
                bridgeDirPath = tempDir.absolutePath
            )
            assertEquals("Jawaban dari latest_answer.txt", fallbackAnswerState.responseText)
            assertEquals("latest_answer.txt (fallback)", fallbackAnswerState.responseSourceFile)

            // Primary response.md takes precedence once available
            File(tempDir, "response.md").writeText("# Jawaban Utama\nBerhasil diterapkan.")
            val primaryResponseState = GuidedBridgeStorageReader.loadSnapshot(
                hasPermission = true,
                preferMockFallback = false,
                bridgeDirPath = tempDir.absolutePath
            )
            assertEquals("# Jawaban Utama\nBerhasil diterapkan.", primaryResponseState.responseText)
            assertEquals("response.md", primaryResponseState.responseSourceFile)
            assertEquals("Step 5", primaryResponseState.lastStep)
            assertEquals("f2275ba5-1a65-45cb-ad1d-d6c29462584c", primaryResponseState.approvalId)
        } finally {
            tempDir.deleteRecursively()
        }
    }

    @Test
    fun `viewmodel sets waiting state on submit and clears waiting when response arrives`() = runTest {
        val dispatcher = StandardTestDispatcher(testScheduler)
        Dispatchers.setMain(dispatcher)
        val tempDir = createTempDirCompat()
        try {
            val viewModel = GuidedBridgeViewModel(
                bridgeDirPath = tempDir.absolutePath,
                ioDispatcher = dispatcher
            )
            viewModel.updatePromptInput("Periksa status workspace")
            viewModel.updateTargetInput("workspace/contoh.txt")
            viewModel.savePrompt(hasPermission = true)
            advanceUntilIdle()

            val waitingState = viewModel.uiState.value
            assertTrue(waitingState.isWaitingBridgeExecution)
            assertTrue(waitingState.promptActionFeedback?.contains("Menunggu eksekusi jembatan AAZ...") == true)
            assertEquals(
                "Periksa status workspace\ntarget: workspace/contoh.txt",
                File(tempDir, "inbox_prompt.txt").readText().trim()
            )

            // Simulate Termux daemon producing response.md
            File(tempDir, "response.md").writeText("Eksekusi selesai oleh bridge.py")
            viewModel.refresh(hasPermission = true, isAutoRefresh = true)
            advanceUntilIdle()

            val completedState = viewModel.uiState.value
            assertFalse(completedState.isWaitingBridgeExecution)
            assertEquals("Eksekusi selesai oleh bridge.py", completedState.responseText)
            assertEquals("response.md", completedState.responseSourceFile)
        } finally {
            Dispatchers.resetMain()
            tempDir.deleteRecursively()
        }
    }

    private fun createTempDirCompat(): File {
        val dir = File(System.getProperty("java.io.tmpdir"), "aaz_bridge_test_${System.nanoTime()}")
        dir.mkdirs()
        return dir
    }
}
