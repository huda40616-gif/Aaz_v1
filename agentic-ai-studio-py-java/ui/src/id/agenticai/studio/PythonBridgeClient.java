package id.agenticai.studio;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStreamReader;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Duration;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.stream.Stream;
import javax.swing.SwingUtilities;

/**
 * Jembatan komunikasi HTTP localhost + NDJSON streaming antara antarmuka Java
 * dan orkestrator Python (`studio_backend.py`).
 */
public final class PythonBridgeClient {

    public interface RunEventListener {
        void onLog(String agent, String message, boolean isError);
        void onAgentStatus(String agentId, StudioModels.AgentStatus status, long elapsedMs);
        void onResultChunk(String text);
        void onResultFinal(String text);
        void onStepChip(int step, String agent, String output, long durationMs);
        void onDone(long totalMs);
        void onAborted(long totalMs);
        void onError(String code, String message, long totalMs);
    }

    public record HealthStatus(boolean available, String code, String message) {}

    private final Path backendScriptPath;
    private final String sessionToken;
    private final HttpClient httpClient;
    private final ExecutorService executor;
    private Process pythonProcess;
    private int backendPort = -1;
    private volatile CompletableFuture<Void> activeStreamFuture;

    public PythonBridgeClient(Path backendScriptPath) {
        this.backendScriptPath = backendScriptPath;
        this.sessionToken = UUID.randomUUID().toString();
        this.executor = Executors.newCachedThreadPool(r -> {
            Thread t = new Thread(r, "aaz-studio-bridge");
            t.setDaemon(true);
            return t;
        });
        this.httpClient = HttpClient.newBuilder()
            .connectTimeout(Duration.ofSeconds(5))
            .executor(executor)
            .build();
    }

    public synchronized void ensureStarted() throws IOException {
        if (pythonProcess != null && pythonProcess.isAlive() && backendPort > 0) {
            return;
        }
        if (!Files.exists(backendScriptPath)) {
            throw new IOException("Berkas backend Python tidak ditemukan: " + backendScriptPath);
        }

        String pythonBin = System.getenv().getOrDefault("STUDIO_PYTHON", "python3");
        ProcessBuilder pb = new ProcessBuilder(pythonBin, backendScriptPath.toAbsolutePath().toString());
        pb.environment().put("STUDIO_PORT", "0");
        pb.environment().put("STUDIO_TOKEN", sessionToken);
        pb.redirectErrorStream(false);
        pythonProcess = pb.start();

        BufferedReader reader = new BufferedReader(
            new InputStreamReader(pythonProcess.getInputStream(), StandardCharsets.UTF_8)
        );
        String readyLine = reader.readLine();
        if (readyLine == null) {
            throw new IOException("Backend Python berhenti sebelum mengirim status siap.");
        }
        Map<String, Object> parsed = StudioModels.JsonCodec.parseObject(readyLine);
        long port = StudioModels.JsonCodec.num(parsed, "port", -1L);
        if (port <= 0) {
            throw new IOException("Port backend Python tidak valid: " + readyLine);
        }
        this.backendPort = (int) port;
    }

    public HealthStatus checkHealth() {
        try {
            ensureStarted();
            HttpRequest req = HttpRequest.newBuilder()
                .uri(URI.create("http://127.0.0.1:" + backendPort + "/api/health"))
                .timeout(Duration.ofSeconds(4))
                .header("X-Studio-Token", sessionToken)
                .GET()
                .build();
            HttpResponse<String> resp = httpClient.send(req, HttpResponse.BodyHandlers.ofString(StandardCharsets.UTF_8));
            if (resp.statusCode() != 200) {
                return new HealthStatus(false, "error", "Backend Python mengembalikan HTTP " + resp.statusCode());
            }
            Map<String, Object> obj = StudioModels.JsonCodec.parseObject(resp.body());
            return new HealthStatus(
                StudioModels.JsonCodec.bool(obj, "available", false),
                StudioModels.JsonCodec.str(obj, "code", "service_unavailable"),
                StudioModels.JsonCodec.str(obj, "message", "Layanan AI belum tersedia.")
            );
        } catch (Exception ex) {
            return new HealthStatus(false, "service_unavailable", "Layanan AI belum tersedia (" + ex.getMessage() + ").");
        }
    }

