# Laporan Lokasi Konfigurasi Timeout

Tanggal: 2026-12-03 (WIB). Lingkup: `~/agentic-ai-zero`.

## 1. Batasan pelaksanaan

- QA read-only. Satu-satunya file yang ditulis adalah laporan ini.
- Tidak ada perubahan kode, test, konfigurasi, atau skrip.
- Tidak menjalankan test, `AgentLoop.resume()`, atau tool nyata.
- Tidak memulai, menghentikan, atau memulai ulang `llama-server`.
- Tidak ada request jaringan.
- Tidak membaca `.env`, `opencode.json`, `freellmapi-secret-plan.json`, atau environment variable secara keseluruhan.
- Tidak ada `git add/commit/reset/checkout/stash`.
- Perintah langkah 1 dan 2 dijalankan persis seperti yang diminta. Langkah 3 hanya memakai `sed -n` untuk konteks file yang ditemukan pada langkah 1 dan 2.

## 2. Ringkasan temuan

- Definisi default utama untuk timeout provider berada di `runtime/config.py:21`: `timeout_seconds: int = 30`.
- Nilai itu dapat diganti lewat pembacaan `AAZ_TIMEOUT_SECONDS` di `runtime/config.py:57` dengan fallback `"30"`, lalu divalidasi pada rentang 1–120 di `runtime/config.py:62` dan diteruskan ke `Settings` di `runtime/config.py:90`.
- Dua pemakaian di jalur provider:
  - `providers/local_llm.py:131` → `timeout=self.settings.timeout_seconds` pada `http.client.HTTPConnection`.
  - `providers/freellmapi.py:92` → `timeout=self.settings.timeout_seconds` pada `urlopen`.
- Timeout eksekusi/agent merupakan konfigurasi terpisah, bukan timeout HTTP provider:
  - `runtime/agent_runtime.py:45` → default `execution_timeout_seconds = 30`.
  - `runtime/cancellation.py:189` → fallback efektif `timeout_seconds = 300.0` bila tidak ada deadline.
  - `agents/orchestrator.py:61-62` → default `timeout_seconds = 90` dan `per_agent_timeout_seconds = 45`.
- File provider tidak mendefinisikan angka default sendiri; keduanya membaca nilai dari `self.settings.timeout_seconds`.
- Nilai environment tidak dibaca atau ditampilkan pada sesi ini. Yang terlihat hanya literal kode `"AAZ_TIMEOUT_SECONDS"` dan fallback `"30"`.

## 3. Langkah 1 — pencarian `timeout_seconds`

Perintah yang dijalankan:

```bash
grep -rn "timeout_seconds" runtime/ providers/ security/ agents/ router/ 2>/dev/null; echo "rc=$?"
```

Output mentah lengkap:

