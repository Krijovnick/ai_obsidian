"""
NLWeb-сервер заметок: POST /ask и GET /ask.

Клиент присылает вопрос на естественном языке.
Сервер сам ищет заметки и, в режимах summarize и generate, зовёт LLM.
Сессии нет: прошлые вопросы приходят в поле prev.

Ответ — один JSON (streaming здесь всегда выключен по факту ответа):
  query_id, results[{url, name, site, score, description, schema_object}]
  summary — в режиме summarize
  answer  — в режиме generate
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
from llm import Llm, create_llm

load_dotenv()

SITE_NAME = "obsidian"
_MODES = {"list", "summarize", "generate"}
_KNOWN_SITES = {"obsidian", "all", "*"}

_ANSWER_SYSTEM = """\
Ты отвечаешь по личному хранилищу заметок Obsidian.
Пиши по-русски, кратко и по делу.
Опирайся только на фрагменты заметок. Не выдумывай то, чего в них нет.
Если фрагментов мало — так и скажи.
"""


def parse_prev(value) -> list[str]:
    """prev — список вопросов или строка через запятую, как в протоколе NLWeb."""
    if value is None or value == "":
        return []
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    return [part.strip() for part in str(value).split(",") if part.strip()]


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


def _prompt(query: str, prev: list[str], hits: list[notes.NoteHit], mode: str) -> list[dict]:
    history = "\n".join(f"- {item}" for item in prev) if prev else "(нет)"
    if hits:
        blocks = "\n\n".join(f"## {hit.rel}\n{hit.excerpt}" for hit in hits)
    else:
        blocks = "(совпадений нет)"
    if mode == "summarize":
        task = (
            "Кратко перескажи, что в этих заметках относится к вопросу. "
            "Не добавляй фактов со стороны."
        )
    else:
        task = "Ответь на вопрос по этим заметкам."
    user = (
        f"Прошлые вопросы:\n{history}\n\n"
        f"Вопрос:\n{query}\n\n"
        f"{task}\n\n"
        f"Фрагменты:\n{blocks}"
    )
    return [
        {"role": "system", "content": _ANSWER_SYSTEM},
        {"role": "user", "content": user},
    ]


def handle_ask(payload: dict, llm: Llm | None = None) -> tuple[int, dict]:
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
    prev = parse_prev(payload.get("prev"))
    search_query = str(payload.get("decontextualized_query") or "").strip() or query

    print(f"  → /ask mode={mode} query={query!r} prev={len(prev)}")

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

    shown_site = SITE_NAME
    results = [_result_item(hit, shown_site) for hit in hits]
    body: dict = {"query_id": query_id, "mode": mode, "results": results}

    if mode == "list":
        print(f"  ← results: {len(results)}")
        return 200, body

    if not hits:
        text = f"Ничего не найдено по запросу: {query!r}"
        key = "summary" if mode == "summarize" else "answer"
        body[key] = text
        print("  ← results: 0")
        return 200, body

    try:
        model = llm if llm is not None else create_llm()
        reply = model.chat(_prompt(query, prev, hits, mode), [])
    except ValueError as exc:
        return 500, {"query_id": query_id, "mode": mode, "results": results, "error": str(exc)}
    except Exception as exc:
        return 502, {
            "query_id": query_id,
            "mode": mode,
            "results": results,
            "error": f"LLM не ответила: {exc}",
        }

    text = (reply.content or "").strip() or "(пустой ответ модели)"
    body["summary" if mode == "summarize" else "answer"] = text
    print(f"  ← results: {len(results)}, {mode}: {len(text)} символов")
    return 200, body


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
        # Свой лог печатает handle_ask. Стандартный access-log не дублируем.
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
    print("Режимы: list, summarize, generate. Остановка — Ctrl+C.")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print()
    finally:
        httpd.server_close()


if __name__ == "__main__":
    serve()
