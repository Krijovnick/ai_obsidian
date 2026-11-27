"""
NLWeb-сервер заметок: POST /ask и GET /ask.

Клиент присылает вопрос на естественном языке.
Сервер ищет заметки и возвращает JSON. Модель он не вызывает:
текст в режимах summarize и generate пишет клиент по полю results.

Сессии нет. Ответ — один JSON:
  query_id, mode, results[{url, name, site, score, description, schema_object}]
"""

from __future__ import annotations

import json
import os
import sys
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from dotenv import load_dotenv

import notes

load_dotenv()

SITE_NAME = "obsidian"
_MODES = {"list", "summarize", "generate"}
_KNOWN_SITES = {"obsidian", "all", "*"}


def _site_token(value) -> str:
    if isinstance(value, list):
        value = value[0] if value else SITE_NAME
    token = str(value or SITE_NAME).strip() or SITE_NAME
    return token


def _result_item(hit: notes.NoteHit, site: str) -> dict:
    article = {
        "@context": "https://schema.org",
        "@type": "Article",
        "name": hit.name,
        "url": hit.rel,
        "text": hit.excerpt,
    }
    return {
        "url": hit.rel,
        "name": hit.name,
        "site": site,
        "score": hit.score,
        "description": hit.snippet,
        "schema_object": article,
    }


def handle_ask(payload: dict) -> tuple[int, dict]:
    """Один запрос /ask. Возвращает HTTP-статус и JSON-тело."""
    if not isinstance(payload, dict):
        return 400, {"error": "Нужен JSON-объект."}

    query = str(payload.get("query") or "").strip()
    query_id = str(payload.get("query_id") or uuid.uuid4())
    mode = str(payload.get("mode") or "list").strip().lower()

    if not query:
        return 400, {"query_id": query_id, "error": "Нужен query."}
    if mode not in _MODES:
        return 400, {
            "query_id": query_id,
            "error": f"Неизвестный mode={mode!r}. Доступны: list, summarize, generate.",
        }

    site = _site_token(payload.get("site"))
    search_query = str(payload.get("decontextualized_query") or "").strip() or query

    print(f"  → /ask mode={mode} query={query!r}")

    if site.lower() not in _KNOWN_SITES:
        body = {
            "query_id": query_id,
            "mode": mode,
            "results": [],
            "answer": f"Сайт {site!r} здесь не подключён. Доступен obsidian.",
        }
        print("  ← сайт не подключён")
        return 200, body

    try:
        hits = notes.find_notes(search_query)
    except FileNotFoundError as exc:
        return 500, {"query_id": query_id, "mode": mode, "error": str(exc)}

    results = [_result_item(hit, SITE_NAME) for hit in hits]
    print(f"  ← results: {len(results)}")
    return 200, {"query_id": query_id, "mode": mode, "results": results}


class AskHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path != "/ask":
            self._send(404, {"error": "Есть только /ask"})
            return
        params = parse_qs(parsed.query, keep_blank_values=True)
        payload = {key: values[0] for key, values in params.items() if values}
        self._reply(payload)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path != "/ask":
            self._send(404, {"error": "Есть только /ask"})
            return
        length = int(self.headers.get("Content-Length", "0") or "0")
        raw = self.rfile.read(length) if length else b""
        if not raw:
            self._send(400, {"error": "Пустое тело. Нужен JSON с полем query."})
            return
        try:
            payload = json.loads(raw.decode("utf-8"))
        except json.JSONDecodeError:
            self._send(400, {"error": "Тело не JSON."})
            return
        self._reply(payload)

    def _reply(self, payload: dict) -> None:
        status, body = handle_ask(payload)
        self._send(status, body)

    def _send(self, status: int, body: dict) -> None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, fmt: str, *args) -> None:
        return


def serve(host: str | None = None, port: int | None = None) -> None:
    bind_host = host or os.getenv("NLWEB_HOST", "127.0.0.1")
    bind_port = port if port is not None else int(os.getenv("NLWEB_PORT", "8400"))
    try:
        httpd = ThreadingHTTPServer((bind_host, bind_port), AskHandler)
    except OSError as exc:
        print(f"Не удалось занять {bind_host}:{bind_port}: {exc}")
        sys.exit(1)

    print(f"NLWeb /ask на http://{bind_host}:{bind_port}/ask")
    print("Сервер возвращает найденные заметки. Текст ответа пишет клиент. Остановка — Ctrl+C.")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print()
    finally:
        httpd.server_close()


if __name__ == "__main__":
    serve()