```text
runtime/config.py:21:    timeout_seconds: int = 30
runtime/config.py:90:            timeout_seconds=timeout,
runtime/agent_runtime.py:45:        execution_timeout_seconds: int = 30,
runtime/agent_runtime.py:63:        self.execution_timeout_seconds = execution_timeout_seconds
runtime/agent_runtime.py:383:        timeout_seconds: int | float | None = None,
runtime/agent_runtime.py:460:        if timeout_seconds is not None:
runtime/agent_runtime.py:461:            cancellation.set_deadline(float(timeout_seconds))
runtime/agent_runtime.py:463:            cancellation.set_deadline(float(self.execution_timeout_seconds))
runtime/agent_runtime.py:504:                timeout_seconds=timeout_seconds,
runtime/cancellation.py:64:    def with_timeout(cls, timeout_seconds: float | None) -> "CancellationToken":
runtime/cancellation.py:65:        if timeout_seconds is None:
runtime/cancellation.py:67:        if timeout_seconds <= 0:
runtime/cancellation.py:69:        return cls(deadline=time.monotonic() + timeout_seconds)
runtime/cancellation.py:75:    def set_deadline(self, timeout_seconds: float) -> None:
runtime/cancellation.py:77:        if timeout_seconds <= 0:
runtime/cancellation.py:81:                self._deadline = time.monotonic() + timeout_seconds
runtime/cancellation.py:172:    timeout_seconds: float | None = None,
runtime/cancellation.py:182:        token = CancellationToken.with_timeout(timeout_seconds)
runtime/cancellation.py:183:    elif timeout_seconds is not None and token.deadline is None:
runtime/cancellation.py:184:        token.set_deadline(timeout_seconds)
runtime/cancellation.py:186:    if timeout_seconds is None and token.deadline is not None:
runtime/cancellation.py:187:        timeout_seconds = max(0.0, token.deadline - time.monotonic())
runtime/cancellation.py:188:    if timeout_seconds is None:
runtime/cancellation.py:189:        timeout_seconds = 300.0
runtime/cancellation.py:191:    if timeout_seconds <= 0:
runtime/cancellation.py:205:    worker.join(timeout_seconds)
providers/freellmapi.py:92:                timeout=self.settings.timeout_seconds,
providers/local_llm.py:131:            timeout=self.settings.timeout_seconds,
agents/orchestrator.py:61:    timeout_seconds: int = 90
agents/orchestrator.py:62:    per_agent_timeout_seconds: int = 45
agents/orchestrator.py:73:        if not 1 <= self.timeout_seconds <= 600:
agents/orchestrator.py:74:            raise ValueError("timeout_seconds tidak valid.")
agents/orchestrator.py:75:        if not 1 <= self.per_agent_timeout_seconds <= 300:
agents/orchestrator.py:76:            raise ValueError("per_agent_timeout_seconds tidak valid.")
agents/orchestrator.py:278:            time.monotonic() + self.config.timeout_seconds
agents/orchestrator.py:281:            float(self.config.timeout_seconds)
agents/orchestrator.py:309:            time.monotonic() + self.config.timeout_seconds
agents/orchestrator.py:965:            time.monotonic() + self.config.timeout_seconds,
agents/orchestrator.py:972:        return min(self.config.per_agent_timeout_seconds, remaining)
rc=0
```

## 4. Langkah 2 — pencarian `timeout` pada file terpilih

Perintah yang dijalankan:

```bash
grep -rn "timeout" runtime/config.py providers/local_llm.py providers/freellmapi.py 2>/dev/null; echo "rc=$?"
```

Output mentah lengkap:

```text
runtime/config.py:21:    timeout_seconds: int = 30
runtime/config.py:57:            timeout = int(os.getenv("AAZ_TIMEOUT_SECONDS", "30"))
runtime/config.py:62:        if not 1 <= timeout <= 120:
runtime/config.py:90:            timeout_seconds=timeout,
providers/local_llm.py:131:            timeout=self.settings.timeout_seconds,
providers/local_llm.py:154:        except (TimeoutError, socket.timeout):
providers/local_llm.py:155:            raise ProviderError("Request ke llama-server timeout.") from None
providers/freellmapi.py:92:                timeout=self.settings.timeout_seconds,
providers/freellmapi.py:103:                "Tidak dapat terhubung ke FreeLLMAPI atau koneksi timeout."
rc=0
```

## 5. Langkah 3 — konteks `sed -n`

Konteks ditampilkan hanya untuk file yang muncul pada langkah 1 dan 2, di sekitar baris yang memuat nilai default atau definisi. Beberapa perintah memakai lebih dari satu rentang `sed -n` agar sekitar 10 baris konteks per titik tetap terlihat; baris yang berdempetan dalam blok output adalah hasil gabungan rentang tersebut.

### 5.1 `runtime/config.py`

Perintah:

```bash
sed -n -e '16,26p' -e '52,62p' -e '85,95p' runtime/config.py
```

Output mentah:

