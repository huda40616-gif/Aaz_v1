package org.agenticai.zero

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class AiTimeoutsTest {

    private val config = AiProviderConfig(
        connectTimeoutMs = 15_000,
        readTimeoutMs = 60_000
    )

    @Test
    fun `localhost endpoints get long read timeout for local model`() {
        val urls = listOf(
            "http://127.0.0.1:3001/v1/chat/completions",
            "http://127.0.0.1:8080/v1/chat/completions",
            "http://localhost:3001/v1/chat/completions"
        )
        for (url in urls) {
            assertTrue(AiTimeouts.isLocalhostUrl(url))
            assertEquals(10_000, AiTimeouts.effectiveConnectTimeoutMs(config, url))
            assertEquals(300_000, AiTimeouts.effectiveReadTimeoutMs(config, url))
        }
    }

    @Test
    fun `non-local endpoints keep configured timeouts`() {
        val url = "https://api.example.com/v1/chat/completions"
        assertFalse(AiTimeouts.isLocalhostUrl(url))
        assertEquals(15_000, AiTimeouts.effectiveConnectTimeoutMs(config, url))
        assertEquals(60_000, AiTimeouts.effectiveReadTimeoutMs(config, url))
    }

    @Test
    fun `longer configured read timeout is preserved for localhost`() {
        val patient = config.copy(readTimeoutMs = 600_000)
        assertEquals(
            600_000,
            AiTimeouts.effectiveReadTimeoutMs(
                patient,
                "http://127.0.0.1:3001/v1/chat/completions"
            )
        )
    }

    @Test
    fun `invalid url is not treated as localhost`() {
        assertFalse(AiTimeouts.isLocalhostUrl("bukan url"))
        assertEquals(
            60_000,
            AiTimeouts.effectiveReadTimeoutMs(config, "bukan url")
        )
    }

    @Test
    fun `503 guidance mentions local llama_cpp custom provider route`() {
        val friendly = FreeLlmSetup.friendlyNoProviderKeyMessage(
            "Status HTTP 503 dari http://127.0.0.1:3001/v1/chat/completions: " +
                "No candidate model has a configured, usable provider key."
        )
        assertTrue(friendly.contains("Custom provider"))
        assertTrue(friendly.contains("http://127.0.0.1:8080/v1"))
        assertTrue(friendly.contains("qwen2.5-3b-local"))
        assertTrue(friendly.contains("\"local\""))
    }
}
