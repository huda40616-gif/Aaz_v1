package id.agenticai.studio;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.atomic.AtomicBoolean;

/**
 * Model data in-memory dan utilitas JSON ringan (tanpa pustaka eksternal
 * dan tanpa penyimpanan persisten).
 */
public final class StudioModels {

    private StudioModels() {}

    public enum ExecutionMode {
        ZERO("zero", "Zero agent"),
        MULTI("multi", "Multi agent");

        public final String wireValue;
        public final String label;

        ExecutionMode(String wireValue, String label) {
            this.wireValue = wireValue;
            this.label = label;
        }
    }

    public enum AgentStatus {
        SIAP("siap"),
        BEKERJA("bekerja"),
        SELESAI("selesai"),
        GAGAL("gagal"),
        NONAKTIF("nonaktif");

        public final String label;

        AgentStatus(String label) {
            this.label = label;
        }

        public static AgentStatus fromWire(String value) {
            for (AgentStatus s : values()) {
                if (s.label.equalsIgnoreCase(value)) {
                    return s;
                }
            }
            return SIAP;
        }
    }

    public static final class AgentItem {
        public final String id;
        public final String name;
        public final String role;
        public final boolean builtin;
        public boolean active;
        public AgentStatus status;
        public long elapsedMs;
        public long workStartNano; // 0 jika tidak sedang bekerja

        public AgentItem(String id, String name, String role, boolean builtin) {
            this.id = id;
            this.name = name;
            this.role = role;
            this.builtin = builtin;
            this.active = true;
            this.status = AgentStatus.SIAP;
            this.elapsedMs = 0L;
            this.workStartNano = 0L;
        }

        public long liveElapsedMs() {
            if (status == AgentStatus.BEKERJA && workStartNano > 0L) {
                return elapsedMs + Math.max(0L, (System.nanoTime() - workStartNano) / 1_000_000L);
            }
            return elapsedMs;
        }
    }

    public static final class LogEntry {
        public final String time;
        public final String agent;
        public final String message;
        public final boolean isError;

        public LogEntry(String time, String agent, String message, boolean isError) {
            this.time = time;
            this.agent = agent == null ? "sistem" : agent.toLowerCase();
            this.message = message == null ? "" : message;
            this.isError = isError;
        }
    }

    public static final class StepChipData {
        public final int step;
        public final String agent;
        public final String output;
        public final long durationMs;

        public StepChipData(int step, String agent, String output, long durationMs) {
            this.step = step;
            this.agent = agent;
            this.output = output;
            this.durationMs = durationMs;
        }
    }

    public static final class CancellationToken {
        private final AtomicBoolean cancelled = new AtomicBoolean(false);

        public void cancel() {
            cancelled.set(true);
        }

        public boolean isCancelled() {
            return cancelled.get();
        }
    }

    public static List<AgentItem> createDefaultAgents() {
        List<AgentItem> list = new ArrayList<>();
        list.add(new AgentItem(
            "builtin-perencana",
            "Perencana",
            "Memecah tujuan utama menjadi langkah kerja terstruktur maksimal lima langkah.",
            true
        ));
        list.add(new AgentItem(
            "builtin-peneliti",
            "Peneliti",
            "Mengumpulkan fakta, konteks penting, dan sudut pandang relevan untuk tugas.",
            true
        ));
        list.add(new AgentItem(
            "builtin-penulis",
            "Penulis",
            "Menyusun draf jawaban yang jelas, runtut, dan mudah dipahami.",
            true
        ));
        list.add(new AgentItem(
            "builtin-pengkritik",
            "Pengkritik",
            "Memeriksa akurasi, kelengkapan, dan potensi kelemahan lalu menyempurnakan hasil.",
            true
        ));
        return list;
    }

    public static String formatSeconds(long ms) {
        long safe = Math.max(0L, ms);
        return String.format(java.util.Locale.US, "%04.1f dtk", safe / 1000.0);
    }

    /** Serializer/parser JSON murni JDK standar untuk komunikasi IPC NDJSON. */
    public static final class JsonCodec {
        private final String src;
        private int pos;

        private JsonCodec(String src) {
            this.src = src;
            this.pos = 0;
        }

        public static Map<String, Object> parseObject(String json) {
            if (json == null || json.isBlank()) {
                return new LinkedHashMap<>();
            }
            Object parsed = new JsonCodec(json).readValue();
            if (parsed instanceof Map<?, ?> map) {
                Map<String, Object> out = new LinkedHashMap<>();
                for (Map.Entry<?, ?> entry : map.entrySet()) {
                    out.put(String.valueOf(entry.getKey()), entry.getValue());
                }
                return out;
            }
            return new LinkedHashMap<>();
        }

        public static String str(Map<String, Object> map, String key, String def) {
            Object val = map.get(key);
            return val == null ? def : String.valueOf(val);
        }

        public static boolean bool(Map<String, Object> map, String key, boolean def) {
            Object val = map.get(key);
            if (val instanceof Boolean b) return b;
            return def;
        }

        public static long num(Map<String, Object> map, String key, long def) {
            Object val = map.get(key);
            if (val instanceof Number n) return n.longValue();
            return def;
        }

