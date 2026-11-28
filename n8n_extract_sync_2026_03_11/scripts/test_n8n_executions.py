#!/usr/bin/env python3
"""Regression tests for execution diagnostics and wrapper output."""

from __future__ import annotations

import importlib
import io
import os
import json
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from contextlib import redirect_stderr, redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))


def load_n8n_executions():
    sys.modules.pop("n8n_executions", None)
    sys.modules.pop("n8n_common", None)
    return importlib.import_module("n8n_executions")


class RetryExecutionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.module = load_n8n_executions()
        self.instance = self.module.InstanceConfig(
            alias="primary",
            base_url="https://n8n.example.com",
            api_key="key",
        )

    def test_retry_waits_up_to_workflow_execution_timeout(self) -> None:
        with patch.object(self.module, "http_json_request", return_value={"id": "new"}) as http:
            result = self.module.retry_execution(
                self.instance,
                "failed-execution",
                load_workflow=True,
            )

        self.assertEqual({"id": "new"}, result)
        http.assert_called_once_with(
            "POST",
            "https://n8n.example.com/api/v1/executions/failed-execution/retry",
            "key",
            payload={"loadWorkflow": True},
            timeout=300,
        )


class ExecutionSafetyTests(unittest.TestCase):
    def test_raw_export_preserves_data_and_refuses_existing_file(self) -> None:
        module = load_n8n_executions()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "synthetic.json"
            module.export_execution(EXECUTION, path)
            self.assertEqual(EXECUTION, json.loads(path.read_text(encoding="utf-8")))
            if os.name != "nt":
                self.assertEqual(0o600, path.stat().st_mode & 0o777)
            with self.assertRaises(FileExistsError):
                module.export_execution({}, path)
            self.assertEqual(EXECUTION, json.loads(path.read_text(encoding="utf-8")))

    @unittest.skipUnless(os.name == "nt", "Windows export paths")
    def test_raw_export_refuses_windows_devices_and_streams(self) -> None:
        module = load_n8n_executions()
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("CON", "synthetic.json:stream"):
                with self.subTest(name=name), self.assertRaises(OSError):
                    module.export_execution(EXECUTION, Path(tmp) / name)


CANARY = "TEST_SYNTHETIC_N8N_CREDENTIAL"
EXECUTION = {
    "id": "42",
    "workflowId": CANARY + "_WORKFLOW_ID",
    "status": "error",
    "finished": False,
    "startedAt": "2026-11-28T01:02:03.000Z",
    "stoppedAt": "2026-11-28T01:02:04.000Z",
    "workflowData": {
        "name": CANARY + "_WORKFLOW",
        "nodes": [{"name": CANARY + "_NODE", "parameters": {"password": CANARY + "_PARAM"}}],
    },
    "data": {"resultData": {
        "runData": {CANARY + "_NODE": [{
            "executionStatus": "error",
            "executionTime": 25,
            "error": {"message": "Received " + CANARY + "_TEXT"},
            "data": {"main": [[{"json": {
                "headers": {"X-Custom-Webhook-Credential": CANARY + "_HEADER"},
                "body": {"value": CANARY + "_BODY"},
                "url": "https://example.invalid/?sig=" + CANARY + "_SIGNED_URL",
                "private": "-----BEGIN PRIVATE KEY-----\n" + CANARY + "_PEM\n-----END PRIVATE KEY-----",
            }}]]},
        }]},
        "lastNodeExecuted": CANARY + "_NODE",
    }},
}


class FixtureHandler(BaseHTTPRequestHandler):
    def log_message(self, *args) -> None:
        pass

    def do_GET(self) -> None:
        self.respond()

    def do_POST(self) -> None:
        self.rfile.read(int(self.headers.get("Content-Length", "0")))
        self.respond()

    def respond(self) -> None:
        path, _, query = self.path.partition("?")
        status = 200
        if path.endswith("/402"):
            self.wfile.write((CANARY + "_BAD_STATUS\\r\\n").encode())
            return
        if self.headers.get("X-N8N-API-KEY") != CANARY:
            status, response = 401, {"message": CANARY + "_AUTH_FAILURE"}
        elif "/403" in path:
            status, response = 403, {"message": CANARY + "_REMOTE_ERROR"}
        elif path.endswith("/400"):
            response = CANARY + "_MALFORMED"
        elif path.endswith("/401"):
            response = {"data": CANARY + "_WRONG_SHAPE"}
        elif path.endswith("/retry"):
            response = {**EXECUTION, "id": "43"}
        elif path.endswith("/stop"):
            response = {"status": CANARY + "_STATUS"}
        elif path.endswith(("/activate", "/deactivate")):
            response = {"active": path.endswith("/activate"), "name": CANARY + "_NAME"}
        elif path.endswith("/42"):
            response = dict(EXECUTION)
            if query != "includeData=true":
                response.pop("data")
        elif path.endswith("/executions"):
            response = {"data": [EXECUTION]}
        else:
            status, response = 403, {"message": CANARY + "_SHARED_HTTP"}
        encoded = (response if isinstance(response, str) else json.dumps(response)).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)


class WrapperSafetyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), FixtureHandler)
        cls.addClassCleanup(cls.server.server_close)
        thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        thread.start()
        cls.addClassCleanup(cls.server.shutdown)
        temporary_directory = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temporary_directory.cleanup)
        cls.temp = temporary_directory.name
        cls.dotenv = str(Path(cls.temp) / "test.env")
        Path(cls.dotenv).touch()
        cls.env = {key: value for key, value in os.environ.items()
                   if not key.upper().startswith(("N8N_", "OPENAI_", "PYTHON"))}
        cls.env.update(
            N8N_PRIMARY_BASE_URL=f"http://127.0.0.1:{cls.server.server_port}/{CANARY}_URL_PATH",
            N8N_PRIMARY_API_KEY=CANARY,
            PYTHONIOENCODING="utf-8",
            NO_PROXY="127.0.0.1",
        )

    def invoke(self, wrapper: list[str], *args: str) -> subprocess.CompletedProcess:
        result = subprocess.run(
            [*wrapper, *args, "--dotenv", self.dotenv],
            cwd=SCRIPT_DIR.parent, env=self.env, stdin=subprocess.DEVNULL,
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=25,
        )
        self.assertFalse(CANARY in result.stdout, "synthetic credential appeared on stdout")
        self.assertFalse(CANARY in result.stderr, "synthetic credential appeared on stderr")
        return result

    def check_wrapper(self, wrapper: list[str]) -> None:
        detail = self.invoke(wrapper, "executions", "--execution-id", "42", "--include-data")
        self.assertEqual(0, detail.returncode)
        self.assertEqual("", detail.stderr)
        self.assertEqual({
            "id": "42", "status": "error", "finished": False,
            "startedAt": "2026-11-28T01:02:03+00:00", "stoppedAt": "2026-11-28T01:02:04+00:00",
            "nodeOutcomes": [{"nodeIndex": 1, "runGroup": 1, "attempt": 1, "status": "error", "durationMs": 25}],
        }, json.loads(detail.stdout))

        plain = self.invoke(wrapper, "executions", "--execution-id", "42")
        self.assertEqual(0, plain.returncode)
        self.assertEqual("", plain.stderr)
        self.assertNotIn("nodeOutcomes", json.loads(plain.stdout))

        for args, expected in (
            (("executions", "--workflow-id", "testWorkflow"), "testWorkflow"),
            (("executions", "--workflow-id", "testWorkflow", "--format", "json"), '"id": "42"'),
            (("retry", "--execution-id", "42", "--dry-run"), "Retry execution 42"),
            (("retry", "--execution-id", "42"), "new execution 43"),
            (("stop", "--execution-id", "42"), "status=unknown"),
            (("activate", "--workflow-id", "testWorkflow"), "is now ACTIVE"),
            (("deactivate", "--workflow-id", "testWorkflow"), "is now INACTIVE"),
        ):
            with self.subTest(args=args):
                result = self.invoke(wrapper, *args)
                self.assertEqual(0, result.returncode)
                self.assertEqual("", result.stderr)
                self.assertIn(expected, result.stdout)

        for args, code, expected in (
            (("executions", "--execution-id", "403", "--include-data"), 1, "HTTP 403"),
            (("executions", "--execution-id", "400"), 1, "Invalid JSON response"),
            (("executions", "--execution-id", "401"), 1, "unexpected API response"),
            (("executions", "--execution-id", "402"), 1, "Invalid HTTP response"),
            (("executions", "--execution-id", "42", "--export-raw", "TEST_should_not_exist.json"), 2, "interactive terminal"),
            (("executions", "--execution-id", "42", "--unredacted", CANARY), 2, "invalid arguments"),
            (("retry", "--execution-id", "403"), 1, "HTTP 403"),
            (("stop", "--execution-id", "403"), 1, "HTTP 403"),
            (("activate", "--workflow-id", "403"), 1, "HTTP 403"),
            (("deactivate", "--workflow-id", "403"), 1, "HTTP 403"),
        ):
            with self.subTest(command=args[0], expected=expected):
                result = self.invoke(wrapper, *args)
                self.assertEqual(code, result.returncode)
                self.assertEqual("", result.stdout)
                self.assertIn(expected, result.stderr)

        with tempfile.TemporaryDirectory(dir=self.temp) as workspace:
            # This command does not enter the execution script's exception handler.
            result = self.invoke(wrapper, "status", "--output-dir", workspace, "--dry-run")
            self.assertEqual(1, result.returncode)
            self.assertIn("HTTP 403", result.stderr)

    def test_interactive_export_cli_dispatch(self) -> None:
        module = load_n8n_executions()
        with tempfile.TemporaryDirectory(dir=self.temp) as directory:
            destination = Path(directory) / "synthetic.json"
            argv = ["n8n_executions.py", "--mode", "executions", "--execution-id", "42",
                    "--export-raw", str(destination), "--dotenv", self.dotenv]
            output, errors = io.StringIO(), io.StringIO()
            with patch.dict(os.environ, self.env, clear=True), patch.object(sys, "argv", argv), \
                 redirect_stdout(output), redirect_stderr(errors), \
                 patch.object(sys.stdin, "isatty", return_value=True), \
                 patch.object(output, "isatty", return_value=True), \
                 patch.object(errors, "isatty", return_value=True):
                module.main()
            self.assertEqual(EXECUTION, json.loads(destination.read_text(encoding="utf-8")))
            self.assertEqual("Raw execution written to the requested local file.\n", output.getvalue())
            self.assertEqual("", errors.getvalue())

    def test_powershell_wrapper(self) -> None:
        powershell = shutil.which("powershell") or shutil.which("pwsh")
        if not powershell:
            self.skipTest("PowerShell wrapper is unavailable")
        self.check_wrapper([powershell, "-NoLogo", "-File", str(SCRIPT_DIR.parent / "n8n.ps1")])

    def test_posix_wrapper(self) -> None:
        if os.name == "nt":
            base = Path(os.environ.get("ProgramFiles", "C:/Program Files"))
            shell = base / "Git/bin/bash.exe"
            if not shell.is_file():
                self.skipTest("Git Bash is unavailable")
            self.check_wrapper([str(shell), "./n8n"])
        else:
            self.check_wrapper(["/bin/sh", "./n8n"])


if __name__ == "__main__":
    unittest.main()
