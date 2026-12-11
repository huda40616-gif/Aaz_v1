package org.agenticai.zero

import android.content.ContentValues
import android.content.Context
import android.database.sqlite.SQLiteDatabase
import android.database.sqlite.SQLiteOpenHelper
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.UUID

/**
 * Skema SQLite bawaan Android (`SQLiteOpenHelper`) khusus untuk persistensi:
 * 1. `delete_requests`: antrean Delete Approval Gate (`PENDING_OWNER_APPROVAL`, `APPROVED`, `REJECTED`, `EXECUTED`)
 * 2. `audit_log`: catatan audit keamanan dengan detail yang selalu disamarkan (`[REDACTED]`).
 *
 * State sesi UI sementara tidak pernah disimpan di database ini.
 */
class ApprovalDatabase(
    context: Context,
    dbName: String = DB_NAME
) : SQLiteOpenHelper(context.applicationContext, dbName, null, DB_VERSION) {

    override fun onCreate(db: SQLiteDatabase) {
        db.execSQL(
            """
            CREATE TABLE IF NOT EXISTS $TABLE_DELETE_REQUESTS (
                id TEXT PRIMARY KEY,
                target TEXT NOT NULL,
                reason TEXT NOT NULL,
                status TEXT NOT NULL,
                created_at INTEGER NOT NULL,
                decided_at INTEGER
            )
            """.trimIndent()
        )
        db.execSQL(
            """
            CREATE TABLE IF NOT EXISTS $TABLE_AUDIT_LOG (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                event TEXT NOT NULL,
                detail_redacted TEXT NOT NULL,
                created_at INTEGER NOT NULL
            )
            """.trimIndent()
        )
        db.execSQL(
            "CREATE INDEX IF NOT EXISTS idx_delete_requests_status_created ON $TABLE_DELETE_REQUESTS(status, created_at DESC)"
        )
        db.execSQL(
            "CREATE INDEX IF NOT EXISTS idx_audit_log_created ON $TABLE_AUDIT_LOG(created_at DESC)"
        )
    }

    override fun onUpgrade(db: SQLiteDatabase, oldVersion: Int, newVersion: Int) {
        onCreate(db)
    }

    companion object {
        const val DB_NAME = "agentic_ai_zero_approvals.sqlite3"
        const val DB_VERSION = 1
        const val TABLE_DELETE_REQUESTS = "delete_requests"
        const val TABLE_AUDIT_LOG = "audit_log"
    }
}

/**
 * Repository thread-safe berbasis SQLite untuk Delete Approval Gate dan Audit Log ter-redaksi.
 * Menjamin penghapusan TIDAK PERNAH dijalankan otomatis sebelum Owner menekan Setujui (`APPROVED`).
 */
