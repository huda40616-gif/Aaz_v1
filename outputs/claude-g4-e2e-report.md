# Laporan G4 — Uji End-to-End `AgentLoop.start()` (Read-Only)

Tanggal: 2026-12-03  
Lingkungan: Termux, Python 3.14  
Proyek: `~/agentic-ai-zero`  
Sifat: QA read-only. Tidak ada file produksi atau test yang diubah, tidak ada `resume()`, tidak ada tool nyata, dan tidak ada server yang saya mulai atau hentikan.

## 1. Bukti provider dan signature yang dibaca

### Bukti `LLMClient` memakai `LocalLLMProvider`

Perintah:

```sh
grep -n "LocalLLMProvider\|create_provider" runtime/llm_client.py providers/factory.py
```

Output asli:

```text
runtime/llm_client.py:6:from providers.factory import create_provider
runtime/llm_client.py:36:        self.provider = provider or create_provider()
providers/factory.py:5:from providers.local_llm import LocalLLMProvider
providers/factory.py:8:def create_provider(settings: Settings | None = None):
providers/factory.py:17:        return LocalLLMProvider(settings)
```

`providers/factory.py` memilih `LocalLLMProvider(settings)` ketika `settings.provider == "llama_cpp"`, dan `Settings.provider` default-nya `"llama_cpp"`. Bukti tambahan dari eksekusi: skrip mencetak `provider_type: LocalLLMProvider` dan `provider_module: providers.local_llm`.

### Signature yang dibaca sebelum menulis skrip

`agents/agent_loop.py:107`:

```python
    def start(self, prompt: str) -> AgentLoopResult:
        """Mulai sesi baru dan jalankan siklus sampai berhenti atau menunggu izin."""
```

`runtime/agent_runtime.py:36`:

```python
    def __init__(
        self,
        registry: ToolRegistry | None = None,
        audit_path: Path | None = None,
        llm_client: LLMClient | None = None,
        *,
        store: PersistenceStore | None = None,
        database: Path | str | None = None,
        workspace: Path | str | None = None,
        execution_timeout_seconds: int = 30,
    ) -> None:
```

## 2. Catatan path skrip

Owner meminta skrip ditulis di `/tmp/g4_e2e.py`. Di lingkungan ini `/tmp` tidak dapat ditulis:

```text
touch: cannot touch '/tmp/g4_probe': Permission denied
rc=1
```

Karena itu skrip ditulis di direktori sementara yang disetujui harness:

```text
/data/data/com.termux/files/usr/tmp/opencode/g4_e2e.py
```

Pada percobaan pertama, pemanggilan dari root proyek gagal karena direktori skrip yang menjadi `sys.path[0]`, bukan root proyek:

```text
ModuleNotFoundError: No module named 'agents'
rc=1
```

Skrip lalu ditambah `sys.path.insert(0, str(Path.cwd()))` agar dapat dijalankan dari root proyek. Ini hanya perubahan pada skrip uji di direktori sementara, bukan file produksi.

## 3. Skrip uji

Isi pokok skrip:

```python
registry = ToolRegistry()
runtime = AgentRuntime(
    registry=registry,
    audit_path=Path("/data/data/com.termux/files/usr/tmp/opencode/g4_audit.jsonl"),
)
loop = AgentLoop(runtime=runtime, max_iterations=3)

prompt = "Sebutkan satu fakta tentang Indonesia dalam satu kalimat."

for index in range(1, 4):
    result = loop.start(prompt)
    print(f"=== run-{index} ===")
    print(f"status: {result.status}")
    print(f"iterations: {result.iterations}")
    print(f"content: {result.content!r}")
    print(f"error: {result.error!r}")
```

Registry dibuat dengan `ToolRegistry()` tanpa `register`, sehingga kosong. Skrip juga mencetak `runtime.registry.list_tools()` sebagai bukti.

## 4. Output mentah eksekusi

Perintah:

```sh
cd ~/agentic-ai-zero && timeout 180 python /data/data/com.termux/files/usr/tmp/opencode/g4_e2e.py; echo "rc=$?"
```

Output asli:

```text
registry_tools: []
provider_type: LocalLLMProvider
provider_module: providers.local_llm

=== run-1 ===
session_id: 1282005f-b07d-45d3-b57d-c4882487e8d5
status: failed
iterations: 1
content: None
error: 'Permintaan AI gagal: NameError'
approval_id: None
task_id: None

=== run-2 ===
session_id: 60fade4a-be36-42c5-85cb-035a53ce5bba
status: failed
iterations: 1
content: None
error: 'Permintaan AI gagal: NameError'
approval_id: None
task_id: None

=== run-3 ===
session_id: ca1c8cf0-3735-49db-8ca6-44bf143270be
status: failed
iterations: 1
content: None
error: 'Permintaan AI gagal: NameError'
approval_id: None
task_id: None

rc=0
```

