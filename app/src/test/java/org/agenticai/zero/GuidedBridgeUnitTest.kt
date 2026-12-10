package org.agenticai.zero

import java.io.File
import kotlinx.coroutines.CompletableDeferred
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
    fun `direct zero and multi agent orchestration runs via swappable AiServiceProvider without bridge files`() = runTest {
        val capturedRequests = mutableListOf<AiCompletionRequest>()
        val fakeProvider = object : AiServiceProvider {
            override val providerId: String = "fake_test"
            override suspend fun generate(request: AiCompletionRequest): String {
                capturedRequests += request
                return when {
                    request.expectJson -> """
                        ```json
                        {
                          "steps": [
                            {"agent": "Peneliti", "task": "Riset topik"},
                            {"agent": "Penulis", "task": "Susun ringkasan"}
                          ]
                        }
                        ```
                    """.trimIndent()
                    request.systemPrompt.contains("Peneliti") -> "Temuan riset utama"
                    request.systemPrompt.contains("Penulis") -> "Ringkasan final siap"
                    else -> "Jawaban Zero langsung"
                }
            }
        }

        val orchestrator = AgenticOrchestrator(fakeProvider)
        val config = AiProviderConfig(
            kind = AiProviderKind.OPENAI_COMPATIBLE_HTTP,
            endpoint = "http://127.0.0.1:3001/v1",
            model = "gpt-4o-mini"
        )

        val zeroEvents = mutableListOf<OrchestratorEvent>()
        val zeroResult = orchestrator.execute(
            mode = StudioMode.ZERO,
            goal = "Jelaskan bridge",
            agents = StudioDefaults.defaultAgents(),
            providerConfig = config,
            onEvent = { zeroEvents += it }
        )
        assertEquals("Jawaban Zero langsung", zeroResult.finalText)

        capturedRequests.clear()
        val multiEvents = mutableListOf<OrchestratorEvent>()
        val multiResult = orchestrator.execute(
            mode = StudioMode.MULTI,
            goal = "Buat ringkasan rilis",
            agents = StudioDefaults.defaultAgents(),
            providerConfig = config,
            onEvent = { multiEvents += it }
        )
        assertEquals("Ringkasan final siap", multiResult.finalText)
        assertEquals(3, capturedRequests.size)
        // Penulis step must receive Peneliti's previous output
        assertTrue(capturedRequests[2].userPrompt.contains("Temuan riset utama"))
        val chips = multiEvents.filterIsInstance<OrchestratorEvent.StepCompleted>().map { it.chip }
        assertEquals(2, chips.size)
        assertEquals("Peneliti", chips[0].agentName)
        assertEquals("Penulis", chips[1].agentName)
    }

    @Test
    fun `invalid planner JSON falls back to first active agent and records log notice`() = runTest {
        val agents = StudioDefaults.defaultAgents().map {
            if (it.name == "Perencana") it.copy(active = false) else it
        }
        val fakeProvider = object : AiServiceProvider {
            override val providerId: String = "fake_fallback"
            override suspend fun generate(request: AiCompletionRequest): String {
                return if (request.expectJson) "ini bukan json valid" else "Hasil dari Peneliti"
            }
        }
        val orchestrator = AgenticOrchestrator(fakeProvider)
        val events = mutableListOf<OrchestratorEvent>()
        val outcome = orchestrator.execute(
            mode = StudioMode.MULTI,
            goal = "Analisis singkat",
            agents = agents,
            providerConfig = AiProviderConfig(),
            onEvent = { events += it }
        )
        assertEquals("Hasil dari Peneliti", outcome.finalText)
        val logs = events.filterIsInstance<OrchestratorEvent.Log>()
        assertTrue(logs.any { it.message.contains("Rencana JSON tidak valid atau kosong") && it.message.contains("Peneliti") })
    }

    @Test
    fun `viewmodel runs direct execution without storage permission, guards mode switch, and stops cleanly`() = runTest {
        val dispatcher = StandardTestDispatcher(testScheduler)
        Dispatchers.setMain(dispatcher)
        val tempDir = createTempDirCompat()
        val gate = CompletableDeferred<String>()

        val controlledProvider = object : AiServiceProvider {
            override val providerId: String = "controlled_test"
            override suspend fun generate(request: AiCompletionRequest): String {
                return gate.await()
            }
        }

        try {
            val viewModel = GuidedBridgeViewModel(
                bridgeDirPath = tempDir.absolutePath,
                ioDispatcher = dispatcher,
                aiProvider = controlledProvider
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

            // Direct execution works WITHOUT storage permission and WITHOUT writing inbox_prompt.txt
            viewModel.updateGoalInput("Susun panduan ringkas")
            viewModel.runGoal(hasPermission = false)
            runCurrent()
            advanceTimeBy(50)
            runCurrent()

            assertTrue(viewModel.uiState.value.isRunning)
            assertFalse(File(tempDir, "inbox_prompt.txt").exists())

            // Mode switch rejected while running
            viewModel.switchMode(StudioMode.ZERO)
            assertEquals(StudioMode.MULTI, viewModel.uiState.value.mode)
            assertTrue(viewModel.uiState.value.headerFeedback?.contains("Tidak dapat mengganti mode") == true)

            // Stop execution cancels directly without waiting on bridge
            viewModel.stopExecution(hasPermission = false)
            advanceUntilIdle()

            assertFalse(viewModel.uiState.value.isRunning)
            assertEquals("Dihentikan", viewModel.uiState.value.headerStatusText)
            assertEquals(HeaderBadgeKind.ABORTED, viewModel.uiState.value.headerBadgeKind)
            assertEquals("Dihentikan oleh pengguna", viewModel.uiState.value.headerFeedback)

            // Clear resets goalInput, logs, chips, result, and fallback notice
            viewModel.clearAll()
            assertEquals("", viewModel.uiState.value.goalInput)
            assertTrue(viewModel.uiState.value.logs.isEmpty())
            assertTrue(viewModel.uiState.value.stepChips.isEmpty())
            assertEquals("", viewModel.uiState.value.resultText)
            assertNull(viewModel.uiState.value.usedFallbackNotice)
            assertNull(viewModel.uiState.value.headerFeedback)
        } finally {
            gate.cancel()
            Dispatchers.resetMain()
            tempDir.deleteRecursively()
        }
    }

    @Test
    fun `direct HTTP 200 returns real reply without placeholder label, and error triggers labeled fallback`() = runTest {
        val dispatcher = StandardTestDispatcher(testScheduler)
        Dispatchers.setMain(dispatcher)
        val receivedBodies = mutableListOf<String>()
        val receivedAuthHeaders = mutableListOf<String>()
        var nextStatus = 200
        var nextResponseJson = """{"choices":[{"message":{"content":"Jawaban asli dari server lokal"}}]}"""

        val server = com.sun.net.httpserver.HttpServer.create(
            java.net.InetSocketAddress("127.0.0.1", 0),
            0
        )
        server.createContext("/v1/chat/completions") { exchange ->
            receivedAuthHeaders += exchange.requestHeaders.getFirst("Authorization").orEmpty()
            receivedBodies += exchange.requestBody.bufferedReader(Charsets.UTF_8).readText()
            val bytes = nextResponseJson.toByteArray(Charsets.UTF_8)
            exchange.responseHeaders.add("Content-Type", "application/json")
            exchange.sendResponseHeaders(nextStatus, bytes.size.toLong())
            exchange.responseBody.use { it.write(bytes) }
        }
        server.start()

        try {
            val port = server.address.port
            val endpointUrl = "http://127.0.0.1:$port/v1/chat/completions"
            val viewModel = GuidedBridgeViewModel(ioDispatcher = dispatcher)
            val defaultConfig = viewModel.uiState.value.providerConfig
            assertEquals(AiProviderKind.DIRECT_HTTP_WITH_FALLBACK, defaultConfig.kind)
            assertEquals(AiProviderConfig.DEFAULT_ENDPOINT, defaultConfig.endpoint)
            assertEquals(AiProviderConfig.DEFAULT_MODEL, defaultConfig.model)

            viewModel.switchMode(StudioMode.ZERO)
            viewModel.updateProviderConfig(
                defaultConfig.copy(
                    endpoint = endpointUrl,
                    apiKey = "test-bearer-token"
                )
            )
            viewModel.updateGoalInput("Tes inferensi langsung")
            viewModel.runGoal()
            advanceUntilIdle()

            // Case 1: HTTP 200 with non-empty content -> real response, NO placeholder label
            val stateOk = viewModel.uiState.value
            assertFalse(stateOk.isRunning)
            assertEquals("Jawaban asli dari server lokal", stateOk.resultText)
            assertNull(stateOk.usedFallbackNotice)
            assertFalse(stateOk.resultText.contains("Respons Contoh"))
            assertFalse(stateOk.logs.any { it.message.contains("Respons Contoh", ignoreCase = true) })
            assertEquals("Bearer test-bearer-token", receivedAuthHeaders.single())
            val reqJson = org.json.JSONObject(receivedBodies.single())
            assertEquals("nvidia/nemotron-3.5-lightning:free", reqJson.getString("model"))
            val msgObj = reqJson.getJSONArray("messages").getJSONObject(0)
            assertEquals("user", msgObj.getString("role"))
            assertEquals("Tes inferensi langsung", msgObj.getString("content"))

            // Clear must empty goalInput too
            viewModel.clearAll()
            assertEquals("", viewModel.uiState.value.goalInput)
            assertEquals("", viewModel.uiState.value.resultText)
            assertTrue(viewModel.uiState.value.logs.isEmpty())

            // Case 2: Non-200 HTTP -> labeled sample response with exact failure reason in Hasil & Log kerja
            nextStatus = 502
            nextResponseJson = """{"error":{"message":"Upstream sibuk"}}"""
            viewModel.updateGoalInput("Uji fallback error HTTP")
            viewModel.runGoal()
            advanceUntilIdle()

            val stateErr = viewModel.uiState.value
            assertTrue(stateErr.resultText.contains("[Respons Contoh"))
            assertTrue(stateErr.resultText.contains("502"))
            assertTrue(stateErr.usedFallbackNotice?.contains("502") == true)
            assertTrue(stateErr.logs.any { it.isError && it.message.contains("502") })
        } finally {
            server.stop(0)
            Dispatchers.resetMain()
        }
    }

    @Test
    fun `openai compatible url helper and optional bridge IPC remain intact`() {
        assertEquals(
            "http://127.0.0.1:3001/v1/chat/completions",
            OpenAiCompatibleHttpProvider.resolveChatCompletionsUrl("http://127.0.0.1:3001/v1")
        )
        assertEquals(
            "https://api.example.com/v1/chat/completions",
            OpenAiCompatibleHttpProvider.resolveChatCompletionsUrl("https://api.example.com")
        )
        val extracted = OpenAiCompatibleHttpProvider.extractChatCompletionText(
            """{"choices":[{"message":{"content":"Halo dari endpoint"}}]}"""
        )
        assertEquals("Halo dari endpoint", extracted)

        val tempDir = createTempDirCompat()
        try {
            val agents = StudioDefaults.defaultAgents()
            val multiRes = GuidedBridgeIpc.writeInboxPromptAtomic(
                bridgeDirPath = tempDir.absolutePath,
                mode = StudioMode.MULTI,
                goal = "Uji ekosistem bridge",
                agents = agents,
                runId = "run-bridge",
                hasPermission = true
            )
            assertTrue(multiRes.success)
            assertTrue(File(tempDir, "inbox_prompt.txt").readText().contains("/multi Uji ekosistem bridge"))
        } finally {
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
