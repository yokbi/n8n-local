#!/usr/bin/env python3
"""Sahte OpenAI uyumlu sunucu (LiteLLM yerine) ve sahte Ollama /api/chat.

Testler içinden:
    s = SahteModelSunucusu(cevap="özet", hata_429=1).baslat()
    ... s.url  → http://127.0.0.1:<port>/v1
    s.istekler → [{"yol", "govde", "basliklar"}]
    s.durdur()

Elle (gerçek LiteLLM olmadan çalıştırıcıyı denemek için):
    python3 testler/sahte_litellm.py --port 4000
"""

import argparse
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class SahteModelSunucusu:
    def __init__(self, cevap: str = "sahte cevap", hata_429: int = 0, hata_429_modeller=None, port: int = 0):
        self.cevap = cevap
        self.hata_429 = hata_429                    # ilk N istek 429 döner
        self.hata_429_modeller = set(hata_429_modeller or [])  # bu takma adlar her zaman 429
        self.hata_503_modeller = set()
        self.istekler = []
        sunucu = self

        class Isleyici(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _gonder(self, kod, veri, basliklar=None):
                govde = json.dumps(veri, ensure_ascii=False).encode("utf-8")
                self.send_response(kod)
                self.send_header("Content-Type", "application/json")
                for k, v in (basliklar or {}).items():
                    self.send_header(k, v)
                self.send_header("Content-Length", str(len(govde)))
                self.end_headers()
                self.wfile.write(govde)

            def do_POST(self):
                uzunluk = int(self.headers.get("Content-Length") or 0)
                try:
                    govde = json.loads(self.rfile.read(uzunluk).decode("utf-8") or "{}")
                except ValueError:
                    govde = {}
                sunucu.istekler.append({"yol": self.path, "govde": govde, "basliklar": dict(self.headers)})
                model = govde.get("model", "")
                if self.path.endswith("/api/chat"):  # Ollama
                    return self._gonder(200, {"model": model, "message": {"role": "assistant", "content": sunucu.cevap},
                                              "done": True})
                if not self.path.endswith("/chat/completions"):
                    return self._gonder(404, {"error": "yok"})
                if model in sunucu.hata_503_modeller:
                    return self._gonder(503, {"error": {"message": "model kapalı"}})
                if sunucu.hata_429 > 0 or model in sunucu.hata_429_modeller:
                    sunucu.hata_429 = max(0, sunucu.hata_429 - 1)
                    return self._gonder(429, {"error": {"message": "rate limit exceeded"}}, {"Retry-After": "0"})
                self._gonder(200, {
                    "id": "sahte-1", "object": "chat.completion", "model": model,
                    "choices": [{"index": 0, "finish_reason": "stop",
                                 "message": {"role": "assistant", "content": f"[{model}] {sunucu.cevap}"}}],
                    "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
                }, {"x-litellm-response-cost": "0.0012"})

        self.httpd = ThreadingHTTPServer(("127.0.0.1", port), Isleyici)
        self.port = self.httpd.server_address[1]
        self.kok = f"http://127.0.0.1:{self.port}"
        self.url = self.kok + "/v1"

    def baslat(self):
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        return self

    def durdur(self):
        self.httpd.shutdown()
        self.httpd.server_close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Sahte OpenAI uyumlu sunucu")
    ap.add_argument("--port", type=int, default=4000)
    ap.add_argument("--cevap", default="sahte cevap")
    a = ap.parse_args()
    s = SahteModelSunucusu(a.cevap, port=a.port)
    print(f"Dinleniyor: {s.url} (Ctrl+C ile durur)")
    try:
        s.httpd.serve_forever()
    except KeyboardInterrupt:
        pass