`rc=0` hanya berarti skrip selesai mencetak hasil, bukan test lulus. Ketiga run berstatus `failed` dengan `content: None`.

## 5. Pesan asli `NameError`

`AgentLoop` hanya melaporkan `type(exc).__name__`. Untuk mendapatkan pesan asli, saya menjalankan diagnostik read-only yang memanggil `runtime.ask` dengan schema dan pesan yang sama, tanpa mengubah produksi. Output traceback asli:

```text
Traceback (most recent call last):
  File "/data/data/com.termux/files/usr/tmp/opencode/g4_diag.py", line 33, in main
    response = runtime.ask(
    ...<2 lines>...
        response_format=schema,
    )
  File "/data/data/com.termux/files/home/agentic-ai-zero/runtime/agent_runtime.py", line 133, in ask
    response = self.llm.complete(**kwargs)
  File "/data/data/com.termux/files/home/agentic-ai-zero/runtime/llm_client.py", line 71, in complete
    if not _supports_response_format(self.provider):
           ~~~~~~~~~~~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^
  File "/data/data/com.termux/files/home/agentic-ai-zero/runtime/llm_client.py", line 12, in _supports_response_format
    params = inspect.signature(provider.complete).parameters
             ~~~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^
  ...
  File "/data/data/com.termux/files/home/agentic-ai-zero/providers/local_llm.py", line 69, in __annotate__
    response_format: Optional[dict[str, Any]] = None,
                     ^^^^^^^^
NameError: name 'Optional' is not defined
schema: {'oneOf': [{'type': 'object', 'properties': {'final': {'type': 'string'}}, 'required': ['final'], 'additionalProperties': False}]}
=== TRACEBACK ASLI ===
```

Penyebab: `providers/local_llm.py` memakai `Optional` pada anotasi `complete()`, tetapi modul itu hanya mengimpor `Any` dari `typing` (baris 7: `from typing import Any`). Pada Python 3.14, `inspect.signature()` mengevaluasi anotasi dan gagal dengan `NameError` sebelum `provider.complete()` dipanggil.

## 6. Bukti tidak ada request yang terkirim

Audit log runtime dari tiga run:

```text
{"timestamp":"2026-12-03T10:28:05.905239+00:00","event":"llm_request_failed","task_id":null,"status":"error","details":{"error_type":"NameError"}}
{"timestamp":"2026-12-03T10:28:05.905938+00:00","event":"llm_request_failed","task_id":null,"status":"error","details":{"error_type":"NameError"}}
{"timestamp":"2026-12-03T10:28:05.906387+00:00","event":"llm_request_failed","task_id":null,"status":"error","details":{"error_type":"NameError"}}
```

Jumlah event:

```text
llm_request_completed: 0
llm_request_failed: 3
```

Kegagalan terjadi di `runtime/llm_client.py:71` sebelum `provider.complete()` dipanggil, sehingga tidak ada HTTP request yang mencapai llama-server. Ini bukan penolakan parser terhadap jawaban model; parser belum pernah menerima jawaban.

## 7. Status G4

**FAIL.**

Alasan:

- Ketiga run berstatus `failed`, bukan `completed`.
- `content` ketiganya `None` (kosong).
- Penyebabnya `NameError: name 'Optional' is not defined` pada anotasi `providers/local_llm.py:69`, bukan penolakan parser.

Sesuai aturan, saya tidak menambah fallback, tidak melonggarkan parser, dan tidak memperbaiki file produksi. Perbaikan `providers/local_llm.py` memerlukan izin terpisah dari owner.

## 8. Kepatuhan

- Menggunakan `AgentLoop.start()`, bukan `resume()`.
- Registry kosong: `registry_tools: []`.
- Tidak ada tool nyata yang dijalankan.
- Tidak ada shell action dari dalam AgentLoop.
- Tidak ada request ke alamat selain `127.0.0.1`; pada eksekusi ini bahkan tidak ada request yang terkirim.
- Tidak ada file produksi atau test yang diubah.
- Tidak ada `git add`, `commit`, `reset`, `checkout`, atau `stash`.
- Tidak ada pembacaan `.env`, `opencode.json`, atau `freellmapi-secret-plan.json`.
- Tidak ada llama-server yang saya mulai atau hentikan.
- Satu-satunya file baru di dalam proyek adalah laporan ini.
