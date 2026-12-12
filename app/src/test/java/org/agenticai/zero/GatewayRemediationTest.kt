package org.agenticai.zero

import java.net.InetSocketAddress
import java.util.Collections
import java.util.concurrent.Executors
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.runBlocking
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

/**
 * Remediasi P0/P1: Bearer gateway konsisten, error 401/timeout/no-token
 * jelas tanpa retry dan tanpa membocorkan token, tidak ada secret
 * BuildConfig, parser kontrak gateway v1, dan persistensi non-secret.
 */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35])
class GatewayRemediationTest {

    private fun startServer(
        handler: (path: String, auth: String?, body: String) -> Pair<Int, String>
    ): Pair<
        com.sun.net.httpserver.HttpServer,
        MutableList<Triple<String, String?, String>>
        > {
        // Handler berjalan di thread server; daftar harus sinkron agar
        // asersi di thread tes melihat semua request yang tercatat.
        val received = Collections.synchronizedList(
            mutableListOf<Triple<String, String?, String>>()
        )
        val server = com.sun.net.httpserver.HttpServer.create(
            InetSocketAddress("127.0.0.1", 0), 0
        )
        // Executor eksplisit (daemon): tanpa ini handler berjalan serial di
        // thread dispatcher HttpServer dan bisa menahan stop()/request lain.
        server.executor = Executors.newCachedThreadPool { runnable ->
            Thread(runnable, "gateway-test-server").apply { isDaemon = true }
        }
        server.createContext("/") { exchange ->
            val body = exchange.requestBody.bufferedReader(Charsets.UTF_8).readText()
            val auth = exchange.requestHeaders.getFirst("Authorization")
            received += Triple(exchange.requestURI.path, auth, body)
            val (code, payload) = handler(exchange.requestURI.path, auth, body)
            val bytes = payload.toByteArray(Charsets.UTF_8)
            exchange.responseHeaders.add("Content-Type", "application/json")
            exchange.sendResponseHeaders(code, bytes.size.toLong())
            exchange.responseBody.use { it.write(bytes) }
        }
        server.start()
        return server to received
    }

    @Test
    fun `bearer token terpasang di tasks dan device register, health tanpa auth`() = runBlocking {
        val (server, received) = startServer { path, _, _ ->
            when (path) {
                "/v1/health" -> 200 to """{"ok":true,"service":"aaz-gateway","version":"v1"}"""
                "/v1/tasks" -> 201 to """{"ok":true,"task":{"id":"task-1","goal":"halo","department":"planning","status":"COMPLETED","plan":[{"step":"1","owner":"planning","task":"Memahami tujuan"}],"result":{"summary":"Rencana dibuat"}}}"""
                "/v1/device/register" -> 200 to """{"ok":true,"device":{"registered":true,"accessibility_enabled":true}}"""
                else -> 404 to """{"ok":false,"error":"tidak ada"}"""
            }
        }
        try {
            val client = AazGatewayV1Client(
                tokenProvider = { "token-uji-123456" },
                ioDispatcher = Dispatchers.IO,
                gatewayBaseUrl = "http://127.0.0.1:${server.address.port}"
            )
            assertTrue(client.health().isSuccess)
            val taskResult = client.submitTask(goal = "halo")
            assertTrue(taskResult.isSuccess)
            val parsed = AazGatewayV1Client.parseTask(taskResult.getOrThrow())
            assertEquals("COMPLETED", parsed?.status)
            assertEquals(listOf("Memahami tujuan"), parsed?.planSteps)
            assertTrue(
                client.registerDevice(true, "org.agenticai.zero", listOf("snapshot"), "1.0")
                    .isSuccess
            )

            val byPath = synchronized(received) { received.toList() }
                .associateBy { it.first }
            assertNull(byPath["/v1/health"]?.second)
            assertEquals("Bearer token-uji-123456", byPath["/v1/tasks"]?.second)
            assertEquals("Bearer token-uji-123456", byPath["/v1/device/register"]?.second)
            assertTrue(byPath["/v1/tasks"]?.third?.contains("\"goal\":\"halo\"") == true)
        } finally {
            server.stop(0)
        }
    }

    @Test
    fun `401 menjadi error jelas tanpa retry dan tanpa membocorkan token`() = runBlocking {
        val (server, received) = startServer { _, _, _ ->
            401 to """{"ok":false,"error":"Autentikasi token lokal diperlukan."}"""
        }
        try {
            val client = AazGatewayV1Client(
                tokenProvider = { "token-rahasia-uji" },
                ioDispatcher = Dispatchers.IO,
                gatewayBaseUrl = "http://127.0.0.1:${server.address.port}"
            )
            val result = client.submitTask(goal = "uji")
            assertTrue(result.isFailure)
            val err = result.exceptionOrNull() as GatewayException
            assertEquals(GatewayException.UNAUTHORIZED, err.code)
            assertEquals(401, err.httpStatus)
            assertTrue(err.message!!.contains("Token gateway ditolak"))
            assertFalse(err.message!!.contains("token-rahasia-uji"))
            // Satu panggilan saja: tidak ada retry berulang.
            assertEquals(1, synchronized(received) { received.size })
        } finally {
            server.stop(0)
        }
    }

