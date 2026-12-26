"""Automated test suite for cli-localagent V3.0."""

from __future__ import annotations

import os
import tempfile
import unittest

from localagent import __version__
from localagent.agent import LocalAgentApp, parse_cli_args
from localagent.config import (
    THEMES,
    AgentConfig,
    is_cloud_model,
    is_coding_task,
    safe_resolve_path,
)
from localagent.memory import (
    consolidate_memory,
    delete_session,
    estimate_tokens,
    list_sessions,
    load_memory,
    load_session,
    record_lesson,
    relevant_lessons_block,
    save_session,
)
from localagent.repomap import build_repo_map_data, build_repo_map_text, extract_symbols
from localagent.tools import AgentToolbox, is_command_blocked


class TestConfigAndSafety(unittest.TestCase):
    def test_version(self) -> None:
        self.assertEqual(__version__, "3.0.0")

    def test_themes_complete(self) -> None:
        for name in ("crimson", "cyber", "emerald", "amber", "nord"):
            self.assertIn(name, THEMES)

    def test_cloud_model_detection(self) -> None:
        self.assertTrue(is_cloud_model("openai/gpt-4o"))
        self.assertTrue(is_cloud_model("anthropic/claude-sonnet-4-5"))
        self.assertTrue(is_cloud_model("gemini/gemini-2.5-flash"))
        self.assertFalse(is_cloud_model("qwen3.5:9b"))
        self.assertFalse(is_cloud_model("qwen2.5-coder:14b"))

    def test_coding_task_detection(self) -> None:
        self.assertTrue(is_coding_task("Fix the bug in app.py"))
        self.assertTrue(is_coding_task("kirjuta python skript"))
        self.assertFalse(is_coding_task("What is the capital of Estonia?"))

    def test_safe_resolve_blocks_traversal(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ok = safe_resolve_path(td, "sub/file.py")
            self.assertTrue(ok.startswith(os.path.abspath(td)))
            with self.assertRaises(ValueError):
                safe_resolve_path(td, "../outside.txt")
            with self.assertRaises(ValueError):
                safe_resolve_path(td, "C:\\Windows\\System32\\cmd.exe")

    def test_command_blocking(self) -> None:
        blocked, _ = is_command_blocked("shutdown /s /t 0")
        self.assertTrue(blocked)
        blocked2, _ = is_command_blocked("format c:")
        self.assertTrue(blocked2)
        ok, _ = is_command_blocked("echo hello world")
        self.assertFalse(ok)


class TestRepoMapAndTools(unittest.TestCase):
    def test_python_and_js_repomap(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            py_file = os.path.join(td, "calc.py")
            with open(py_file, "w", encoding="utf-8") as f:
                f.write("class Calc:\n    def add(self, a, b):\n        return a + b\n\ndef hello(name):\n    return name\n")
            js_file = os.path.join(td, "util.js")
            with open(js_file, "w", encoding="utf-8") as f:
                f.write("export function greet(x) { return x; }\nclass Helper {}\n")

            py_syms = extract_symbols(py_file)
            self.assertTrue(any("Calc" in s for s in py_syms))
            self.assertTrue(any("hello" in s for s in py_syms))

            data = build_repo_map_data(td, force=True)
            self.assertGreaterEqual(len(data), 2)
            text = build_repo_map_text(td)
            self.assertIn("calc.py", text)
            self.assertIn("util.js", text)

    def test_write_read_patch_search_replace(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cfg = AgentConfig(auto_commit=False)
            tb = AgentToolbox(td, cfg)

            res = tb.write_file("hello.py", "def greet(name):\n    return f'hi {name}'\n")
            self.assertTrue(res.startswith("OK:"))

            content = tb.read_file("hello.py", start_line=1, end_line=2)
            self.assertIn("1: def greet(name):", content)

            patch_res = tb.patch_file("hello.py", "hi {name}", "hello {name}")
            self.assertTrue(patch_res.startswith("OK:"))

            sr = tb.apply_search_replace_blocks(
                "hello.py\n<<<<<<< SEARCH\nhello {name}\n=======\nwelcome {name}\n>>>>>>> REPLACE"
            )
            self.assertEqual(sr["applied"], ["hello.py"])
            self.assertEqual(sr["failed"], [])

            hits = tb.search_in_files("welcome")
            self.assertIn("hello.py:2:", hits)


class TestMemoryAndSessions(unittest.TestCase):
    def test_lessons_record_and_consolidate(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            record_lesson(td, "compile_error", "SyntaxError on line 10 in app.py")
            record_lesson(td, "compile_error", "SyntaxError on line 22 in app.py")
            before, after = consolidate_memory(td)
            self.assertEqual(before, 1)
            self.assertEqual(after, 1)
            mem = load_memory(td)
            self.assertEqual(mem["lessons"][0]["count"], 2)
            block = relevant_lessons_block(td, "fix app.py syntaxerror")
            self.assertIn("SyntaxError", block)

    def test_token_estimate_and_session_roundtrip(self) -> None:
        self.assertGreater(estimate_tokens("hello world this is a test"), 0)
        name = save_session(
            "unit-test-v3",
            [{"role": "user", "content": "hi"}],
            "qwen3.5:9b",
            os.getcwd(),
            {"a.py"},
            {"b.py"},
        )
        try:
            loaded = load_session(name)
            self.assertEqual(loaded["model"], "qwen3.5:9b")
            self.assertEqual(loaded["editable_files"], ["a.py"])
            names = [s["name"] for s in list_sessions()]
            self.assertIn(name, names)
        finally:
            self.assertTrue(delete_session(name))


class TestCLIAndApp(unittest.TestCase):
    def test_parse_cli_args(self) -> None:
        args = parse_cli_args(["-m", "openai/gpt-4o", "--theme", "cyber", "--no-auto", "fix", "bug"])
        self.assertEqual(args.model, "openai/gpt-4o")
        self.assertEqual(args.theme, "cyber")
        self.assertTrue(args.no_auto)
        self.assertEqual(args.prompt, ["fix", "bug"])

    def test_app_slash_commands(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cfg = AgentConfig(auto_commit=False, theme="crimson")
            app = LocalAgentApp(td, cfg)
            self.assertTrue(app.handle_command("/theme cyber"))
            self.assertEqual(app.cfg.theme, "cyber")
            self.assertTrue(app.handle_command("/auto"))
            self.assertFalse(app.handle_command("/exit"))


if __name__ == "__main__":
    unittest.main()