        public static String stringify(Object value) {
            StringBuilder sb = new StringBuilder();
            writeValue(sb, value);
            return sb.toString();
        }

        private static void writeValue(StringBuilder sb, Object value) {
            if (value == null) {
                sb.append("null");
            } else if (value instanceof Boolean || value instanceof Number) {
                sb.append(value);
            } else if (value instanceof String s) {
                sb.append('"');
                for (int i = 0; i < s.length(); i++) {
                    char c = s.charAt(i);
                    switch (c) {
                        case '"' -> sb.append("\\\"");
                        case '\\' -> sb.append("\\\\");
                        case '\b' -> sb.append("\\b");
                        case '\f' -> sb.append("\\f");
                        case '\n' -> sb.append("\\n");
                        case '\r' -> sb.append("\\r");
                        case '\t' -> sb.append("\\t");
                        default -> {
                            if (c < 0x20) {
                                sb.append(String.format("\\u%04x", (int) c));
                            } else {
                                sb.append(c);
                            }
                        }
                    }
                }
                sb.append('"');
            } else if (value instanceof Map<?, ?> map) {
                sb.append('{');
                boolean first = true;
                for (Map.Entry<?, ?> entry : map.entrySet()) {
                    if (!first) sb.append(',');
                    first = false;
                    writeValue(sb, String.valueOf(entry.getKey()));
                    sb.append(':');
                    writeValue(sb, entry.getValue());
                }
                sb.append('}');
            } else if (value instanceof Iterable<?> iter) {
                sb.append('[');
                boolean first = true;
                for (Object item : iter) {
                    if (!first) sb.append(',');
                    first = false;
                    writeValue(sb, item);
                }
                sb.append(']');
            } else {
                writeValue(sb, String.valueOf(value));
            }
        }

        private void skipWhitespace() {
            while (pos < src.length() && Character.isWhitespace(src.charAt(pos))) {
                pos++;
            }
        }

        private Object readValue() {
            skipWhitespace();
            if (pos >= src.length()) return null;
            char c = src.charAt(pos);
            return switch (c) {
                case '{' -> readObject();
                case '[' -> readArray();
                case '"' -> readString();
                case 't', 'f' -> readBoolean();
                case 'n' -> readNull();
                default -> readNumber();
            };
        }

        private Map<String, Object> readObject() {
            Map<String, Object> map = new LinkedHashMap<>();
            pos++; // '{'
            skipWhitespace();
            if (pos < src.length() && src.charAt(pos) == '}') {
                pos++;
                return map;
            }
            while (pos < src.length()) {
                skipWhitespace();
                String key = readString();
                skipWhitespace();
                if (pos < src.length() && src.charAt(pos) == ':') pos++;
                Object val = readValue();
                map.put(key, val);
                skipWhitespace();
                if (pos < src.length() && src.charAt(pos) == ',') {
                    pos++;
                } else {
                    if (pos < src.length() && src.charAt(pos) == '}') pos++;
                    break;
                }
            }
            return map;
        }

        private List<Object> readArray() {
            List<Object> list = new ArrayList<>();
            pos++; // '['
            skipWhitespace();
            if (pos < src.length() && src.charAt(pos) == ']') {
                pos++;
                return list;
            }
            while (pos < src.length()) {
                list.add(readValue());
                skipWhitespace();
                if (pos < src.length() && src.charAt(pos) == ',') {
                    pos++;
                } else {
                    if (pos < src.length() && src.charAt(pos) == ']') pos++;
                    break;
                }
            }
            return list;
        }

        private String readString() {
            StringBuilder sb = new StringBuilder();
            if (pos < src.length() && src.charAt(pos) == '"') pos++;
            while (pos < src.length()) {
                char c = src.charAt(pos++);
                if (c == '"') break;
                if (c == '\\' && pos < src.length()) {
                    char esc = src.charAt(pos++);
                    switch (esc) {
                        case '"', '\\', '/' -> sb.append(esc);
                        case 'b' -> sb.append('\b');
                        case 'f' -> sb.append('\f');
                        case 'n' -> sb.append('\n');
                        case 'r' -> sb.append('\r');
                        case 't' -> sb.append('\t');
                        case 'u' -> {
                            if (pos + 4 <= src.length()) {
                                sb.append((char) Integer.parseInt(src.substring(pos, pos + 4), 16));
                                pos += 4;
                            }
                        }
                        default -> sb.append(esc);
                    }
                } else {
                    sb.append(c);
                }
            }
            return sb.toString();
        }

        private Boolean readBoolean() {
            if (src.startsWith("true", pos)) {
                pos += 4;
                return Boolean.TRUE;
            }
            pos += 5;
            return Boolean.FALSE;
        }

        private Object readNull() {
            pos += 4;
            return null;
        }

        private Number readNumber() {
            int start = pos;
            while (pos < src.length()) {
                char c = src.charAt(pos);
                if (Character.isDigit(c) || c == '-' || c == '+' || c == '.' || c == 'e' || c == 'E') {
                    pos++;
                } else {
                    break;
                }
            }
            String token = src.substring(start, pos);
            if (token.isEmpty()) return 0L;
            if (token.contains(".") || token.contains("e") || token.contains("E")) {
                return Double.parseDouble(token);
            }
            return Long.parseLong(token);
        }
    }
}