```text
@dataclass(frozen=True, slots=True)
class Settings:
    provider: str = "llama_cpp"
    base_url: str = "http://127.0.0.1:3001/v1"
    local_base_url: str = "http://127.0.0.1:8080"
    timeout_seconds: int = 30
    max_iterations: int = 5
    log_level: str = "INFO"
    workspace: Path = PROJECT_ROOT / "workspace"
    database: Path = PROJECT_ROOT / "data" / "agentic_ai_zero.sqlite3"
    api_key: str | None = field(default=None, repr=False)
                "LLAMA_CPP_BASE_URL",
                local_base_url,
            ).rstrip("/")

        try:
            timeout = int(os.getenv("AAZ_TIMEOUT_SECONDS", "30"))
            iterations = int(os.getenv("AAZ_MAX_ITERATIONS", "5"))
        except ValueError:
            raise ConfigError("Timeout dan iterasi harus berupa angka.") from None

        if not 1 <= timeout <= 120:

        return cls(
            provider=provider,
            base_url=base_url,
            local_base_url=local_base_url,
            timeout_seconds=timeout,
            max_iterations=iterations,
            log_level=log_level,
            workspace=workspace,
            database=database,
            api_key=api_key,
```

### 5.2 `runtime/agent_runtime.py`

Perintah:

```bash
sed -n -e '40,50p' -e '378,388p' -e '455,468p' -e '499,509p' runtime/agent_runtime.py
```

Output mentah:

```text
        llm_client: LLMClient | None = None,
        *,
        store: PersistenceStore | None = None,
        database: Path | str | None = None,
        workspace: Path | str | None = None,
        execution_timeout_seconds: int = 30,
    ) -> None:
        if store is not None and database is not None:
            raise AgentRuntimeError(
                "Gunakan store atau database, bukan keduanya."
            )
        tool_name: str,
        arguments: dict,
        approval_id: str | None = None,
        *,
        cancellation: CancellationToken | None = None,
        timeout_seconds: int | float | None = None,
    ) -> Any:
        """Menjalankan tool setelah pemeriksaan Policy Engine."""

        task = self.tasks.get_task(task_id)

            )

        if cancellation is None:
            cancellation = CancellationToken()

        if timeout_seconds is not None:
            cancellation.set_deadline(float(timeout_seconds))
        elif cancellation.deadline is None:
            cancellation.set_deadline(float(self.execution_timeout_seconds))

        try:
            cancellation.check()
        except CancellationRequested:
            self._transition_cancelled(task_id)
                    tool_name,
                    cancellation=token,
                    **arguments,
                ),
                token=cancellation,
                timeout_seconds=timeout_seconds,
            )
        except CancellationRequested as exc:
            cancellation.acknowledge()
            self._transition_cancelled(task_id, "Dibatalkan secara kooperatif.")
            self.audit.record(
```

### 5.3 `runtime/cancellation.py`

Perintah:

```bash
sed -n -e '59,86p' -e '167,208p' runtime/cancellation.py
```

Output mentah:

