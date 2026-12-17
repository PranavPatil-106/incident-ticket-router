import json
import threading
import unittest
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest.mock import patch

from src import embed


class FakeOllama(BaseHTTPRequestHandler):
    status = 200

    def do_POST(self):
        request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        assert request["input"].startswith(embed.TASK)
        self.send_response(self.status)
        self.end_headers()
        self.wfile.write(json.dumps({"embeddings": [[0.6, 0.8]], "error": "x"}).encode())

    def log_message(self, *args):
        pass


class EmbedTest(unittest.TestCase):
    def setUp(self):
        embed._embed.cache_clear()
        self.addCleanup(embed._embed.cache_clear)
        self.server = HTTPServer(("127.0.0.1", 0), FakeOllama)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.connect_to(self.server.server_port)

    def connect_to(self, port):
        patcher = patch.object(
            embed, "HTTPConnection", lambda host, _, timeout: HTTPConnection(host, port, timeout=timeout)
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_one_vector_per_text(self):
        self.assertEqual(embed.SentenceEmbedder().transform(["a", "b"]).shape, (2, 2))

    def test_missing_model_says_how_to_get_it(self):
        with patch.object(FakeOllama, "status", 404):
            with self.assertRaisesRegex(OSError, "ollama pull nomic-embed-text"):
                embed.SentenceEmbedder().transform(["a"])

    def test_ollama_not_running_is_explained(self):
        with patch.object(embed, "HTTPConnection") as connection:
            connection.return_value.request.side_effect = ConnectionRefusedError
            with self.assertRaisesRegex(OSError, "not running"):
                embed.SentenceEmbedder().transform(["a"])


if __name__ == "__main__":
    unittest.main()
