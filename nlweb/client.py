"""
Чат по заметкам через NLWeb.

client.py шлёт вопрос на POST /ask и печатает ответ сервера.
Инструменты здесь не выбираются: поиск и, при необходимости, LLM
живут в nlweb_server.py.

После ответа клиент по A2A отдаёт вопрос и текст ревьюеру и печатает рецензию.
Ревьюер — отдельный процесс. Если он не запущен, ответ по заметкам всё равно есть.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys

import httpx
from dotenv import load_dotenv

from review_client import ReviewError, request_review

load_dotenv()

NLWEB_URL = os.getenv("NLWEB_URL", "http://127.0.0.1:8400").rstrip("/")
NLWEB_MODE = os.getenv("NLWEB_MODE", "generate").strip().lower() or "generate"


class NlwebError(RuntimeError):
    """NLWeb-сервер не ответил."""


def nlweb_text(data: dict) -> str:
    """Готовый текст из JSON /ask: ответ, резюме или список заметок."""
    mode = str(data.get("mode") or "list")
    answer = str(data.get("answer") or "").strip()
    summary = str(data.get("summary") or "").strip()
    lines: list[str] = []
    for item in data.get("results") or []:
        name = item.get("name") or item.get("url") or "заметка"
        url = item.get("url") or ""
        description = str(item.get("description") or "").strip()
        head = f"## {name}" if not url or url == name else f"## {name}\n{url}"
        lines.append(f"{head}\n{description}".rstrip())
    listing = "\n\n".join(lines)

    if mode == "generate" and answer:
        return answer
    if mode == "summarize" and summary:
        return f"{summary}\n\n{listing}".strip() if listing else summary
    if listing:
        return listing
    return answer or summary or "Ничего не найдено."


async def ask_nlweb(question: str, prev: list[str]) -> str:
    """Один вопрос на POST /ask. Инструменты клиент не вызывает."""
    payload = {
        "query": question,
        "site": "obsidian",
        "mode": NLWEB_MODE,
        "streaming": False,
        "prev": prev,
    }
    print(f"  → NLWeb POST /ask mode={NLWEB_MODE}")
    try:
        async with httpx.AsyncClient(timeout=120) as http:
            response = await http.post(f"{NLWEB_URL}/ask", json=payload)
    except (httpx.ConnectError, httpx.TimeoutException) as exc:
        raise NlwebError(
            f"NLWeb-сервер недоступен ({NLWEB_URL}). Запусти python nlweb_server.py. {exc}"
        ) from exc

    try:
        data = response.json()
    except json.JSONDecodeError as exc:
        raise NlwebError(f"NLWeb вернул не JSON ({response.status_code}).") from exc

    if response.status_code >= 400:
        detail = data.get("error") if isinstance(data, dict) else response.text
        raise NlwebError(f"NLWeb {response.status_code}: {detail}")

    count = len(data.get("results") or []) if isinstance(data, dict) else 0
    print(f"  ← результаты: {count}")
    if not isinstance(data, dict):
        raise NlwebError("NLWeb вернул не объект JSON.")
    if data.get("error") and not (data.get("answer") or data.get("summary") or data.get("results")):
        raise NlwebError(str(data["error"]))
    return nlweb_text(data)


def read_question() -> str | None:
    """Строка из терминала. None — выход."""
    try:
        question = input("Ты: ").strip()
    except (EOFError, KeyboardInterrupt):
        print()
        return None
    if not question or question.lower() in {"exit", "quit", "q"}:
        return None
    return question


async def chat_loop(ask_one) -> None:
    """Цикл: вопрос, печать ответа, ревьюер."""
    print("Спрашивай про заметки. Пустая строка или 'exit' — выход.\n")
    while True:
        question = read_question()
        if question is None:
            break

        try:
            answer = await ask_one(question)
        except NlwebError as exc:
            print(f"  ← {exc}\n")
            continue

        print(f"\nАссистент: {answer}\n")
        print("  → A2A ревьюер")
        try:
            review = await request_review(question, answer)
        except ReviewError as exc:
            print(f"  ← ревью не получено: {exc}\n")
            continue
        print(f"\nРевью:\n{review}\n")


async def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stdin.reconfigure(encoding="utf-8")

    prev: list[str] = []
    print(f"NLWeb: {NLWEB_URL}/ask, mode={NLWEB_MODE}")

    async def ask_one(question: str) -> str:
        answer = await ask_nlweb(question, prev)
        prev.append(question)
        return answer

    await chat_loop(ask_one)


if __name__ == "__main__":
    asyncio.run(main())