class ApprovalRepository(
    context: Context,
    private val activeKeyProvider: () -> String = { SecureStore.getApiKey(context.applicationContext) },
    dbName: String = ApprovalDatabase.DB_NAME
) {
    private val appContext = context.applicationContext
    private val dbHelper = ApprovalDatabase(appContext, dbName)
    private val lock = Any()

    fun propose(
        target: String,
        reason: String,
        requestedBy: String = "apk_v2",
        explicitId: String? = null
    ): DeleteApprovalUiItem = synchronized(lock) {
        val cleanTarget = target.trim()
        require(cleanTarget.isNotEmpty()) { "Target penghapusan tidak boleh kosong." }
        val activeKey = safeActiveKey()
        val cleanReason = Endpoint.redact(
            reason.trim().ifEmpty { "Usulan pembersihan ruang kerja oleh pengguna" },
            activeKey
        )
        val now = System.currentTimeMillis()
        val id = explicitId?.takeIf { it.isNotBlank() }
            ?: "del-${UUID.randomUUID().toString().take(8)}"

        val db = dbHelper.writableDatabase
        db.beginTransaction()
        try {
            val values = ContentValues().apply {
                put("id", id)
                put("target", cleanTarget)
                put("reason", cleanReason)
                put("status", DeleteApprovalStatus.PENDING_OWNER_APPROVAL.name)
                put("created_at", now)
                putNull("decided_at")
            }
            db.insertWithOnConflict(
                ApprovalDatabase.TABLE_DELETE_REQUESTS,
                null,
                values,
                SQLiteDatabase.CONFLICT_REPLACE
            )
            insertAuditRow(
                db = db,
                event = "PROPOSE_DELETE",
                detail = "Usulan penghapusan oleh $requestedBy untuk '$cleanTarget' ($cleanReason) masuk status PENDING_OWNER_APPROVAL.",
                createdAt = now
            )
            db.setTransactionSuccessful()
        } finally {
            db.endTransaction()
        }

        DeleteApprovalUiItem(
            requestId = id,
            targetPath = cleanTarget,
            reason = cleanReason,
            requestedBy = requestedBy,
            status = DeleteApprovalStatus.PENDING_OWNER_APPROVAL,
            createdAt = formatTimestamp(now)
        )
    }

    fun upsertRemotePendingIfMissing(item: DeleteApprovalUiItem) = synchronized(lock) {
        val existing = getByIdUnlocked(item.requestId)
        if (existing != null) return@synchronized
        val now = System.currentTimeMillis()
        val activeKey = safeActiveKey()
        val values = ContentValues().apply {
            put("id", item.requestId)
            put("target", item.targetPath)
            put("reason", Endpoint.redact(item.reason, activeKey))
            put("status", item.status.name)
            put("created_at", now)
            if (item.status == DeleteApprovalStatus.PENDING_OWNER_APPROVAL) {
                putNull("decided_at")
            } else {
                put("decided_at", now)
            }
        }
        dbHelper.writableDatabase.insertWithOnConflict(
            ApprovalDatabase.TABLE_DELETE_REQUESTS,
            null,
            values,
            SQLiteDatabase.CONFLICT_IGNORE
        )
    }

    fun decide(
        id: String,
        approve: Boolean,
        executor: ((String) -> Boolean)? = null
    ): DeleteApprovalUiItem? = synchronized(lock) {
        val current = getByIdUnlocked(id) ?: return@synchronized null
        if (current.status != DeleteApprovalStatus.PENDING_OWNER_APPROVAL) {
            logAuditUnlocked(
                event = "DECIDE_BLOCKED",
                detail = "Permintaan '$id' berada pada status ${current.status.name}; tidak dapat diubah ulang."
            )
            return@synchronized current
        }

        val now = System.currentTimeMillis()
        val db = dbHelper.writableDatabase

        if (!approve) {
            db.beginTransaction()
            try {
                updateDecisionUnlocked(
                    db = db,
                    id = id,
                    status = DeleteApprovalStatus.REJECTED,
                    decidedAt = now
                )
                insertAuditRow(
                    db = db,
                    event = "REJECT_DELETE",
                    detail = "Owner menolak penghapusan '${current.targetPath}'. Executor tidak dipanggil.",
                    createdAt = now
                )
                db.setTransactionSuccessful()
            } finally {
                db.endTransaction()
            }
            return@synchronized current.copy(status = DeleteApprovalStatus.REJECTED)
        }

        // approve == true: catat APPROVED terlebih dahulu sebelum menyentuh executor
        db.beginTransaction()
        try {
            updateDecisionUnlocked(
                db = db,
                id = id,
                status = DeleteApprovalStatus.APPROVED,
                decidedAt = now
            )
            insertAuditRow(
                db = db,
                event = "APPROVE_DELETE",
                detail = "Owner menyetujui penghapusan '${current.targetPath}'.",
                createdAt = now
            )
            db.setTransactionSuccessful()
        } finally {
            db.endTransaction()
        }

        if (executor == null) {
            logAuditUnlocked(
                event = "APPROVE_DELETE_NOT_EXECUTED",
                detail = "Penghapusan '${current.targetPath}' berstatus APPROVED dan menunggu eksekusi eksplisit."
            )
            return@synchronized current.copy(status = DeleteApprovalStatus.APPROVED)
        }

        return@synchronized runExecutorUnlocked(current.copy(status = DeleteApprovalStatus.APPROVED), executor)
    }

    fun executeApproved(
        id: String,
        executor: (String) -> Boolean
    ): Result<DeleteApprovalUiItem> = synchronized(lock) {
        val current = getByIdUnlocked(id)
            ?: return@synchronized Result.failure(IllegalArgumentException("Permintaan '$id' tidak ditemukan."))
        if (current.status != DeleteApprovalStatus.APPROVED) {
            logAuditUnlocked(
                event = "EXECUTE_DELETE_BLOCKED",
                detail = "Eksekusi hapus '$id' diblokir karena status saat ini ${current.status.name}, bukan APPROVED."
            )
            return@synchronized Result.failure(
                IllegalStateException("Penghapusan diblokir: status harus APPROVED oleh Owner terlebih dahulu.")
            )
        }
        val updated = runExecutorUnlocked(current, executor)
        if (updated.status == DeleteApprovalStatus.EXECUTED) {
            Result.success(updated)
        } else {
            Result.failure(IllegalStateException("Eksekusi penghapusan gagal atau tidak dikonfirmasi."))
        }
    }

    fun listDeleteRequests(): List<DeleteApprovalUiItem> = synchronized(lock) {
        val items = mutableListOf<DeleteApprovalUiItem>()
        val db = dbHelper.readableDatabase
        db.rawQuery(
            """
            SELECT id, target, reason, status, created_at
            FROM ${ApprovalDatabase.TABLE_DELETE_REQUESTS}
            ORDER BY created_at DESC
            """.trimIndent(),
            null
        ).use { cursor ->
            while (cursor.moveToNext()) {
                val createdMs = cursor.getLong(4)
                items += DeleteApprovalUiItem(
                    requestId = cursor.getString(0),
                    targetPath = cursor.getString(1),
                    reason = Endpoint.redact(cursor.getString(2), safeActiveKey()),
                    requestedBy = "apk_v2",
                    status = DeleteApprovalStatus.fromWire(cursor.getString(3)),
                    createdAt = formatTimestamp(createdMs)
                )
            }
        }
        items
    }

    fun listAuditLogs(limit: Int = 50): List<AuditLogUiEntry> = synchronized(lock) {
        val safeLimit = limit.coerceIn(1, 500)
        val entries = mutableListOf<AuditLogUiEntry>()
        val db = dbHelper.readableDatabase
        db.rawQuery(
            """
            SELECT id, event, detail_redacted, created_at
            FROM ${ApprovalDatabase.TABLE_AUDIT_LOG}
            ORDER BY id DESC
            LIMIT ?
            """.trimIndent(),
            arrayOf(safeLimit.toString())
        ).use { cursor ->
            while (cursor.moveToNext()) {
                val id = cursor.getLong(0)
                val event = cursor.getString(1)
                val detail = Endpoint.redact(cursor.getString(2), safeActiveKey())
                val ts = formatTimestamp(cursor.getLong(3))
                entries += AuditLogUiEntry(
                    id = "sql-audit-$id",
                    ts = ts,
                    component = "sqlite_gate",
                    action = event,
                    outcome = when {
                        event.contains("REJECT") || event.contains("FAILED") || event.contains("BLOCKED") -> "BLOCKED"
                        event.contains("EXECUTE") -> "EXECUTED"
                        else -> "RECORDED"
                    },
                    details = detail
                )
            }
        }
        entries
    }

    fun logAudit(event: String, detail: String) = synchronized(lock) {
        logAuditUnlocked(event = event, detail = detail)
    }

    fun close() {
        synchronized(lock) {
            dbHelper.close()
        }
    }

    private fun runExecutorUnlocked(
        approvedItem: DeleteApprovalUiItem,
        executor: (String) -> Boolean
    ): DeleteApprovalUiItem {
        val now = System.currentTimeMillis()
        return try {
            val ok = executor(approvedItem.targetPath)
            if (ok) {
                val db = dbHelper.writableDatabase
                db.beginTransaction()
                try {
                    updateDecisionUnlocked(
                        db = db,
                        id = approvedItem.requestId,
                        status = DeleteApprovalStatus.EXECUTED,
                        decidedAt = now
                    )
                    insertAuditRow(
                        db = db,
                        event = "EXECUTE_DELETE",
                        detail = "Penghapusan disetujui selesai dieksekusi untuk '${approvedItem.targetPath}'.",
                        createdAt = now
                    )
                    db.setTransactionSuccessful()
                } finally {
                    db.endTransaction()
                }
                approvedItem.copy(status = DeleteApprovalStatus.EXECUTED)
            } else {
                logAuditUnlocked(
                    event = "APPROVE_DELETE_NOT_EXECUTED",
                    detail = "Executor mengembalikan false untuk '${approvedItem.targetPath}'; status tetap APPROVED."
                )
                approvedItem
            }
        } catch (e: Exception) {
            logAuditUnlocked(
                event = "EXECUTE_DELETE_FAILED",
                detail = "Gagal mengeksekusi '${approvedItem.targetPath}': ${e.localizedMessage ?: e.javaClass.simpleName}"
            )
            approvedItem
        }
    }

    private fun getByIdUnlocked(id: String): DeleteApprovalUiItem? {
        val db = dbHelper.readableDatabase
        db.rawQuery(
            """
            SELECT id, target, reason, status, created_at
            FROM ${ApprovalDatabase.TABLE_DELETE_REQUESTS}
            WHERE id = ?
            LIMIT 1
            """.trimIndent(),
            arrayOf(id)
        ).use { cursor ->
            if (!cursor.moveToFirst()) return null
            return DeleteApprovalUiItem(
                requestId = cursor.getString(0),
                targetPath = cursor.getString(1),
                reason = Endpoint.redact(cursor.getString(2), safeActiveKey()),
                requestedBy = "apk_v2",
                status = DeleteApprovalStatus.fromWire(cursor.getString(3)),
                createdAt = formatTimestamp(cursor.getLong(4))
            )
        }
    }

    private fun updateDecisionUnlocked(
        db: SQLiteDatabase,
        id: String,
        status: DeleteApprovalStatus,
        decidedAt: Long
    ) {
        val values = ContentValues().apply {
            put("status", status.name)
            put("decided_at", decidedAt)
        }
        db.update(
            ApprovalDatabase.TABLE_DELETE_REQUESTS,
            values,
            "id = ?",
            arrayOf(id)
        )
    }

    private fun logAuditUnlocked(event: String, detail: String) {
        val db = dbHelper.writableDatabase
        insertAuditRow(db = db, event = event, detail = detail, createdAt = System.currentTimeMillis())
    }

    private fun insertAuditRow(
        db: SQLiteDatabase,
        event: String,
        detail: String,
        createdAt: Long
    ) {
        val redacted = Endpoint.redact(detail, safeActiveKey())
        val values = ContentValues().apply {
            put("event", event.trim().ifEmpty { "AUDIT_EVENT" })
            put("detail_redacted", redacted)
            put("created_at", createdAt)
        }
        db.insert(ApprovalDatabase.TABLE_AUDIT_LOG, null, values)
    }

    private fun safeActiveKey(): String {
        return try {
            activeKeyProvider().trim()
        } catch (e: Exception) {
            ""
        }
    }

    private fun formatTimestamp(epochMs: Long): String {
        val sdf = SimpleDateFormat("HH:mm:ss", Locale.getDefault())
        return sdf.format(Date(epochMs))
    }
}
