package org.agenticai.zero

import android.content.Context
import androidx.test.core.app.ApplicationProvider
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35])
class GuidedBridgeRobolectricTest {

    @Test
    fun `app name and v2 indonesian strings match specification`() {
        val context = ApplicationProvider.getApplicationContext<Context>()
        assertEquals("Agentic AI studio", context.getString(R.string.app_name))
        assertEquals("6 Departemen", context.getString(R.string.tab_departments))
        assertEquals("Layanan & Heal", context.getString(R.string.tab_services))
        assertEquals("Gerbang Hapus", context.getString(R.string.tab_delete_gate))
    }

    @Test
    fun `secret vault and secure store save, redact, and clear api key safely`() {
        val context = ApplicationProvider.getApplicationContext<Context>()
        val vault = SecretVault(context)
        vault.saveApiKey("token-uji-robolectric-9999")
        assertEquals("token-uji-robolectric-9999", vault.loadApiKey("fallback"))

        val redacted = Endpoint.redact(
            "Kirim header pakai token-uji-robolectric-9999 ke server",
            activeApiKey = SecureStore.getApiKey(context).ifBlank { "token-uji-robolectric-9999" }
        )
        assertFalse(redacted.contains("token-uji-robolectric-9999"))
        assertTrue(redacted.contains("[REDACTED]"))

        vault.clearApiKey()
        assertEquals("fallback", vault.loadApiKey("fallback"))

        val digestA = FastIntegrityBridge.digestHex("aaz-v2-payload")
        val digestB = FastIntegrityBridge.digestHex("aaz-v2-payload")
        assertEquals(digestA, digestB)
        assertTrue(digestA.length >= 8)
    }

    @Test
    fun `approval repository persists delete requests and redacted audit logs across restarts`() {
        val context = ApplicationProvider.getApplicationContext<Context>()
        val dbName = "test_approvals_${System.nanoTime()}.sqlite3"
        val syntheticKey = "custom-rahasia-xyz-7788"

        val repoSession1 = ApprovalRepository(
            context = context,
            activeKeyProvider = { syntheticKey },
            dbName = dbName
        )
        val item1 = repoSession1.propose(
            target = "workspace/berkas_lama.log",
            reason = "Bersihkan log dengan key $syntheticKey"
        )
        val item2 = repoSession1.propose(
            target = "workspace/cache_penting.bin",
            reason = "Uji penolakan Owner"
        )
        assertEquals(DeleteApprovalStatus.PENDING_OWNER_APPROVAL, item1.status)

        var rejectedExecutorCalled = false
        val rejected = repoSession1.decide(
            id = item2.requestId,
            approve = false,
            executor = {
                rejectedExecutorCalled = true
                true
            }
        )
        assertFalse(rejectedExecutorCalled)
        assertEquals(DeleteApprovalStatus.REJECTED, rejected?.status)
        repoSession1.close()

        // Simulasikan restart APK dengan membuka ulang ApprovalRepository pada file SQLite yang sama
        val repoSession2 = ApprovalRepository(
            context = context,
            activeKeyProvider = { syntheticKey },
            dbName = dbName
        )
        val restored = repoSession2.listDeleteRequests()
        assertEquals(2, restored.size)
        val restoredItem1 = restored.first { it.requestId == item1.requestId }
        val restoredItem2 = restored.first { it.requestId == item2.requestId }
        assertEquals(DeleteApprovalStatus.PENDING_OWNER_APPROVAL, restoredItem1.status)
        assertEquals(DeleteApprovalStatus.REJECTED, restoredItem2.status)
        assertFalse(restoredItem1.reason.contains(syntheticKey))
        assertTrue(restoredItem1.reason.contains("[REDACTED]"))

        // Persetujuan Owner dengan executor mengeksekusi penghapusan dan mencatat audit_log
        var executedTarget: String? = null
        val executed = repoSession2.decide(
            id = item1.requestId,
            approve = true,
            executor = { target ->
                executedTarget = target
                true
            }
        )
        assertEquals("workspace/berkas_lama.log", executedTarget)
        assertEquals(DeleteApprovalStatus.EXECUTED, executed?.status)

        val audits = repoSession2.listAuditLogs()
        assertTrue(audits.any { it.action == "PROPOSE_DELETE" && it.details.contains("[REDACTED]") })
        assertTrue(audits.any { it.action == "REJECT_DELETE" })
        assertTrue(audits.any { it.action == "EXECUTE_DELETE" })
        assertTrue(audits.none { it.details.contains(syntheticKey) })
        repoSession2.close()
        context.deleteDatabase(dbName)
    }

    @Test
    fun `health monitor transitions from offline to recovering to online`() = runBlocking {
        val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
        var backendUp = false
        var recoverCalls = 0
        val monitor = HealthMonitor(
            scope = scope,
            baseUrlProvider = { "http://127.0.0.1:3001/v1" },
            onRecover = {
                recoverCalls++
                backendUp = true
                true
            },
            ioDispatcher = Dispatchers.IO,
            customProbe = { backendUp }
        )
        try {
            assertEquals(ServiceState.UNKNOWN, monitor.state.value)
            val resultState = monitor.probeAndRecoverOnce()
            assertEquals(1, recoverCalls)
            assertEquals(ServiceState.ONLINE, resultState)
            assertEquals(ServiceState.ONLINE, monitor.state.value)
        } finally {
            monitor.stop()
            scope.cancel()
        }
    }
}