```text
        self._deadline = deadline
        self.requested_at: float | None = None
        self.acknowledged_at: float | None = None

    @classmethod
    def with_timeout(cls, timeout_seconds: float | None) -> "CancellationToken":
        if timeout_seconds is None:
            return cls()
        if timeout_seconds <= 0:
            raise ValueError("Timeout harus lebih besar dari nol.")
        return cls(deadline=time.monotonic() + timeout_seconds)

    @property
    def deadline(self) -> float | None:
        return self._deadline

    def set_deadline(self, timeout_seconds: float) -> None:
        """Pasang deadline absolut relatif terhadap waktu sekarang."""
        if timeout_seconds <= 0:
            raise ValueError("Timeout harus lebih besar dari nol.")
        with self._lock:
            if self._deadline is None:
                self._deadline = time.monotonic() + timeout_seconds

    @property
    def requested(self) -> bool:
        with self._lock:
            return self._requested

def execute_with_token(
    fn,
    *,
    token: CancellationToken | None = None,
    timeout_seconds: float | None = None,
    grace_seconds: float = 0.25,
) -> Any:
    """Jalankan callable di worker daemon dengan token dan deadline.

    Jika deadline tercapai, token diminta berhenti. Bila worker masih hidup
    setelah grace period, :class:`CancellationPending` diangkat agar pemanggil
    tidak mengklaim tool sudah berhenti.
    """
    if token is None:
        token = CancellationToken.with_timeout(timeout_seconds)
    elif timeout_seconds is not None and token.deadline is None:
        token.set_deadline(timeout_seconds)

    if timeout_seconds is None and token.deadline is not None:
        timeout_seconds = max(0.0, token.deadline - time.monotonic())
    if timeout_seconds is None:
        timeout_seconds = 300.0

    if timeout_seconds <= 0:
        token.request("deadline_exceeded")
        raise ExecutionTimeout("Deadline eksekusi sudah terlampaui.")

    result: dict[str, Any] = {}

    def target() -> None:
        try:
            result["value"] = fn(token)
        except BaseException as exc:  # diteruskan ke thread pemanggil
            result["error"] = exc

    worker = threading.Thread(target=target, daemon=True)
    worker.start()
    worker.join(timeout_seconds)

    if worker.is_alive():
        token.request("deadline_exceeded")
```

### 5.4 `agents/orchestrator.py`

Perintah:

```bash
sed -n -e '56,80p' -e '273,315p' agents/orchestrator.py
```

Output mentah:

```text

@dataclass(frozen=True, slots=True)
class OrchestratorConfig:
    max_steps: int = 8
    max_iterations: int = 8
    timeout_seconds: int = 90
    per_agent_timeout_seconds: int = 45
    max_retries: int = 1
    max_active_agents: int = 1
    max_messages: int = 32
    persist_memory: bool = False

    def __post_init__(self) -> None:
        if not 1 <= self.max_steps <= 8:
            raise ValueError("max_steps harus antara 1 dan 8.")
        if not 1 <= self.max_iterations <= 20:
            raise ValueError("max_iterations harus antara 1 dan 20.")
        if not 1 <= self.timeout_seconds <= 600:
            raise ValueError("timeout_seconds tidak valid.")
        if not 1 <= self.per_agent_timeout_seconds <= 300:
            raise ValueError("per_agent_timeout_seconds tidak valid.")
        if not 0 <= self.max_retries <= 3:
            raise ValueError("max_retries tidak valid.")
        if self.max_active_agents != 1:
            raise ValueError(
        if dequeued is None or dequeued.id != task.id:
            raise OrchestratorError("Antrean task tidak konsisten.")

        self.tasks.transition(task.id, TaskStatus.PLANNING)
        self._deadlines[task.id] = (
            time.monotonic() + self.config.timeout_seconds
        )
        self._tokens[task.id] = CancellationToken.with_timeout(
            float(self.config.timeout_seconds)
        )

        record = OrchestrationRecord(
            task_id=task.id,
            goal=goal.strip(),
            status="planning",
        )
        self._records[task.id] = record

        self.audit.record(
            "orchestrator_task_started",
            task_id=task.id,
            details={"goal_length": len(record.goal)},
        )

        return self._run(record)

    def approve(self, approval_id: str) -> OrchestrationResult:
        record = self._find_by_approval(approval_id)

        if record.pending_prepared is None or record.pending_step is None:
            raise OrchestratorError("Tidak ada langkah yang menunggu approval.")

        prepared = record.pending_prepared
        step = record.pending_step

        self._deadlines[record.task_id] = (
            time.monotonic() + self.config.timeout_seconds
        )
        token = self._tokens.get(record.task_id)

        try:
            execution = _run_with_timeout(
                lambda: self.executor.approve_and_complete(
```

### 5.5 `providers/local_llm.py`

Perintah:

```bash
sed -n '121,160p' providers/local_llm.py
```

Output mentah:

