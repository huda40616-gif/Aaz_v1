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
            model = AiProviderConfig.LEGACY_FREE_MODEL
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

            assertEquals(6, viewModel.uiState.value.departments.size)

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

            viewModel.updateGoalInput("Susun panduan ringkas")
            viewModel.runGoal(hasPermission = false)
            runCurrent()
            advanceTimeBy(50)
            runCurrent()

            assertTrue(viewModel.uiState.value.isRunning)
            assertFalse(File(tempDir, "inbox_prompt.txt").exists())

            viewModel.switchMode(StudioMode.ZERO)
            assertEquals(StudioMode.MULTI, viewModel.uiState.value.mode)
            assertTrue(viewModel.uiState.value.headerFeedback?.contains("Tidak dapat mengganti mode") == true)

            viewModel.stopExecution(hasPermission = false)
            advanceUntilIdle()

            assertFalse(viewModel.uiState.value.isRunning)
            assertEquals("Dihentikan", viewModel.uiState.value.headerStatusText)
            assertEquals(HeaderBadgeKind.ABORTED, viewModel.uiState.value.headerBadgeKind)
            assertEquals("Dihentikan oleh pengguna", viewModel.uiState.value.headerFeedback)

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
                    enableOfflineLlamaFallback = false,
                    apiKey = "test-bearer-token"
                )
            )
            viewModel.updateGoalInput("Tes inferensi langsung")
            viewModel.runGoal()
            advanceUntilIdle()

            val stateOk = viewModel.uiState.value
            assertFalse(stateOk.isRunning)
            assertEquals("Jawaban asli dari server lokal", stateOk.resultText)
            // Tanpa token gateway, chat biasa lanjut langsung TAPI ditandai
            // jelas sebagai fallback tanpa governance gateway.
            assertTrue(stateOk.usedFallbackNotice?.contains("tanpa governance gateway") == true)
            assertTrue(stateOk.gatewayNotice?.contains("LANGSUNG ke FreeLLMAPI") == true)
            assertFalse(stateOk.resultText.contains("Respons Contoh"))
            assertFalse(stateOk.logs.any { it.message.contains("Respons Contoh", ignoreCase = true) })
            assertEquals("Bearer test-bearer-token", receivedAuthHeaders.single())
            val reqJson = org.json.JSONObject(receivedBodies.single())
            assertEquals(AiProviderConfig.DEFAULT_MODEL, reqJson.getString("model"))
            val msgObj = reqJson.getJSONArray("messages").getJSONObject(0)
            assertEquals("user", msgObj.getString("role"))
            assertEquals("Tes inferensi langsung", msgObj.getString("content"))

            viewModel.clearAll()
            assertEquals("", viewModel.uiState.value.goalInput)
            assertEquals("", viewModel.uiState.value.resultText)
            assertTrue(viewModel.uiState.value.logs.isEmpty())

            nextStatus = 502
            nextResponseJson = """{"error":{"message":"Upstream sibuk"}}"""
            viewModel.updateGoalInput("Uji fallback error HTTP")
            viewModel.runGoal()
            advanceUntilIdle()

            val stateErr = viewModel.uiState.value
            assertTrue(stateErr.resultText.contains("[AI belum menjawab"))
            assertTrue(stateErr.resultText.contains("502"))
            assertTrue(stateErr.usedFallbackNotice?.contains("502") == true)
            assertTrue(stateErr.logs.any { it.isError && it.message.contains("502") })

            // Error 503 FreeLLMAPI tanpa provider key harus menampilkan
            // petunjuk setup yang jelas, bukan "Respons Contoh" mentah.
            val noKeyDetail =
                "No candidate model has a configured, usable provider key. " +
                    "Add provider API keys in the dashboard."
            assertTrue(FreeLlmSetup.isNoProviderKeyError(noKeyDetail))
            val friendly = FreeLlmSetup.friendlyNoProviderKeyMessage(
                "Status HTTP 503 dari http://127.0.0.1:3001/v1/chat/completions: $noKeyDetail"
            )
            assertTrue(friendly.contains("AI belum bisa menjawab"))
            assertTrue(friendly.contains("Buka Dashboard FreeLLMAPI"))
            assertTrue(friendly.contains("http://127.0.0.1:3001"))
            assertFalse(friendly.contains("[Respons Contoh"))
            val placeholder = FirebaseRequiredPlaceholderProvider(simulatedDelayMs = 0L).generateSampleResponse(
                AiCompletionRequest(
                    systemPrompt = "",
                    userPrompt = "Uji error 503 tanpa provider key",
                    expectJson = false,
                    config = defaultConfig
                ),
                failureReason = friendly
            )
            assertEquals(friendly, placeholder)
        } finally {
            server.stop(0)
            Dispatchers.resetMain()
        }
    }

    @Test
    fun `smart router switches to offline llama_cpp when primary fails`() = runTest {
        val dispatcher = StandardTestDispatcher(testScheduler)
        val primaryServer = com.sun.net.httpserver.HttpServer.create(
            java.net.InetSocketAddress("127.0.0.1", 0),
            0
        )
        primaryServer.createContext("/v1/chat/completions") { exchange ->
            val err = """{"error":{"message":"primary down"}}""".toByteArray(Charsets.UTF_8)
            exchange.sendResponseHeaders(503, err.size.toLong())
            exchange.responseBody.use { it.write(err) }
        }
        val llamaServer = com.sun.net.httpserver.HttpServer.create(
            java.net.InetSocketAddress("127.0.0.1", 0),
            0
        )
        llamaServer.createContext("/v1/chat/completions") { exchange ->
            val ok = """{"choices":[{"message":{"content":"Jawaban dari llama.cpp lokal"}}]}""".toByteArray(Charsets.UTF_8)
            exchange.sendResponseHeaders(200, ok.size.toLong())
            exchange.responseBody.use { it.write(ok) }
        }
        primaryServer.start()
        llamaServer.start()

        try {
            val registry = SwappableAiProviderRegistry(
                httpProvider = OpenAiCompatibleHttpProvider(dispatcher)
            )
            val output = registry.generateWithMetadata(
                AiCompletionRequest(
                    systemPrompt = "",
                    userPrompt = "Halo offline",
                    config = AiProviderConfig(
                        kind = AiProviderKind.DIRECT_HTTP_WITH_FALLBACK,
                        endpoint = "http://127.0.0.1:${primaryServer.address.port}/v1/chat/completions",
                        llamaFallbackEndpoint = "http://127.0.0.1:${llamaServer.address.port}/v1/chat/completions",
                        enableOfflineLlamaFallback = true,
                        apiKey = ""
                    )
                )
            )
            assertEquals("Jawaban dari llama.cpp lokal", output.text)
            assertTrue(output.usedOfflineLlama)
            assertFalse(output.usedFallback)
        } finally {
            primaryServer.stop(0)
            llamaServer.stop(0)
        }
    }

    @Test
    fun `secret redactor and endpoint security validator enforce zero trust policy`() {
        val fakeBearer = "freellmapi-" + "0123456789abcdef0123"
        val leaked = "Authorization: Bearer $fakeBearer api_key=rahasia1234"
        val masked = SecretRedactor.redact(leaked)
        assertFalse(masked.contains(fakeBearer))
        assertFalse(masked.contains("rahasia1234"))
        assertTrue(masked.contains("[REDACTED]"))

        assertTrue(EndpointSecurityValidator.isAllowedEndpointUrl("http://127.0.0.1:3001/v1/chat/completions"))
        assertTrue(EndpointSecurityValidator.isAllowedEndpointUrl("http://localhost:8080/v1/chat/completions"))
        assertTrue(EndpointSecurityValidator.isAllowedEndpointUrl("https://api.example.com/v1/chat/completions"))
        assertFalse(EndpointSecurityValidator.isAllowedEndpointUrl("http://192.168.1.50:3001/v1"))
        assertFalse(EndpointSecurityValidator.isAllowedEndpointUrl("http://example.com/v1"))
    }

    @Test
    fun `delete approval gate requires explicit owner approval and blocks unapproved execute`() = runTest {
        val dispatcher = StandardTestDispatcher(testScheduler)
        Dispatchers.setMain(dispatcher)
        try {
            val viewModel = GuidedBridgeViewModel(ioDispatcher = dispatcher)
            viewModel.updateDeletePathInput("workspace/test_berkas.txt")
            viewModel.updateDeleteReasonInput("Uji gerbang hapus")
            viewModel.proposeDeleteRequest()
            advanceUntilIdle()

            val pending = viewModel.uiState.value.deleteApprovals.single()
            assertEquals(DeleteApprovalStatus.PENDING_OWNER_APPROVAL, pending.status)
            assertEquals(1, viewModel.uiState.value.pendingDeleteCount)

            // Eksekusi sebelum disetujui harus ditolak
            viewModel.executeDeleteRequest(pending.requestId)
            advanceUntilIdle()
            assertTrue(viewModel.uiState.value.headerFeedback?.contains("APPROVED") == true)

            // Owner menyetujui -> status menjadi APPROVED
            viewModel.decideDeleteRequest(pending.requestId, approve = true)
            advanceUntilIdle()
            assertEquals(
                DeleteApprovalStatus.APPROVED,
                viewModel.uiState.value.deleteApprovals.single().status
            )

            // Antrean kedua ditolak -> status menjadi REJECTED
            viewModel.updateDeletePathInput("workspace/jangan_hapus.txt")
            viewModel.proposeDeleteRequest()
            advanceUntilIdle()
            val second = viewModel.uiState.value.deleteApprovals.first {
                it.targetPath == "workspace/jangan_hapus.txt"
            }
            viewModel.decideDeleteRequest(second.requestId, approve = false)
            advanceUntilIdle()
            assertEquals(
                DeleteApprovalStatus.REJECTED,
                viewModel.uiState.value.deleteApprovals.first { it.requestId == second.requestId }.status
            )

            // Uji integrasi ViewModel dengan ApprovalRepository SQLite lintas instance
            val appCtx = androidx.test.core.app.ApplicationProvider.getApplicationContext<android.content.Context>()
            val dbName = "vm_sqlite_gate_${System.nanoTime()}.sqlite3"
            val repo1 = ApprovalRepository(appCtx, activeKeyProvider = { "vm-rahasia-4455" }, dbName = dbName)
            val vm1 = GuidedBridgeViewModel(ioDispatcher = dispatcher, initialApprovalRepository = repo1)
            advanceUntilIdle()
            vm1.updateDeletePathInput("workspace/persisted_vm.txt")
            vm1.updateDeleteReasonInput("Uji persistensi ViewModel dengan vm-rahasia-4455")
            vm1.proposeDeleteRequest()
            advanceUntilIdle()
            val persistedId = vm1.uiState.value.deleteApprovals.single().requestId
            repo1.close()

            val repo2 = ApprovalRepository(appCtx, activeKeyProvider = { "vm-rahasia-4455" }, dbName = dbName)
            val vm2 = GuidedBridgeViewModel(ioDispatcher = dispatcher, initialApprovalRepository = repo2)
            advanceUntilIdle()
            assertEquals(1, vm2.uiState.value.deleteApprovals.size)
            assertEquals(persistedId, vm2.uiState.value.deleteApprovals.single().requestId)
            assertTrue(vm2.uiState.value.auditLogs.any { it.details.contains("[REDACTED]") })
            assertTrue(vm2.uiState.value.auditLogs.none { it.details.contains("vm-rahasia-4455") })
            repo2.close()
            appCtx.deleteDatabase(dbName)
        } finally {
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

    @Test
    fun `runtime gateway routes to CRUSH and OpenCode workers and stays resilient when workers are offline`() = runTest {
        val dispatcher = StandardTestDispatcher(testScheduler)
        Dispatchers.setMain(dispatcher)

        val crushServer = com.sun.net.httpserver.HttpServer.create(
            java.net.InetSocketAddress("127.0.0.1", 0),
            0
        )
        crushServer.createContext("/health") { ex ->
            val body = """{"status":"ok","worker":"aaz-crush"}""".toByteArray(Charsets.UTF_8)
            ex.sendResponseHeaders(200, body.size.toLong())
            ex.responseBody.use { it.write(body) }
        }
        crushServer.createContext("/v1/chat/completions") { ex ->
            val body = """{"choices":[{"message":{"content":"Output dari worker AAZ-CRUSH"}}]}""".toByteArray(Charsets.UTF_8)
            ex.sendResponseHeaders(200, body.size.toLong())
            ex.responseBody.use { it.write(body) }
        }

        val openCodeServer = com.sun.net.httpserver.HttpServer.create(
            java.net.InetSocketAddress("127.0.0.1", 0),
            0
        )
        openCodeServer.createContext("/global/health") { ex ->
            val body = """{"healthy":true,"version":"opencode"}""".toByteArray(Charsets.UTF_8)
            ex.sendResponseHeaders(200, body.size.toLong())
            ex.responseBody.use { it.write(body) }
        }
        openCodeServer.createContext("/v1/chat/completions") { ex ->
            val body = """{"choices":[{"message":{"content":"Output dari worker AAZ-OpenCode"}}]}""".toByteArray(Charsets.UTF_8)
            ex.sendResponseHeaders(200, body.size.toLong())
            ex.responseBody.use { it.write(body) }
        }

        val freeLlmServer = com.sun.net.httpserver.HttpServer.create(
            java.net.InetSocketAddress("127.0.0.1", 0),
            0
        )
        freeLlmServer.createContext("/v1/chat/completions") { ex ->
            val body = """{"choices":[{"message":{"content":"Failover aktif dari FreeLLMAPI"}}]}""".toByteArray(Charsets.UTF_8)
            ex.sendResponseHeaders(200, body.size.toLong())
            ex.responseBody.use { it.write(body) }
        }

        crushServer.start()
        openCodeServer.start()
        freeLlmServer.start()
        val tempBridgeDir = createTempDirCompat()

        try {
            val httpProvider = OpenAiCompatibleHttpProvider(dispatcher)
            val registry = SwappableAiProviderRegistry(httpProvider = httpProvider)
            val crushAdapter = AazCrushAdapter(httpProvider = httpProvider, ioDispatcher = dispatcher)
            val openCodeAdapter = AazOpenCodeAdapter(httpProvider = httpProvider, ioDispatcher = dispatcher)
            val gateway = AazRuntimeGateway(
                aiProvider = registry,
                crushAdapter = crushAdapter,
                openCodeAdapter = openCodeAdapter,
                ioDispatcher = dispatcher
            )

            val crushUrl = "http://127.0.0.1:${crushServer.address.port}/v1/chat/completions"
            val openCodeUrl = "http://127.0.0.1:${openCodeServer.address.port}/v1/chat/completions"
            val freeUrl = "http://127.0.0.1:${freeLlmServer.address.port}/v1/chat/completions"

            val crushOut = gateway.generateWithMetadata(
                AiCompletionRequest(
                    systemPrompt = "",
                    userPrompt = "Refaktor kode Kotlin",
                    config = AiProviderConfig(
                        gatewayRouteTarget = GatewayRouteTarget.AAZ_CRUSH_WORKER,
                        crushEndpoint = crushUrl,
                        openCodeEndpoint = openCodeUrl,
                        endpoint = freeUrl,
                        enableOfflineLlamaFallback = false
                    )
                )
            )
            assertEquals("Output dari worker AAZ-CRUSH", crushOut.text)
            assertEquals("AAZ-CRUSH", crushOut.workerUsed)
            assertFalse(crushOut.usedFallback)

            val openCodeOut = gateway.generateWithMetadata(
                AiCompletionRequest(
                    systemPrompt = "",
                    userPrompt = "Jalankan rencana OpenCode",
                    config = AiProviderConfig(
                        gatewayRouteTarget = GatewayRouteTarget.AAZ_OPENCODE_WORKER,
                        crushEndpoint = crushUrl,
                        openCodeEndpoint = openCodeUrl,
                        endpoint = freeUrl,
                        enableOfflineLlamaFallback = false
                    )
                )
            )
            assertEquals("Output dari worker AAZ-OpenCode", openCodeOut.text)
            assertEquals("AAZ-OpenCode", openCodeOut.workerUsed)
            assertFalse(openCodeOut.usedFallback)

            // Simulasikan CRUSH sedang offline -> Gateway tetap sukses lewat FreeLLMAPI failover
            crushServer.stop(0)
            val offlineFailoverOut = gateway.generateWithMetadata(
                AiCompletionRequest(
                    systemPrompt = "",
                    userPrompt = "Tetap jalan walau CRUSH offline",
                    config = AiProviderConfig(
                        gatewayRouteTarget = GatewayRouteTarget.AAZ_CRUSH_WORKER,
                        crushEndpoint = crushUrl,
                        openCodeEndpoint = openCodeUrl,
                        endpoint = freeUrl,
                        enableOfflineLlamaFallback = false
                    )
                )
            )
            assertEquals("Failover aktif dari FreeLLMAPI", offlineFailoverOut.text)
            assertTrue(offlineFailoverOut.fallbackReason?.contains("AAZ-CRUSH offline") == true)
            assertFalse(offlineFailoverOut.usedFallback)

            // Simulasikan OpenCode HTTP offline tetapi Termux bridge status.json tersedia -> STANDBY IPC
            openCodeServer.stop(0)
            File(tempBridgeDir, "status.json").writeText(
                """{"status":"idle","mode":"multi","step":"menunggu","ts":"2026-12-11T10:00:00Z","proxy":{"healthy":true}}"""
            )
            val snap = gateway.probeAllWorkers(
                config = AiProviderConfig(
                    crushEndpoint = crushUrl,
                    openCodeEndpoint = openCodeUrl,
                    endpoint = freeUrl
                ),
                bridgeDirPath = tempBridgeDir.absolutePath,
                hasStoragePermission = true,
                freeLlmProbe = ServiceProbeResult("freellmapi", "FreeLLMAPI", freeUrl, true, 200, 10, "Aktif"),
                llamaProbe = ServiceProbeResult("llama_cpp", "llama.cpp", AiProviderConfig.DEFAULT_LLAMA_FALLBACK_ENDPOINT, false, 0, 0, "Offline"),
                controlReachable = false
            )
            val crushState = snap.workers.first { it.workerId == "aaz_crush" }
            val openCodeState = snap.workers.first { it.workerId == "aaz_opencode" }
            assertEquals(WorkerAvailability.OFFLINE, crushState.availability)
            assertEquals(WorkerAvailability.STANDBY, openCodeState.availability)

            // Uji penolakan cleartext non-loopback untuk CRUSH/OpenCode pada ViewModel
            val vm = GuidedBridgeViewModel(ioDispatcher = dispatcher)
            vm.updateProviderConfig(
                vm.uiState.value.providerConfig.copy(
                    crushEndpoint = "http://192.168.1.99:3003/v1/chat/completions"
                )
            )
            assertTrue(vm.uiState.value.headerFeedbackIsError)
            assertTrue(vm.uiState.value.headerFeedback?.contains("127.0.0.1") == true)

            vm.selectGatewayTarget(GatewayRouteTarget.AAZ_OPENCODE_WORKER)
            assertEquals(GatewayRouteTarget.AAZ_OPENCODE_WORKER, vm.uiState.value.providerConfig.gatewayRouteTarget)
        } finally {
            runCatching { crushServer.stop(0) }
            runCatching { openCodeServer.stop(0) }
            runCatching { freeLlmServer.stop(0) }
            tempBridgeDir.deleteRecursively()
            Dispatchers.resetMain()
        }
    }

    private fun createTempDirCompat(): File {
        val dir = File(System.getProperty("java.io.tmpdir"), "aaz_studio_test_${System.nanoTime()}")
        dir.mkdirs()
        return dir
    }
}