    @Test
    fun `tanpa token tidak ada request terkirim`() = runBlocking {
        val (server, received) = startServer { _, _, _ -> 200 to """{"ok":true}""" }
        try {
            val client = AazGatewayV1Client(
                tokenProvider = { "" },
                ioDispatcher = Dispatchers.IO,
                gatewayBaseUrl = "http://127.0.0.1:${server.address.port}"
            )
            val result = client.status()
            assertTrue(result.isFailure)
            val err = result.exceptionOrNull() as GatewayException
            assertEquals(GatewayException.NO_TOKEN, err.code)
            assertTrue(synchronized(received) { received.isEmpty() })
        } finally {
            server.stop(0)
        }
    }

    @Test
    fun `timeout gateway menjadi error timeout yang jelas`() = runBlocking {
        val server = com.sun.net.httpserver.HttpServer.create(
            InetSocketAddress("127.0.0.1", 0), 0
        )
        server.executor = Executors.newCachedThreadPool { runnable ->
            Thread(runnable, "gateway-test-server").apply { isDaemon = true }
        }
        server.createContext("/") { exchange ->
            Thread.sleep(2_500)
            val bytes = """{"ok":true}""".toByteArray(Charsets.UTF_8)
            runCatching {
                exchange.sendResponseHeaders(200, bytes.size.toLong())
                exchange.responseBody.use { it.write(bytes) }
            }
        }
        server.start()
        try {
            val client = AazGatewayV1Client(
                tokenProvider = { "token-uji-123456" },
                ioDispatcher = Dispatchers.IO,
                gatewayBaseUrl = "http://127.0.0.1:${server.address.port}",
                connectTimeoutMs = 2_000,
                readTimeoutMs = 400
            )
            val result = client.status()
            assertTrue(result.isFailure)
            val err = result.exceptionOrNull() as GatewayException
            assertEquals(GatewayException.TIMEOUT, err.code)
            assertTrue(err.message!!.contains("tidak menjawab"))
        } finally {
            server.stop(0)
        }
    }

    @Test
    fun `tidak ada secret BuildConfig dan api key default kosong`() {
        assertEquals("", AiProviderConfig().apiKey)
        val buildConfigClass = runCatching {
            Class.forName("org.agenticai.zero.BuildConfig")
        }.getOrNull()
        if (buildConfigClass != null) {
            val secretFields = buildConfigClass.declaredFields.filter { field ->
                val name = field.name.uppercase()
                name.contains("KEY") || name.contains("TOKEN") ||
                    name.contains("SECRET") || name.contains("PASSWORD")
            }
            assertTrue(
                "BuildConfig tidak boleh memuat field secret: $secretFields",
                secretFields.isEmpty()
            )
        }
    }

    @Test
    fun `parser task waiting approval dan status provider perangkat`() {
        val task = AazGatewayV1Client.parseTask(
            JSONObject(
                """{"ok":true,"task":{"id":"t2","goal":"hapus x","department":"quality","status":"WAITING_APPROVAL","plan":[],"approval":{"id":"appr-1"},"result":{"approval_id":"appr-1"}}}"""
            )
        )
        assertEquals("WAITING_APPROVAL", task?.status)
        assertEquals("appr-1", task?.approvalId)

        val status = AazGatewayV1Client.parseStatus(
            JSONObject(
                """{"ok":true,"readiness":"PARTIALLY_READY","pending_approvals":2,"providers":[{"provider":"freellmapi","status":"DEGRADED","detail":"HTTP 401"},{"provider":"llama_cpp","status":"HEALTHY","detail":"HTTP 200"}],"device":{"registered":true,"accessibility_enabled":false,"last_seen_at":"2026-12-12T15:00:00Z"},"departments":[{"department_id":"quality","display_name":"Quality","mapped_agents":"Pengkritik","status":"siap","responsibility":"Review"}],"workers":[{"worker_id":"aaz_crush","status":"READY"}]}"""
            )
        )
        assertTrue(status.reachable)
        assertEquals(2, status.pendingApprovals)
        assertEquals("DEGRADED", status.providerStatuses["freellmapi"])
        assertEquals("HEALTHY", status.providerStatuses["llama_cpp"])
        assertTrue(status.deviceRegistered)
        assertFalse(status.deviceAccessibilityEnabled)
        assertEquals("quality", status.departments.single().id)
    }

    @Test
    fun `persistensi config dan riwayat tidak menyimpan secret`() {
        val config = AiProviderConfig(
            endpoint = "http://127.0.0.1:3001/v1/chat/completions",
            model = "auto",
            apiKey = "kunci-rahasia-uji",
            customHeadersRaw = "Authorization: Bearer kunci-rahasia-uji"
        )
        val encoded = StudioPersistence.encodeProviderConfig(config)
        assertFalse(encoded.contains("kunci-rahasia-uji"))
        val decoded = StudioPersistence.decodeProviderConfig(encoded)
        assertEquals(config.endpoint, decoded?.endpoint)
        assertEquals("", decoded?.apiKey)
        assertEquals("", decoded?.customHeadersRaw)

        val history = listOf(
            GatewayTaskHistoryItem(
                taskId = "task-9",
                goal = "tujuan dengan Bearer abcdefgh12345678 di dalamnya",
                mode = "multi",
                department = "planning",
                status = "COMPLETED",
                summary = "selesai",
                createdAtEpochMs = 123L
            )
        )
        val encodedHistory = StudioPersistence.encodeTaskHistory(history)
        assertFalse(encodedHistory.contains("abcdefgh12345678"))
        val decodedHistory = StudioPersistence.decodeTaskHistory(encodedHistory)
        assertEquals(1, decodedHistory.size)
        assertEquals("task-9", decodedHistory.single().taskId)
        assertEquals("COMPLETED", decodedHistory.single().status)
    }
}