    public String startRun(
        StudioModels.ExecutionMode mode,
        String goal,
        List<StudioModels.AgentItem> agents,
        StudioModels.CancellationToken token,
        RunEventListener listener
    ) {
        String runId = UUID.randomUUID().toString();

        CompletableFuture<Void> future = CompletableFuture.runAsync(() -> {
            try {
                ensureStarted();
                Map<String, Object> payload = new LinkedHashMap<>();
                payload.put("run_id", runId);
                payload.put("mode", mode.wireValue);
                payload.put("goal", goal);

                List<Map<String, Object>> agentPayload = new ArrayList<>();
                for (StudioModels.AgentItem item : agents) {
                    Map<String, Object> m = new LinkedHashMap<>();
                    m.put("id", item.id);
                    m.put("name", item.name);
                    m.put("role", item.role);
                    m.put("active", item.active);
                    agentPayload.add(m);
                }
                payload.put("agents", agentPayload);

                HttpRequest req = HttpRequest.newBuilder()
                    .uri(URI.create("http://127.0.0.1:" + backendPort + "/api/run"))
                    .timeout(Duration.ofMinutes(10))
                    .header("Content-Type", "application/json; charset=utf-8")
                    .header("X-Studio-Token", sessionToken)
                    .POST(HttpRequest.BodyPublishers.ofString(
                        StudioModels.JsonCodec.stringify(payload),
                        StandardCharsets.UTF_8
                    ))
                    .build();

                HttpResponse<Stream<String>> resp = httpClient.send(req, HttpResponse.BodyHandlers.ofLines());
                if (resp.statusCode() != 200) {
                    SwingUtilities.invokeLater(() ->
                        listener.onError("error", "Gagal menghubungi orkestrator Python (HTTP " + resp.statusCode() + ").", 0L)
                    );
                    return;
                }

                try (Stream<String> lines = resp.body()) {
                    lines.forEach(line -> {
                        if (token.isCancelled() || line == null || line.isBlank()) {
                            return;
                        }
                        dispatchNdjsonEvent(line, listener);
                    });
                }
            } catch (Exception ex) {
                if (token.isCancelled()) {
                    SwingUtilities.invokeLater(() -> listener.onAborted(0L));
                } else {
                    String msg = ex.getMessage() == null ? "Kesalahan koneksi ke orkestrator Python." : ex.getMessage();
                    SwingUtilities.invokeLater(() -> listener.onError("error", msg, 0L));
                }
            }
        }, executor);

        this.activeStreamFuture = future;
        return runId;
    }

    public void cancelRun(String runId, StudioModels.CancellationToken token) {
        token.cancel();
        CompletableFuture<Void> f = this.activeStreamFuture;
        if (f != null) {
            f.cancel(true);
        }
        if (backendPort <= 0 || runId == null || runId.isBlank()) {
            return;
        }
        executor.submit(() -> {
            try {
                Map<String, Object> payload = new LinkedHashMap<>();
                payload.put("run_id", runId);
                HttpRequest req = HttpRequest.newBuilder()
                    .uri(URI.create("http://127.0.0.1:" + backendPort + "/api/cancel"))
                    .timeout(Duration.ofSeconds(3))
                    .header("Content-Type", "application/json; charset=utf-8")
                    .header("X-Studio-Token", sessionToken)
                    .POST(HttpRequest.BodyPublishers.ofString(
                        StudioModels.JsonCodec.stringify(payload),
                        StandardCharsets.UTF_8
                    ))
                    .build();
                httpClient.send(req, HttpResponse.BodyHandlers.discarding());
            } catch (Exception ignored) {
                // Pembatalan lokal tetap berlaku walau backend sedang menutup koneksi
            }
        });
    }

    private void dispatchNdjsonEvent(String rawLine, RunEventListener listener) {
        Map<String, Object> evt = StudioModels.JsonCodec.parseObject(rawLine);
        String type = StudioModels.JsonCodec.str(evt, "event", "");
        SwingUtilities.invokeLater(() -> {
            switch (type) {
                case "log" -> listener.onLog(
                    StudioModels.JsonCodec.str(evt, "agent", "sistem"),
                    StudioModels.JsonCodec.str(evt, "message", ""),
                    StudioModels.JsonCodec.bool(evt, "is_error", false)
                );
                case "agent_status" -> listener.onAgentStatus(
                    StudioModels.JsonCodec.str(evt, "agent_id", ""),
                    StudioModels.AgentStatus.fromWire(StudioModels.JsonCodec.str(evt, "status", "siap")),
                    StudioModels.JsonCodec.num(evt, "elapsed_ms", -1L)
                );
                case "result_chunk" -> listener.onResultChunk(StudioModels.JsonCodec.str(evt, "text", ""));
                case "result_final" -> listener.onResultFinal(StudioModels.JsonCodec.str(evt, "text", ""));
                case "step_chip" -> listener.onStepChip(
                    (int) StudioModels.JsonCodec.num(evt, "step", 1L),
                    StudioModels.JsonCodec.str(evt, "agent", ""),
                    StudioModels.JsonCodec.str(evt, "output", ""),
                    StudioModels.JsonCodec.num(evt, "duration_ms", 0L)
                );
                case "done" -> listener.onDone(StudioModels.JsonCodec.num(evt, "total_ms", 0L));
                case "aborted" -> listener.onAborted(StudioModels.JsonCodec.num(evt, "total_ms", 0L));
                case "error" -> listener.onError(
                    StudioModels.JsonCodec.str(evt, "code", "error"),
                    StudioModels.JsonCodec.str(evt, "message", "Terjadi kesalahan."),
                    StudioModels.JsonCodec.num(evt, "total_ms", 0L)
                );
                default -> {
                    // Event tidak dikenal diabaikan aman
                }
            }
        });
    }

    public synchronized void shutdown() {
        CompletableFuture<Void> f = this.activeStreamFuture;
        if (f != null) {
            f.cancel(true);
        }
        if (pythonProcess != null && pythonProcess.isAlive()) {
            pythonProcess.destroy();
            try {
                if (!pythonProcess.waitFor(2, java.util.concurrent.TimeUnit.SECONDS)) {
                    pythonProcess.destroyForcibly();
                }
            } catch (InterruptedException ignored) {
                pythonProcess.destroyForcibly();
            }
        }
        executor.shutdownNow();
    }
}
