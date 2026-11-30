"""Exercise the running Ollama Lab UI proxy using Python's standard library."""

import json
import os
import unittest
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from smoke_test import verify_inventory


UI_URL = os.getenv("OLLAMA_UI_URL", "http://127.0.0.1:8085").rstrip("/")
MODEL = os.getenv("OLLAMA_TEST_MODEL", "qwen3:4b")


def request(path, payload=None, timeout=180):
    if payload is None:
        req = Request(UI_URL + path)
    else:
        req = Request(
            UI_URL + path,
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"},
        )
    try:
        return urlopen(req, timeout=timeout)
    except HTTPError as error:
        with error:
            detail = error.read(500).decode(errors="replace").strip()
        raise AssertionError(f"{path} returned HTTP {error.code}: {detail}") from error


class UIProxyTests(unittest.TestCase):
    def test_home_page(self):
        with request("/", timeout=10) as response:
            self.assertIn("text/html", response.headers["Content-Type"])
            self.assertIn(b"Ollama Lab", response.read())

    def check_backend(self, backend):
        prefix = f"/backend/{backend}"
        with request(f"{prefix}/api/tags", timeout=10) as response:
            models = json.load(response)["models"]
        self.assertIn(MODEL, [model["name"] for model in models])

        with request(f"{prefix}/api/show", {"model": MODEL}, timeout=10) as response:
            self.assertIn("tools", json.load(response)["capabilities"])

        payload = {
            "model": MODEL,
            "messages": [
                {"role": "user", "content": "What is 2 + 2? Reply with a single digit."}
            ],
            "stream": True,
            "think": False,
            "options": {"temperature": 0, "num_predict": 512},
        }
        parts = []
        last_chunk = {}
        with request(f"{prefix}/api/chat", payload) as response:
            self.assertEqual(response.headers.get_content_type(), "application/x-ndjson")
            for line in response:
                if not line.strip():
                    continue
                last_chunk = json.loads(line)
                self.assertNotIn("error", last_chunk)
                parts.append(last_chunk.get("message", {}).get("content", ""))
        self.assertIs(last_chunk.get("done"), True, "Chat stream ended before completion")
        answer = "".join(parts).rsplit("</think>", 1)[-1].strip()
        self.assertEqual(answer, "4")
        self.assertEqual(verify_inventory(UI_URL + prefix, MODEL), "37")

    def test_docker_backend(self):
        self.check_backend("docker")

    def test_native_backend(self):
        self.check_backend("native")

    @unittest.skipUnless(os.getenv("OLLAMA_TEST_WEB_SEARCH") == "1", "Live search is opt-in")
    def test_web_search(self):
        with request(
            "/api/web-search", {"query": "Singapore National Library Board"}, timeout=30
        ) as response:
            data = json.load(response)
        self.assertTrue(data["provider"])
        self.assertTrue(data["results"], "The search provider returned no results")
        for result in data["results"]:
            with self.subTest(url=result["url"]):
                url = urlsplit(result["url"])
                self.assertIn(url.scheme, {"http", "https"})
                self.assertTrue(url.hostname)
                self.assertTrue(result["title"])


if __name__ == "__main__":
    unittest.main()
