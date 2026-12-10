package org.agenticai.zero

import java.io.File
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.test.StandardTestDispatcher
import kotlinx.coroutines.test.advanceTimeBy
import kotlinx.coroutines.test.advanceUntilIdle
import kotlinx.coroutines.test.resetMain
import kotlinx.coroutines.test.runCurrent
import kotlinx.coroutines.test.runTest
import kotlinx.coroutines.test.setMain
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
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
    fun `parsePlanSteps strips markdown fences, filters inactive or unknown agents, and caps at 5`() {
        val agents = StudioDefaults.defaultAgents().map {
            if (it.name == "Peneliti") it.copy(active = false) else it
        }
        val rawPlan = """
            Berikut rencananya:
            ```json
            {
              "steps": [
                {"agent": "Peneliti", "task": "Harus dibuang karena nonaktif"},
                {"agent": "AgenKhayalan", "task": "Harus dibuang karena tidak ada"},
                {"agent": "Perencana", "task": "Langkah 1"},
                {"agent": "Penulis", "task": "Langkah 2"},
                {"agent": "Pengkritik", "task": "Langkah 3"},
                {"agent": "Penulis", "task": "Langkah 4"},
                {"agent": "Pengkritik", "task": "Langkah 5"},
                {"agent": "Perencana", "task": "Langkah 6 harus terpotong"}
              ]
            }
            ```
        """.trimIndent()

        val parsed = StudioDefaults.parsePlanSteps(rawPlan, agents)
        assertEquals(5, parsed.size)
        assertEquals("Perencana", parsed[0].agent.name)
        assertEquals("Langkah 1", parsed[0].task)
        assertEquals("Pengkritik", parsed[4].agent.name)
        assertEquals("Langkah 5", parsed[4].task)

        val invalid = StudioDefaults.parsePlanSteps("bukan json sama sekali", agents)
        assertTrue(invalid.isEmpty())
    }

    @Test
    fun `writeInboxPromptAtomic and readSnapshot handle zero vs multi payload, events, and response`() {
        val tempDir = createTempDirCompat()
        try {
            val agents = StudioDefaults.defaultAgents()

            val noPerm = GuidedBridgeIpc.writeInboxPromptAtomic(
                bridgeDirPath = tempDir.absolutePath,
                mode = StudioMode.ZERO,
                goal = "Ringkas artikel",
                agents = agents,
                runId = "run-0",
                hasPermission = false
            )
            assertFalse(noPerm.success)

            val zeroRes = GuidedBridgeIpc.writeInboxPromptAtomic(
                bridgeDirPath = tempDir.absolutePath,
                mode = StudioMode.ZERO,
                goal = "Jelaskan arsitektur bridge",
                agents = agents,
                runId = "run-1",
                hasPermission = true
            )
            assertTrue(zeroRes.success)
            val inboxFile = File(tempDir, "inbox_prompt.txt")
            assertEquals("Jelaskan arsitektur bridge", inboxFile.readText().trim())
            assertFalse(File(tempDir, "inbox_prompt.txt.tmp").exists())

            val multiRes = GuidedBridgeIpc.writeInboxPromptAtomic(
                bridgeDirPath = tempDir.absolutePath,
                mode = StudioMode.MULTI,
                goal = "Buat ringkasan rilis",
                agents = agents,
                runId = "run-2",
                hasPermission = true
            )
            assertTrue(multiRes.success)
            val multiPayload = inboxFile.readText()
            assertTrue(multiPayload.contains("# run_id: run-2"))
            assertTrue(multiPayload.contains("# agents_json:"))
            assertTrue(multiPayload.contains("/multi Buat ringkasan rilis"))

            File(tempDir, "status.json").writeText(
                """{"status":"done","mode":"multi","step":"completed","ts":"2026-12-09T12:00:00Z","proxy":{"healthy":true}}"""
            )
            File(tempDir, "events.jsonl").writeText(
                listOf(
                    """{"ts":"2026-12-09T12:00:01Z","event":"agent_status","mode":"multi","detail":{"agent":"Perencana","status":"bekerja"}}""",
                    """{"ts":"2026-12-09T12:00:02Z","event":"step_chip","mode":"multi","detail":{"step":1,"agent":"Penulis","task":"Tulis","output":"Draf selesai","duration_ms":1200}}""",
                    """{"ts":"2026-12-09T12:00:03Z","event":"prompt_completed","mode":"multi","detail":{"elapsed_sec":1.5}}"""
                ).joinToString("\n") + "\n"
            )
            File(tempDir, "response.md").writeText(
                """
                # Hasil
                - Prompt: Buat ringkasan rilis
                - Mode: multi
                - Waktu: 1.5 dtk

                ## Jawaban
                Ringkasan rilis final siap digunakan.
                """.trimIndent()
            )

            val snap = GuidedBridgeIpc.readSnapshot(
                bridgeDirPath = tempDir.absolutePath,
                hasPermission = true,
                eventOffsetLines = 0
            )
            assertTrue(snap.available)
            assertEquals("done", snap.daemonStatus.status)
            assertEquals(3, snap.nextEventOffset)
            assertEquals(3, snap.newEvents.size)
            assertEquals("Ringkasan rilis final siap digunakan.", snap.responseText)
            assertFalse(snap.responseIsError)
        } finally {
            tempDir.deleteRecursively()
        }
    }

    @Test
    fun `viewmodel manages mode guard, custom agents, runGoal, stopExecution, and clearAll`() = runTest {
        val dispatcher = StandardTestDispatcher(testScheduler)
        Dispatchers.setMain(dispatcher)
        val tempDir = createTempDirCompat()
        try {
            val viewModel = GuidedBridgeViewModel(
                bridgeDirPath = tempDir.absolutePath,
                ioDispatcher = dispatcher
            )

            // Custom agent add & builtin deletion guard
            viewModel.updateNewAgentName("Auditor")
            viewModel.updateNewAgentRole("Memverifikasi kepatuhan standar.")
            viewModel.addCustomAgent()
            assertEquals(5, viewModel.uiState.value.agents.size)

            viewModel.deleteCustomAgent("builtin-perencana")
            assertEquals(5, viewModel.uiState.value.agents.size)
            assertTrue(viewModel.uiState.value.headerFeedback?.contains("Agen bawaan") == true)

            val customId = viewModel.uiState.value.agents.last().id
            viewModel.deleteCustomAgent(customId)
            assertEquals(4, viewModel.uiState.value.agents.size)

            // Start runGoal
            viewModel.updateGoalInput("Susun panduan ringkas")
            viewModel.runGoal(hasPermission = true)
            runCurrent()
            advanceTimeBy(50)
            runCurrent()

            assertTrue(viewModel.uiState.value.isRunning)
            assertTrue(File(tempDir, "inbox_prompt.txt").readText().contains("/multi Susun panduan ringkas"))

            // Mode switch rejected while running
            viewModel.switchMode(StudioMode.ZERO)
            assertEquals(StudioMode.MULTI, viewModel.uiState.value.mode)
            assertTrue(viewModel.uiState.value.headerFeedback?.contains("Tidak dapat mengganti mode") == true)

            // Stop execution writes cancel.flag cleanly
            viewModel.stopExecution(hasPermission = true)
            advanceUntilIdle()

            assertFalse(viewModel.uiState.value.isRunning)
            assertEquals("Dihentikan", viewModel.uiState.value.headerStatusText)
            assertEquals(HeaderBadgeKind.ABORTED, viewModel.uiState.value.headerBadgeKind)
            assertTrue(File(tempDir, "cancel.flag").exists())

            // Clear resets logs, chips, and result
            viewModel.clearAll()
            assertTrue(viewModel.uiState.value.logs.isEmpty())
            assertTrue(viewModel.uiState.value.stepChips.isEmpty())
            assertEquals("", viewModel.uiState.value.resultText)
            assertNull(viewModel.uiState.value.headerFeedback)
        } finally {
            Dispatchers.resetMain()
            tempDir.deleteRecursively()
        }
    }

    @Test
    fun `display refresh helper selects 90Hz WUXGA mode and layout metrics adapt to Tab A9+ 5G`() {
        val modes = listOf(
            DisplayModeCandidate(modeId = 1, physicalWidth = 1920, physicalHeight = 1200, refreshRate = 60f),
            DisplayModeCandidate(modeId = 2, physicalWidth = 1920, physicalHeight = 1200, refreshRate = 90f),
            DisplayModeCandidate(modeId = 3, physicalWidth = 1280, physicalHeight = 800, refreshRate = 120f)
        )
        val selected = DisplayRefreshHelper.selectBestHighRefreshMode(1920, 1200, modes)
        assertEquals(2, selected?.modeId)
        assertEquals(90f, selected?.refreshRate)

        val landscapeMetrics = StudioLayoutMetrics.fromBounds(
            maxWidth = androidx.compose.ui.unit.Dp(1280f),
            maxHeight = androidx.compose.ui.unit.Dp(800f)
        )
        assertTrue(landscapeMetrics.isWide)
        assertTrue(landscapeMetrics.isFullHeightTwoPane)
        assertEquals(androidx.compose.ui.unit.Dp(324f), landscapeMetrics.agentsColumnWidth)

        val portraitMetrics = StudioLayoutMetrics.fromBounds(
            maxWidth = androidx.compose.ui.unit.Dp(800f),
            maxHeight = androidx.compose.ui.unit.Dp(1280f)
        )
        assertFalse(portraitMetrics.isWide)
        assertFalse(portraitMetrics.isFullHeightTwoPane)
        assertEquals(androidx.compose.ui.unit.Dp(380f), portraitMetrics.agentsMaxHeight)
        assertEquals(androidx.compose.ui.unit.Dp(340f), portraitMetrics.paneScrollHeight)
    }

    private fun createTempDirCompat(): File {
        val dir = File(System.getProperty("java.io.tmpdir"), "aaz_studio_test_${System.nanoTime()}")
        dir.mkdirs()
        return dir
    }
}