```text
            }

        try:
            body = json.dumps(payload).encode("utf-8")
        except (TypeError, ValueError):
            raise ProviderError("Request llama.cpp tidak valid.") from None

        connection = http.client.HTTPConnection(
            self._host,
            self._port,
            timeout=self.settings.timeout_seconds,
        )

        try:
            connection.request(
                "POST",
                self._path,
                body=body,
                headers={
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                },
            )
            response = connection.getresponse()
            if not 200 <= response.status < 300:
                raise ProviderError(
                    f"llama-server mengembalikan HTTP {response.status}."
                )
            raw_body = response.read(MAX_RESPONSE_BYTES + 1)
            if len(raw_body) > MAX_RESPONSE_BYTES:
                raise ProviderError("Respons llama-server melebihi batas.")
        except ProviderError:
            raise
        except (TimeoutError, socket.timeout):
            raise ProviderError("Request ke llama-server timeout.") from None
        except (OSError, http.client.HTTPException):
            raise ProviderError(
                "Tidak dapat terhubung ke llama-server lokal."
            ) from None
        finally:
```

### 5.6 `providers/freellmapi.py`

Perintah:

```bash
sed -n '84,110p' providers/freellmapi.py
```

Output mentah:

```text
                "Accept": "application/json",
            },
            method="POST",
        )

        try:
            with urlopen(
                request,
                timeout=self.settings.timeout_seconds,
            ) as response:
                raw_body = response.read()

        except HTTPError as exc:
            raise ProviderError(
                f"FreeLLMAPI mengembalikan HTTP {exc.code}."
            ) from None

        except (URLError, TimeoutError, OSError):
            raise ProviderError(
                "Tidak dapat terhubung ke FreeLLMAPI atau koneksi timeout."
            ) from None

        try:
            data = json.loads(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise ProviderError(
                "Respons FreeLLMAPI bukan JSON yang valid."
```

## 6. Klasifikasi tiap baris

Keterangan kategori:

- **Definisi (default)** — mendeklarasikan field/parameter beserta nilai default.
- **Pembacaan nilai** — membaca, memvalidasi, menyimpan, atau meneruskan nilai timeout.
- **Pemakaian jalur provider** — nilai timeout dipakai pada koneksi/HTTP provider atau penanganan error provider.
- **Pemakaian non-provider** — dipakai untuk deadline/eksekusi internal, bukan koneksi HTTP provider.

