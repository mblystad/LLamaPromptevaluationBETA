"""Exercise the documented CLI against a synthetic local Ollama response."""
import http.server
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest

ROOT = Path(__file__).resolve().parents[1]


class CLITest(unittest.TestCase):
    def test_generates_a_report(self):
        requests = []

        class OllamaStub(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                requests.append((self.path, data["model"]))
                payload = json.dumps({
                    "model": "llama3",
                    "response": "This is a synthetic reply. It has two sentences.",
                    "done": True,
                }).encode() + b"\n"
                self.send_response(200)
                self.send_header("Content-Type", "application/x-ndjson")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

        with http.server.ThreadingHTTPServer(("127.0.0.1", 0), OllamaStub) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                with tempfile.TemporaryDirectory() as out:
                    env = {k: v for k, v in os.environ.items() if not k.lower().endswith("_proxy")}
                    env["OLLAMA_HOST"] = f"http://127.0.0.1:{server.server_port}"
                    result = subprocess.run(
                        [sys.executable, str(ROOT / "main.py")],
                        cwd=out, text=True, capture_output=True, env=env, timeout=45,
                        input="Explain coffee roasting.\nfood scientist\nLight roast; dark roast\n",
                    )
                    self.assertEqual(result.returncode, 0, result.stderr)
                    report = next(Path(out).glob("results_*.txt")).read_text(encoding="utf-8")
                    for section in ("BASIC", "FEW_SHOT", "CHAIN_OF_THOUGHT", "TREE_OF_THOUGHT",
                                    "SELF_CONSISTENCY", "QUALITATIVE EVALUATION"):
                        self.assertIn(section, report)
                    self.assertEqual(requests, [("/api/generate", "llama3")] * 8)
            finally:
                server.shutdown()
                thread.join()
