"""
Чат по заметкам через MCP.

  1. Ты пишешь вопрос в терминал
  2. client.py отправляет вопрос в LLM вместе со списком MCP-tools
  3. LLM решает: ответить сразу или вызвать tool (search_notes / read_note / …)
  4. Если tool — client.py вызывает его через MCP (async Client.call_tool)
  5. Результат tool возвращается LLM, затем печатается финальный ответ

После ответа клиент по A2A отдаёт вопрос и текст ревьюеру и печатает рецензию.
Ревьюер — отдельный процесс. Если он не запущен, ответ по заметкам всё равно есть.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from mcp import Client
from mcp.client.stdio import StdioServerParameters

from llm import Llm, create_llm
from review_client import ReviewError, request_review

load_dotenv()

ROOT = Path(__file__).resolve().parent
SERVER_SCRIPT = ROOT / "server.py"

SYSTEM_PROMPT = """\
Ты помощник по личному хранилищу заметок Obsidian.
Отвечай на русском, кратко и по делу.
Если для ответа нужны данные из заметок — используй tools:
  list_notes, search_notes, read_note.
Не выдумывай содержимое заметок: опирайся на результаты tools.
Если ничего не нашлось — так и скажи.
"""


def mcp_tools_to_openai(tools) -> list[dict]:
    """MCP tools/list → формат function-calling (OpenAI-совместимый)."""
    converted = []
    for tool in tools:
        # В mcp 2.x поле называется input_schema (не inputSchema).
        schema = getattr(tool, "input_schema", None) or getattr(
            tool, "inputSchema", None
        )
        converted.append(
            {
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": tool.description or "",
                    "parameters": schema or {"type": "object", "properties": {}},
                },
            }
        )
    return converted


def tool_result_to_text(result) -> str:
    """Достаём текст из CallToolResult MCP."""
    parts: list[str] = []
    for block in result.content or []:
        text = getattr(block, "text", None)
        if text:
            parts.append(text)
    return "\n".join(parts) if parts else str(result)


async def ask(
    mcp_client: Client,
    llm: Llm,
    tools: list[dict],
    question: str,
) -> str:
    """Один вопрос пользователя: цикл LLM ↔ MCP tools."""
    messages: list[dict] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": question},
    ]

    # Несколько раундов: LLM может вызвать tools подряд (поиск → чтение).
    for _ in range(6):
        reply = llm.chat(messages, tools)

        if not reply.wants_tools:
            return reply.content or "(пустой ответ модели)"

        messages.append(
            {
                "role": "assistant",
                "content": reply.content,
                "tool_calls": [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {
                            "name": tc.name,
                            "arguments": json.dumps(
                                tc.arguments, ensure_ascii=False
                            ),
                        },
                    }
                    for tc in reply.tool_calls
                ],
            }
        )

        for tc in reply.tool_calls:
            print(f"  → MCP tool: {tc.name}({tc.arguments})")
            result = await mcp_client.call_tool(tc.name, tc.arguments)
            payload = tool_result_to_text(result)
            print(f"  ← результат: {len(payload)} символов")

            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "content": payload,
                }
            )

    return "Слишком много вызовов tools подряд — остановился."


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

        answer = await ask_one(question)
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

    if not SERVER_SCRIPT.is_file():
        print(f"Не найден server.py: {SERVER_SCRIPT}")
        sys.exit(1)

    try:
        llm = create_llm()
    except ValueError as exc:
        print(exc)
        sys.exit(1)

    # Client запускает server.py как subprocess и говорит с ним по stdio (MCP).
    child_env = os.environ.copy()
    child_env.setdefault("PYTHONIOENCODING", "utf-8")
    server = StdioServerParameters(
        command=sys.executable,
        args=[str(SERVER_SCRIPT)],
        env=child_env,
    )

    print("Подключаюсь к MCP-серверу…")
    async with Client(server) as mcp_client:
        listed = await mcp_client.list_tools()
        mcp_tools = listed.tools
        names = [t.name for t in mcp_tools]
        print(f"Tools от сервера: {names}")
        tools = mcp_tools_to_openai(mcp_tools)

        async def ask_one(question: str) -> str:
            return await ask(mcp_client, llm, tools, question)

        await chat_loop(ask_one)


if __name__ == "__main__":
    asyncio.run(main())