| File | Baris | Kode | Kategori | Catatan |
|---|---:|---|---|---|
| runtime/config.py | 21 | `timeout_seconds: int = 30` | Definisi (default) | Default field `Settings.timeout_seconds`; sumber nilai awal untuk provider. |
| runtime/config.py | 57 | `timeout = int(os.getenv("AAZ_TIMEOUT_SECONDS", "30"))` | Pembacaan nilai | Membaca environment dengan fallback `"30"`; nilai environment tidak ditampilkan. |
| runtime/config.py | 62 | `if not 1 <= timeout <= 120:` | Pembacaan nilai | Validasi rentang nilai hasil pembacaan. |
| runtime/config.py | 90 | `timeout_seconds=timeout,` | Pembacaan nilai | Meneruskan nilai tervalidasi ke konstruktor `Settings`. |
| runtime/agent_runtime.py | 45 | `execution_timeout_seconds: int = 30,` | Definisi (default) | Default timeout eksekusi tool, terpisah dari timeout HTTP provider. |
| runtime/agent_runtime.py | 63 | `self.execution_timeout_seconds = execution_timeout_seconds` | Pembacaan nilai | Menyimpan nilai ke instance runtime. |
| runtime/agent_runtime.py | 383 | `timeout_seconds: int | float | None = None,` | Definisi (default) | Parameter opsional; default `None`, bukan angka. |
| runtime/agent_runtime.py | 460 | `if timeout_seconds is not None:` | Pembacaan nilai | Memilih deadline eksplisit bila diberikan. |
| runtime/agent_runtime.py | 461 | `cancellation.set_deadline(float(timeout_seconds))` | Pemakaian non-provider | Memasang deadline dari parameter. |
| runtime/agent_runtime.py | 463 | `cancellation.set_deadline(float(self.execution_timeout_seconds))` | Pemakaian non-provider | Fallback ke default `execution_timeout_seconds`. |
| runtime/agent_runtime.py | 504 | `timeout_seconds=timeout_seconds,` | Pemakaian non-provider | Diteruskan ke eksekutor tool. |
| runtime/cancellation.py | 64 | `def with_timeout(cls, timeout_seconds: float | None) -> "CancellationToken":` | Definisi (default) | Parameter tanpa angka default (default `None`). |
| runtime/cancellation.py | 65 | `if timeout_seconds is None:` | Pembacaan nilai | Cek nilai kosong. |
| runtime/cancellation.py | 67 | `if timeout_seconds <= 0:` | Pembacaan nilai | Validasi nilai. |
| runtime/cancellation.py | 69 | `return cls(deadline=time.monotonic() + timeout_seconds)` | Pemakaian non-provider | Menghitung deadline absolut. |
| runtime/cancellation.py | 75 | `def set_deadline(self, timeout_seconds: float) -> None:` | Definisi (default) | Parameter tanpa angka default. |
| runtime/cancellation.py | 77 | `if timeout_seconds <= 0:` | Pembacaan nilai | Validasi nilai. |
| runtime/cancellation.py | 81 | `self._deadline = time.monotonic() + timeout_seconds` | Pemakaian non-provider | Menyimpan deadline absolut. |
| runtime/cancellation.py | 172 | `timeout_seconds: float | None = None,` | Definisi (default) | Default `None` untuk `execute_with_token`. |
| runtime/cancellation.py | 182 | `token = CancellationToken.with_timeout(timeout_seconds)` | Pemakaian non-provider | Membuat token dengan timeout. |
| runtime/cancellation.py | 183 | `elif timeout_seconds is not None and token.deadline is None:` | Pembacaan nilai | Cek apakah deadline perlu dipasang. |
| runtime/cancellation.py | 184 | `token.set_deadline(timeout_seconds)` | Pemakaian non-provider | Memasang deadline pada token. |
| runtime/cancellation.py | 186 | `if timeout_seconds is None and token.deadline is not None:` | Pembacaan nilai | Menghitung sisa waktu dari deadline. |
| runtime/cancellation.py | 187 | `timeout_seconds = max(0.0, token.deadline - time.monotonic())` | Pembacaan nilai | Mengubah deadline menjadi durasi sisa. |
| runtime/cancellation.py | 188 | `if timeout_seconds is None:` | Pembacaan nilai | Cek fallback. |
| runtime/cancellation.py | 189 | `timeout_seconds = 300.0` | Definisi (default) | **Default fallback efektif 300 detik** bila tidak ada deadline. |
| runtime/cancellation.py | 191 | `if timeout_seconds <= 0:` | Pembacaan nilai | Validasi sebelum eksekusi. |
| runtime/cancellation.py | 205 | `worker.join(timeout_seconds)` | Pemakaian non-provider | Batas tunggu thread worker. |
| providers/freellmapi.py | 92 | `timeout=self.settings.timeout_seconds,` | Pemakaian jalur provider | Diteruskan ke `urlopen` sebagai timeout koneksi FreeLLMAPI. |
| providers/freellmapi.py | 103 | `"Tidak dapat terhubung ke FreeLLMAPI atau koneksi timeout."` | Pemakaian jalur provider | Pesan error; bukan nilai konfigurasi. |
| providers/local_llm.py | 131 | `timeout=self.settings.timeout_seconds,` | Pemakaian jalur provider | Diteruskan ke `http.client.HTTPConnection` untuk llama-server. |
| providers/local_llm.py | 154 | `except (TimeoutError, socket.timeout):` | Pemakaian jalur provider | Penanganan error timeout koneksi. |
| providers/local_llm.py | 155 | `raise ProviderError("Request ke llama-server timeout.") from None` | Pemakaian jalur provider | Pesan error; bukan nilai konfigurasi. |
| agents/orchestrator.py | 61 | `timeout_seconds: int = 90` | Definisi (default) | Default timeout keseluruhan task orkestrasi. |
| agents/orchestrator.py | 62 | `per_agent_timeout_seconds: int = 45` | Definisi (default) | Default timeout per agent. |
| agents/orchestrator.py | 73 | `if not 1 <= self.timeout_seconds <= 600:` | Pembacaan nilai | Validasi rentang 1–600. |
| agents/orchestrator.py | 74 | `raise ValueError("timeout_seconds tidak valid.")` | Pembacaan nilai | Pesan error validasi. |
| agents/orchestrator.py | 75 | `if not 1 <= self.per_agent_timeout_seconds <= 300:` | Pembacaan nilai | Validasi rentang 1–300. |
| agents/orchestrator.py | 76 | `raise ValueError("per_agent_timeout_seconds tidak valid.")` | Pembacaan nilai | Pesan error validasi. |
| agents/orchestrator.py | 278 | `time.monotonic() + self.config.timeout_seconds` | Pemakaian non-provider | Deadline task orkestrasi. |
| agents/orchestrator.py | 281 | `float(self.config.timeout_seconds)` | Pemakaian non-provider | Timeout untuk `CancellationToken`. |
| agents/orchestrator.py | 309 | `time.monotonic() + self.config.timeout_seconds` | Pemakaian non-provider | Deadline saat approval. |
| agents/orchestrator.py | 965 | `time.monotonic() + self.config.timeout_seconds,` | Pemakaian non-provider | Deadline pada jalur orkestrasi lanjutan. |
| agents/orchestrator.py | 972 | `return min(self.config.per_agent_timeout_seconds, remaining)` | Pemakaian non-provider | Membatasi timeout per agent dengan sisa waktu. |

