package org.agenticai.zero

import java.util.Locale
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive

sealed class OrchestratorEvent {
    data class Log(
        val agentLabel: String,
        val message: String,
        val isError: Boolean = false
    ) : OrchestratorEvent()

    data class AgentStatusChanged(
        val agentId: String,
        val status: AgentStatus,
        val elapsedMs: Long? = null
    ) : OrchestratorEvent()

    data class StepCompleted(
        val chip: StepOutputChip
    ) : OrchestratorEvent()
}

data class OrchestrationOutcome(
    val finalText: String,
    val totalMs: Long,
    val usedFallback: Boolean = false,
    val fallbackReason: String? = null,
    val workerUsed: String = ""
)

/**
 * Orkestrator langsung Android untuk mode Zero agent dan Multi agent (maksimal 5 langkah berurutan)
 * melalui antarmuka penyedia AI [AiServiceProvider] tanpa bergantung pada file bridge.
 */
class AgenticOrchestrator(
    private val aiProvider: AiServiceProvider
) {

    suspend fun execute(
        mode: StudioMode,
        goal: String,
        agents: List<AgentProfile>,
        providerConfig: AiProviderConfig,
        onEvent: (OrchestratorEvent) -> Unit
    ): OrchestrationOutcome {
        val runStartMs = System.currentTimeMillis()
        return when (mode) {
            StudioMode.ZERO -> executeZeroAgent(goal, providerConfig, runStartMs, onEvent)
            StudioMode.MULTI -> executeMultiAgent(goal, agents, providerConfig, runStartMs, onEvent)
        }
    }

    private suspend fun executeZeroAgent(
        goal: String,
        providerConfig: AiProviderConfig,
        runStartMs: Long,
        onEvent: (OrchestratorEvent) -> Unit
    ): OrchestrationOutcome {
        currentCoroutineContext().ensureActive()
        val endpointUrl = OpenAiCompatibleHttpProvider.resolveChatCompletionsUrl(providerConfig.endpoint)
        onEvent(
            OrchestratorEvent.Log(
                agentLabel = "model",
                message = "Mengirim permintaan langsung ke $endpointUrl (${providerConfig.model.ifBlank { AiProviderConfig.DEFAULT_MODEL }})..."
            )
        )
        val completion = aiProvider.generateWithMetadata(
            AiCompletionRequest(
                systemPrompt = "",
                userPrompt = goal,
                expectJson = false,
                config = providerConfig
            )
        )
        val answer = completion.text.trim()
        val totalMs = maxOf(0L, System.currentTimeMillis() - runStartMs)

        val workerTag = completion.workerUsed.ifBlank {
            providerConfig.gatewayRouteTarget.shortLabel
        }
        if (completion.usedFallback) {
            val reason = completion.fallbackReason ?: "Layanan AI langsung tidak tersedia."
            onEvent(
                OrchestratorEvent.Log(
                    agentLabel = "sistem",
                    message = "Inferensi langsung gagal: $reason Menampilkan respons contoh berlabel (${StudioDefaults.formatSecondsMs(totalMs)}).",
                    isError = true
                )
            )
        } else if (!completion.fallbackReason.isNullOrBlank()) {
            onEvent(
                OrchestratorEvent.Log(
                    agentLabel = "gateway",
                    message = "${completion.fallbackReason} — dijawab oleh $workerTag (${StudioDefaults.formatSecondsMs(totalMs)})."
                )
            )
        } else {
            onEvent(
                OrchestratorEvent.Log(
                    agentLabel = "model",
                    message = "Respons HTTP 200 diterima dari $workerTag (${StudioDefaults.formatSecondsMs(totalMs)})."
                )
            )
        }

        return OrchestrationOutcome(
            finalText = answer,
            totalMs = totalMs,
            usedFallback = completion.usedFallback,
            fallbackReason = completion.fallbackReason,
            workerUsed = workerTag
        )
    }

    private suspend fun executeMultiAgent(
        goal: String,
        agents: List<AgentProfile>,
        providerConfig: AiProviderConfig,
        runStartMs: Long,
        onEvent: (OrchestratorEvent) -> Unit
    ): OrchestrationOutcome {
        val activeAgents = agents.filter { it.active && it.name.isNotBlank() }
        if (activeAgents.isEmpty()) {
            throw IllegalStateException("Tidak ada agen aktif untuk mode Multi agent.")
        }

        val plannerAgent = activeAgents.firstOrNull {
            it.name.trim().equals("Perencana", ignoreCase = true)
        } ?: activeAgents.first()

        var anyFallbackUsed = false
        var lastFallbackReason: String? = null

        currentCoroutineContext().ensureActive()
        onEvent(OrchestratorEvent.AgentStatusChanged(plannerAgent.id, AgentStatus.BEKERJA))
        onEvent(
            OrchestratorEvent.Log(
                agentLabel = plannerAgent.name.lowercase(Locale.ROOT),
                message = "Menyusun rencana maksimal 5 langkah (${activeAgents.size} agen aktif)..."
            )
        )

        val activeListDesc = activeAgents.joinToString("\n") { "- ${it.name}: ${it.role}" }
        val plannerStartedMs = System.currentTimeMillis()
        val plannerOutput = try {
            aiProvider.generateWithMetadata(
                AiCompletionRequest(
                    systemPrompt = "Peran Anda:\n${plannerAgent.name} - ${plannerAgent.role}\n" +
                        "Anda bertugas memecah tujuan menjadi maksimal 5 langkah kerja JSON berurutan.",
                    userPrompt = buildString {
                        appendLine("Daftar agen aktif yang tersedia:")
                        appendLine(activeListDesc)
                        appendLine()
                        appendLine("Balas hanya dengan objek JSON valid berformat:")
                        appendLine("""{"steps": [{"agent": "NamaAgen", "task": "Tugas spesifik untuk agen"}]}""")
                        appendLine("Batasi maksimal 5 langkah dan gunakan hanya nama agen dari daftar aktif di atas.")
                        appendLine()
                        appendLine("Tujuan keseluruhan:")
                        append(goal)
                    },
                    expectJson = true,
                    config = providerConfig
                )
            )
        } catch (ce: CancellationException) {
            onEvent(
                OrchestratorEvent.AgentStatusChanged(
                    agentId = plannerAgent.id,
                    status = AgentStatus.SIAP,
                    elapsedMs = maxOf(0L, System.currentTimeMillis() - plannerStartedMs)
                )
            )
            throw ce
        } catch (t: Throwable) {
            onEvent(
                OrchestratorEvent.AgentStatusChanged(
                    agentId = plannerAgent.id,
                    status = AgentStatus.GAGAL,
                    elapsedMs = maxOf(0L, System.currentTimeMillis() - plannerStartedMs)
                )
            )
            throw t
        }

        if (plannerOutput.usedFallback) {
            anyFallbackUsed = true
            lastFallbackReason = plannerOutput.fallbackReason
            onEvent(
                OrchestratorEvent.Log(
                    agentLabel = "sistem",
                    message = "Perencana gagal memanggil endpoint langsung (${plannerOutput.fallbackReason ?: "kesalahan jaringan"}); memakai rencana contoh.",
                    isError = true
                )
            )
        }

        val plannerElapsedMs = maxOf(0L, System.currentTimeMillis() - plannerStartedMs)
        onEvent(
            OrchestratorEvent.AgentStatusChanged(
                agentId = plannerAgent.id,
                status = AgentStatus.SELESAI,
                elapsedMs = plannerElapsedMs
            )
        )

        var plannedSteps = StudioDefaults.parsePlanSteps(plannerOutput.text, activeAgents)
        if (plannedSteps.isEmpty()) {
            val fallbackAgent = activeAgents.first()
            onEvent(
                OrchestratorEvent.Log(
                    agentLabel = "sistem",
                    message = "Rencana JSON tidak valid atau kosong. Seluruh tugas dikirim ke agen aktif pertama (${fallbackAgent.name})."
                )
            )
            plannedSteps = listOf(PlannedAgentStep(agent = fallbackAgent, task = goal))
        } else {
            onEvent(
                OrchestratorEvent.Log(
                    agentLabel = plannerAgent.name.lowercase(Locale.ROOT),
                    message = "Rencana siap: ${plannedSteps.size} langkah akan dijalankan berurutan."
                )
            )
        }

        var previousOutput = ""
        var lastOutput = ""
        var lastWorkerTag = providerConfig.gatewayRouteTarget.shortLabel
        val cumulativeByAgentId = mutableMapOf<String, Long>()
        cumulativeByAgentId[plannerAgent.id] = plannerElapsedMs

        plannedSteps.forEachIndexed { idx, step ->
            currentCoroutineContext().ensureActive()
            val stepNum = idx + 1
            val agent = step.agent
            val agentLower = agent.name.lowercase(Locale.ROOT)
            val stepStartMs = System.currentTimeMillis()

            onEvent(OrchestratorEvent.AgentStatusChanged(agent.id, AgentStatus.BEKERJA))
            onEvent(
                OrchestratorEvent.Log(
                    agentLabel = agentLower,
                    message = "Menjalankan langkah $stepNum/${plannedSteps.size}: ${step.task}"
                )
            )

            val prevContext = if (previousOutput.isNotBlank()) {
                previousOutput
            } else {
                "(Belum ada hasil langkah sebelumnya)"
            }

            val stepCompletion = try {
                aiProvider.generateWithMetadata(
                    AiCompletionRequest(
                        systemPrompt = "Peran Anda:\n${agent.name} - ${agent.role}\n" +
                            "Berikan jawaban langsung sesuai peran Anda dalam bahasa Indonesia yang jelas dan rapi.",
                        userPrompt = buildString {
                            appendLine("Tujuan keseluruhan:")
                            appendLine(goal)
                            appendLine()
                            appendLine("Tugas saat ini:")
                            appendLine(step.task)
                            appendLine()
                            appendLine("Hasil langkah sebelumnya:")
                            append(prevContext)
                        },
                        expectJson = false,
                        config = providerConfig
                    )
                )
            } catch (ce: CancellationException) {
                val stepElapsed = maxOf(0L, System.currentTimeMillis() - stepStartMs)
                val totalAgentMs = (cumulativeByAgentId[agent.id] ?: 0L) + stepElapsed
                onEvent(OrchestratorEvent.AgentStatusChanged(agent.id, AgentStatus.SIAP, totalAgentMs))
                throw ce
            } catch (t: Throwable) {
                val stepElapsed = maxOf(0L, System.currentTimeMillis() - stepStartMs)
                val totalAgentMs = (cumulativeByAgentId[agent.id] ?: 0L) + stepElapsed
                onEvent(OrchestratorEvent.AgentStatusChanged(agent.id, AgentStatus.GAGAL, totalAgentMs))
                throw t
            }

            val stepOutput = stepCompletion.text.trim()
            val stepElapsedMs = maxOf(0L, System.currentTimeMillis() - stepStartMs)
            val totalAgentMs = (cumulativeByAgentId[agent.id] ?: 0L) + stepElapsedMs
            cumulativeByAgentId[agent.id] = totalAgentMs
            if (stepCompletion.workerUsed.isNotBlank()) {
                lastWorkerTag = stepCompletion.workerUsed
            }

            if (stepCompletion.usedFallback) {
                anyFallbackUsed = true
                lastFallbackReason = stepCompletion.fallbackReason
                onEvent(
                    OrchestratorEvent.Log(
                        agentLabel = agentLower,
                        message = "Langkah $stepNum memakai respons contoh karena endpoint gagal: ${stepCompletion.fallbackReason ?: "tidak tersedia"} (${StudioDefaults.formatSecondsMs(stepElapsedMs)}).",
                        isError = true
                    )
                )
            } else {
                onEvent(
                    OrchestratorEvent.Log(
                        agentLabel = agentLower,
                        message = "Langkah $stepNum selesai (${StudioDefaults.formatSecondsMs(stepElapsedMs)})."
                    )
                )
            }

            onEvent(OrchestratorEvent.AgentStatusChanged(agent.id, AgentStatus.SELESAI, totalAgentMs))
            onEvent(
                OrchestratorEvent.StepCompleted(
                    StepOutputChip(
                        stepIndex = stepNum,
                        agentName = agent.name,
                        task = step.task,
                        output = stepOutput,
                        durationMs = stepElapsedMs
                    )
                )
            )

            previousOutput = stepOutput
            lastOutput = stepOutput
        }

        val totalMs = maxOf(0L, System.currentTimeMillis() - runStartMs)
        return OrchestrationOutcome(
            finalText = lastOutput,
            totalMs = totalMs,
            usedFallback = anyFallbackUsed,
            fallbackReason = lastFallbackReason,
            workerUsed = lastWorkerTag
        )
    }
}
