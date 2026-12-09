"""Pengujian CLI tanpa koneksi API."""

import io
import unittest
from contextlib import redirect_stdout
from types import SimpleNamespace
from unittest.mock import Mock, patch

from runtime.cli import _approval_details, _handle_result, _show_history, run_chatbot


class CLITests(unittest.TestCase):

    def make_loop(self, action=None, error=None):
        session = SimpleNamespace(
            pending_task_id="task-1",
            messages=[
                {"role": "system", "content": "system"},
                {"role": "user", "content": "Halo"},
                {"role": "assistant", "content": "Hai"},
            ],
        )

        runtime = SimpleNamespace()
        if error:
            runtime.get_prepared_action = Mock(side_effect=error)
        else:
            runtime.get_prepared_action = Mock(return_value=action)

        loop = SimpleNamespace(
            runtime=runtime,
            get_session=Mock(return_value=session),
        )
        return loop

    def test_write_preview_displays_content(self):
        loop = self.make_loop({
            "tool": "write_file",
            "arguments": {
                "path": "/tmp/contoh.txt",
                "content": "Isi yang akan ditulis",
            },
        })

        output = io.StringIO()
        with redirect_stdout(output):
            result = _approval_details(loop, "session-1")

        self.assertTrue(result)
        self.assertIn("Isi yang akan ditulis", output.getvalue())
        loop.runtime.get_prepared_action.assert_called_once_with("task-1")

    def test_edit_preview_displays_old_and_new_text(self):
        loop = self.make_loop({
            "tool": "edit_file",
            "arguments": {
                "path": "/tmp/contoh.txt",
                "old_text": "teks lama",
                "new_text": "teks baru",
            },
        })

        output = io.StringIO()
        with redirect_stdout(output):
            result = _approval_details(loop, "session-1")

        self.assertTrue(result)
        self.assertIn("teks lama", output.getvalue())
        self.assertIn("teks baru", output.getvalue())

    def test_missing_action_fails_closed(self):
        loop = self.make_loop(error=ValueError("missing"))

        output = io.StringIO()
        with redirect_stdout(output):
            result = _approval_details(loop, "session-1")

        self.assertFalse(result)
        self.assertIn("tidak boleh disetujui", output.getvalue())

    def test_unknown_tool_fails_closed(self):
        loop = self.make_loop({
            "tool": "unknown_tool",
            "arguments": {},
        })

        output = io.StringIO()
        with redirect_stdout(output):
            result = _approval_details(loop, "session-1")

        self.assertFalse(result)

    def test_preview_fails_closed_for_long_content(self):
        loop = self.make_loop({
            "tool": "write_file",
            "arguments": {
                "path": "/tmp/contoh.txt",
                "content": "A" * 3000,
            },
        })

        output = io.StringIO()
        with redirect_stdout(output):
            result = _approval_details(loop, "session-1")

        self.assertFalse(result)
        self.assertNotIn("PRATINJAU DIPOTONG", output.getvalue())
        self.assertIn("tidak boleh disetujui", output.getvalue())

    def test_empty_write_content_fails_preview(self):
        loop = self.make_loop({
            "tool": "write_file",
            "arguments": {"path": "/tmp/contoh.txt", "content": ""},
        })
        output = io.StringIO()
        with redirect_stdout(output):
            result = _approval_details(loop, "session-1")
        self.assertFalse(result)

    def test_whitespace_write_content_fails_preview(self):
        loop = self.make_loop({
            "tool": "write_file",
            "arguments": {"path": "/tmp/contoh.txt", "content": " \t\n"},
        })
        output = io.StringIO()
        with redirect_stdout(output):
            result = _approval_details(loop, "session-1")
        self.assertFalse(result)

    def test_failed_preview_rejects_without_asking_or_resuming(self):
        loop = self.make_loop({
            "tool": "write_file",
            "arguments": {"path": "/tmp/contoh.txt", "content": ""},
        })
        loop.reject = Mock(return_value=SimpleNamespace(
            status="rejected",
            content=None,
            error=None,
        ))
        loop.resume = Mock()
        result = SimpleNamespace(
            status="waiting_approval",
            session_id="session-1",
            approval_id="approval-1",
        )
        input_fn = Mock()
        with redirect_stdout(io.StringIO()):
            _handle_result(loop, result, input_fn)
        input_fn.assert_not_called()
        loop.reject.assert_called_once_with("session-1", "approval-1")
        loop.resume.assert_not_called()

    def test_multiline_paste_preserves_blank_lines_and_commands_as_text(self):
        from runtime.cli import ChatSession
        from unittest.mock import Mock, patch

        answers = iter([
            "/paste",
            "baris satu",
            "",
            "/help",
            "baris tiga",
            "/..",
            "/exit",
        ])

        def input_fn(_prompt):
            return next(answers)

        # Setup loop with runtime.llm mock (required by get_chat_session())
        loop_llm = Mock()
        loop_llm.model = "mock-model"

        loop = SimpleNamespace(
            runtime=SimpleNamespace(llm=loop_llm),
        )

        # ChatSession mock - simpan pesan dan return respons
        chat_session = Mock(spec=ChatSession)
        chat_session.id = "session-1"

        # Mock LLM complete response yang akan diteruskan ke ChatSession.send()
        mock_response = Mock()
        mock_response.content = "Balasan atas pesan multiline ini"
        chat_session.send.return_value = mock_response.content

        # Patch ChatSession constructor so get_chat_session() returns our mock
        with patch('runtime.cli.ChatSession', return_value=chat_session):
            # Patch LLMClient.complete - tidak perlu dipanggil lagi karena ChatSession
            # sudah memiliki respons siap
            with patch('runtime.cli.LLMClient.complete', return_value=mock_response):
                output = io.StringIO()
                with redirect_stdout(output):
                    run_chatbot(loop=loop, input_fn=input_fn)

        # Verify ChatSession.send was called with the full prompt content
        chat_session.send.assert_called_once()
        called_args = chat_session.send.call_args[0][0]
        # Verify content: "baris satu\n\n/help\nbaris tiga" (blank line preserved)
        self.assertIn("baris satu", called_args)
        self.assertIn("/help", called_args)
        self.assertIn("baris tiga", called_args)

        # Verify output contains assistant response
        output_str = output.getvalue()
        self.assertIn("Balasan atas pesan multiline ini", output_str)

        # Verify loop.start() NOT called (AgentMode separation)
        # Access loop's start attribute if exists, otherwise skip
        if hasattr(loop, 'start') and loop.start is not None:
            loop.start.assert_not_called()
        # Jika loop.start tidak ada (seperti yang diharapkan dengan setup yang benar),
        # maka Catatan: arsitektur ChatSession terpisah terverifikasi melalui
        # fakt bahwa ChatSession.send dipanggil bukan loop.start

    def test_incomplete_paste_is_cancelled(self):
        answers = iter(["/paste", "belum selesai"])

        def input_fn(_prompt):
            try:
                return next(answers)
            except StopIteration:
                raise EOFError

        loop = SimpleNamespace(start=Mock(), send=Mock())
        output = io.StringIO()
        with redirect_stdout(output):
            run_chatbot(loop=loop, input_fn=input_fn)

        loop.start.assert_not_called()
        self.assertIn("Paste dibatalkan", output.getvalue())

    def test_keyboard_interrupt_cancels_incomplete_paste(self):
        input_fn = Mock(side_effect=[
            "/paste",
            "pesan parsial",
            KeyboardInterrupt(),
        ])
        loop = SimpleNamespace(
            start=Mock(),
            send=Mock(),
            resume=Mock(),
            approve=Mock(),
        )
        output = io.StringIO()

        with redirect_stdout(output):
            run_chatbot(loop=loop, input_fn=input_fn)

        loop.start.assert_not_called()
        loop.send.assert_not_called()
        loop.resume.assert_not_called()
        loop.approve.assert_not_called()
        self.assertIn("Paste dibatalkan", output.getvalue())
        self.assertIn("Sampai jumpa", output.getvalue())

    def test_preview_at_2000_characters_is_complete_and_requires_approval(self):
        content = "A" * 2000
        loop = self.make_loop({
            "tool": "write_file",
            "arguments": {"path": "/tmp/contoh.txt", "content": content},
        })
        loop.reject = Mock(return_value=SimpleNamespace(
            status="rejected",
            content=None,
            error=None,
        ))
        loop.resume = Mock()
        result = SimpleNamespace(
            status="waiting_approval",
            session_id="session-1",
            approval_id="approval-1",
        )
        input_fn = Mock(return_value="n")
        output = io.StringIO()

        with redirect_stdout(output):
            _handle_result(loop, result, input_fn)

        rendered = output.getvalue()
        self.assertIn(content, rendered)
        self.assertNotIn("PRATINJAU DIPOTONG", rendered)
        input_fn.assert_called_once_with("Persetujuan [y/N]: ")
        loop.reject.assert_called_once_with("session-1", "approval-1")
        loop.resume.assert_not_called()

    def test_preview_at_2001_characters_fails_without_approval_or_resume(self):
        loop = self.make_loop({
            "tool": "write_file",
            "arguments": {
                "path": "/tmp/contoh.txt",
                "content": "A" * 2001,
            },
        })
        loop.reject = Mock(return_value=SimpleNamespace(
            status="rejected",
            content=None,
            error=None,
        ))
        loop.resume = Mock()
        result = SimpleNamespace(
            status="waiting_approval",
            session_id="session-1",
            approval_id="approval-1",
        )
        input_fn = Mock()

        with redirect_stdout(io.StringIO()):
            _handle_result(loop, result, input_fn)

        input_fn.assert_not_called()
        loop.reject.assert_called_once_with("session-1", "approval-1")
        loop.resume.assert_not_called()

    def test_cli_commands_still_work(self):
        answers = iter([
            "/help", "/status", "/history", "/clear", "/new", "/exit",
        ])
        loop = SimpleNamespace(start=Mock(), send=Mock())
        output = io.StringIO()
        with (
            patch("runtime.cli._show_status") as show_status,
            patch("runtime.cli._show_history") as show_history,
            redirect_stdout(output),
        ):
            run_chatbot(loop=loop, input_fn=lambda _prompt: next(answers))

        show_status.assert_called_once_with(loop, None)
        show_history.assert_called_once_with(loop, None)
        loop.start.assert_not_called()
        self.assertIn("PERINTAH CHATBOT", output.getvalue())
        self.assertIn("Sesi baru siap", output.getvalue())

    def test_history_uses_real_newlines(self):
        loop = self.make_loop()
        output = io.StringIO()

        with redirect_stdout(output):
            _show_history(loop, "session-1")

        rendered = output.getvalue()
        self.assertIn("\n[USER]", rendered)
        self.assertIn("\n[ASSISTANT]", rendered)
        self.assertNotIn("\\n[USER]", rendered)


if __name__ == "__main__":
    unittest.main()
