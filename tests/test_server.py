import unittest
from unittest.mock import patch

from starlette.testclient import TestClient

import server


class ServerTest(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(server.app, base_url="http://localhost")

    def upload(self, content, models):
        return self.client.post(
            "/api/predict/batch",
            params={"filename": "tickets.csv", "model": models},
            content=content,
        )

    def test_batch_runs_each_selected_method_and_skips_blank_rows(self):
        def fake_predict(texts, model_name):
            return [[{"group": model_name, "confidence": 0.9}] for _ in texts]

        models = ["Sentence Embeddings", "Logistic Regression"]
        with patch.object(server, "predict", fake_predict):
            rows = self.upload(b"Short description,x\nprinter down,1\n,2\n", models).json()
        self.assertEqual(len(rows), 1)
        self.assertEqual(
            [rows[0]["results"][name]["group"] for name in models],
            models,
        )

    def test_bad_requests_are_rejected(self):
        self.assertEqual(self.upload(b"other\nvalue\n", []).status_code, 400)
        unknown = {"text": "printer", "models": ["../model"]}
        self.assertEqual(self.client.post("/api/predict", json=unknown).status_code, 400)
        foreign = self.client.get("/api/status", headers={"host": "example.com"})
        self.assertEqual(foreign.status_code, 400)


if __name__ == "__main__":
    unittest.main()
