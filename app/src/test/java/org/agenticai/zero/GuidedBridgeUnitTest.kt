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
    fun `missing permission returns disconnected read-only fallback with 3 tool layers`() {
        val state = GuidedBridgeStorageReader.loadSnapshot(
            hasPermission = false,
            preferMockFallback = false,
            bridgeDirPath = "/nonexistent/guided_bridge"
        )
        assertEquals(DataSourceStatus.DISCONNECTED, state.dataSourceStatus)
        assertTrue(state.isReadOnly)
        assertFalse(state.hasStoragePermission)
        assertEquals(3, state.toolLayers.size)
        assertEquals(GuidedBridgeConstants.DEFAULT_IPC_CHANNEL, state.ipcConfig.channelName)
        assertEquals(-1, state.ipcConfig.uidPin)
    }

    @Test
    fun `reads exact bridge_py 3-field state_json schema and infers target from diff`() {
        val tempDir = createTempDirCompat()
        try {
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
            File(tempDir, "latest_patch.diff").writeText("--- a/workspace/contoh.txt\n+++ b/workspace/contoh.txt\n+baris_keempat")
            File(tempDir, "prompt_for_claude.txt").writeText("Tambahkan baris keempat baris_keempat pada contoh.txt")

            val androidSrcSubdir = File(tempDir, "android_src/org/agenticai/zero")
            androidSrcSubdir.mkdirs()
            File(androidSrcSubdir, "MainActivity.kt").writeText("package org.agenticai.zero\nclass MainActivity")

            val state = GuidedBridgeStorageReader.loadSnapshot(
                hasPermission = true,
                preferMockFallback = false,
                bridgeDirPath = tempDir.absolutePath
            )
            assertEquals(DataSourceStatus.LIVE, state.dataSourceStatus)
            assertEquals("Step 5", state.lastStep)
            assertEquals("Tambahkan baris keempat baris_keempat pada contoh.txt", state.taskSummary)
            assertEquals("f2275ba5-1a65-45cb-ad1d-d6c29462584c", state.approvalId)
            assertEquals("APPLIED", state.decisionStatus)
            assertEquals(listOf("workspace/contoh.txt"), state.targetFiles)
            assertEquals(3, state.toolLayers.size)
            assertEquals(1, state.androidSrcFiles.size)
            assertEquals("org/agenticai/zero/MainActivity.kt", state.androidSrcFiles.first().relativePath)
            assertEquals(-1, state.ipcConfig.uidPin)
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