Tidak ada baris pada `security/` atau `router/` yang cocok dengan `timeout_seconds`.

## 7. Kesimpulan lokasi

1. **Sumber konfigurasi timeout HTTP provider**: `runtime/config.py:21` (default `30`), dapat dioverride melalui `AAZ_TIMEOUT_SECONDS` di `runtime/config.py:57`, divalidasi di `runtime/config.py:62`, lalu diteruskan di `runtime/config.py:90`.
2. **Titik pemakaian oleh provider**: `providers/local_llm.py:131` (llama-server) dan `providers/freellmapi.py:92` (FreeLLMAPI). Keduanya membaca `self.settings.timeout_seconds`.
3. **Timeout non-provider yang terpisah**: `runtime/agent_runtime.py:45` (30 detik), `runtime/cancellation.py:189` (fallback 300 detik), dan `agents/orchestrator.py:61-62` (90/45 detik).
4. **Kandidat nilai yang perlu dipertimbangkan bila ada masalah timeout**: `runtime/config.py:21`/`:57` untuk request provider; `runtime/cancellation.py:189` untuk fallback eksekusi; `agents/orchestrator.py:61-62` untuk batas orkestrasi. Belum ada kesimpulan mana yang menjadi penyebab karena tugas ini hanya memetakan lokasi.

## 8. Risiko dan batasan

- Laporan ini tidak membuktikan nilai timeout yang aktif pada runtime, karena nilai environment tidak dibaca.
- `runtime/config.py:57` menunjukkan override environment, tetapi nilai aktualnya tidak diperiksa.
- `agents/orchestrator.py` hanya menampilkan konteks di sekitar definisi dan penggunaan awal; baris 965/972 diklasifikasikan berdasarkan isi baris dari `grep`, bukan pembacaan fungsi penuh.
- Tidak ada test atau reproduksi yang dijalankan, sehingga tidak ada bukti perilaku timeout di runtime.
- Tidak ada perubahan file selain laporan ini.
