package org.agenticai.zero

import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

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
            hasPermission = false,
            alsoUpdatePromptForClaude = true,
            bridgeDirPath = "/nonexistent/guided_bridge"
        )
        assertFalse(saveResult.success)
    }

    @Test
    fun `saves inbox_prompt and prompt_for_claude and reads response_md with fallback`() {
        val tempDir = createTempDirCompat()
        try {
            val saveResult = GuidedBridgeStorageReader.savePromptToBridge(
                promptText = "Tambahkan baris keempat baris_keempat pada contoh.txt",
                hasPermission = true,
                alsoUpdatePromptForClaude = true,
                bridgeDirPath = tempDir.absolutePath
            )
            assertTrue(saveResult.success)
            assertEquals("Tambahkan baris keempat baris_keempat pada contoh.txt", File(tempDir, "inbox_prompt.txt").readText().trim())
            assertEquals("Tambahkan baris keempat baris_keempat pada contoh.txt", File(tempDir, "prompt_for_claude.txt").readText().trim())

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
            File(tempDir, "latest_answer.txt").writeText("Jawaban dari latest_answer.txt")

            val fallbackAnswerState = GuidedBridgeStorageReader.loadSnapshot(
                hasPermission = true,
                preferMockFallback = false,
                bridgeDirPath = tempDir.absolutePath
            )
            assertEquals(DataSourceStatus.LIVE, fallbackAnswerState.dataSourceStatus)
            assertEquals("Jawaban dari latest_answer.txt", fallbackAnswerState.responseText)
            assertEquals("latest_answer.txt (fallback)", fallbackAnswerState.responseSourceFile)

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

    private fun createTempDirCompat(): File {
        val dir = File(System.getProperty("java.io.tmpdir"), "aaz_bridge_test_${System.nanoTime()}")
        dir.mkdirs()
        return dir
    }
}
