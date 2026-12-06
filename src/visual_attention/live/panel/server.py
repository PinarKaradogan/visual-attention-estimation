"""Yalnız bu bilgisayarda (127.0.0.1) çalışan küçük web sunucusu (standart kütüphane).

Yollar:
    GET  /               panel sayfası
    GET  /api/state      canlı durum (JSON)
    GET  /api/results    toplu sonuçlar (JSON)
    GET  /setup.jpg      kurulum önizlemesi (yalnız kurulum modunda, bellekten; diske yazılmaz)
    POST /api/start      kurulumdan canlıya geç
    POST /api/stop       oturumu bitir
    POST /api/restart    yeni oturum (kurulum ekranına dön)
"""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from typing import Any

from visual_attention.live.panel.state import PanelState

HOST = "127.0.0.1"


def _encode_jpeg(frame: Any) -> bytes | None:
    import cv2

    ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 70])
    return bytes(buf) if ok else None


def make_handler(state: PanelState, results: dict[str, Any], encode=_encode_jpeg):
    page = resources.files("visual_attention.live.panel").joinpath("static/index.html")
    html = page.read_bytes()
    results_body = json.dumps(results, ensure_ascii=False).encode("utf-8")

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args: Any) -> None:  # konsolu kirletme
            pass

        def _send(self, code: int, body: bytes, ctype: str) -> None:
            try:
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass  # sekme kapandı ya da sayfa yenilendi; sunumda konsolu kirletme

        def do_GET(self) -> None:  # noqa: N802
            path = self.path.split("?", 1)[0]
            if path in ("/", "/index.html"):
                self._send(200, html, "text/html; charset=utf-8")
            elif path == "/api/state":
                body = json.dumps(state.snapshot(), ensure_ascii=False).encode("utf-8")
                self._send(200, body, "application/json; charset=utf-8")
            elif path == "/api/results":
                self._send(200, results_body, "application/json; charset=utf-8")
            elif path == "/setup.jpg":
                frame = state.preview()
                jpg = encode(frame) if frame is not None else None
                if jpg is None:
                    self._send(404, b"", "text/plain")
                else:
                    self._send(200, jpg, "image/jpeg")
            else:
                self._send(404, b"", "text/plain")

        def do_POST(self) -> None:  # noqa: N802
            if self.path == "/api/start":
                state.start_requested.set()
                self._send(204, b"", "text/plain")
            elif self.path == "/api/stop":
                state.stop_requested.set()
                self._send(204, b"", "text/plain")
            elif self.path == "/api/restart":
                state.restart_requested.set()
                self._send(204, b"", "text/plain")
            else:
                self._send(404, b"", "text/plain")

    return Handler


def start_server(
    state: PanelState, results: dict[str, Any], port: int = 8765, encode=_encode_jpeg
) -> ThreadingHTTPServer:
    server = ThreadingHTTPServer((HOST, port), make_handler(state, results, encode))
    threading.Thread(target=server.serve_forever, name="panel-http", daemon=True).start()
    return server
