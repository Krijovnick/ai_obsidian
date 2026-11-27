"""
MCP-сервер для Obsidian-хранилища.

Это SERVER в терминах MCP:
  Host (менеджер + DeepSeek)  →  Client (SDK)  →  HTTP /mcp (этот файл)

Сервер не вызывает LLM. Он только отдаёт данные через tools.
Клиент подключается по адресу и может быть на другой машине.
Чтение файлов живёт в notes.py.
LLM решает, какой tool вызвать — это делает host в client.py.
"""

from __future__ import annotations

import os

from dotenv import load_dotenv
from mcp.server import MCPServer

import notes

load_dotenv()

mcp = MCPServer(
    "obsidian-notes",
    instructions=(
        "Инструменты для чтения заметок Obsidian. "
        "Сначала ищи (search_notes / list_notes), потом читай (read_note)."
    ),
)


@mcp.tool()
def list_notes(limit: int = 50) -> str:
    """Список заметок (.md) в хранилище Obsidian.

    Args:
        limit: максимум заметок в ответе (по умолчанию 50).
    """
    return notes.list_notes(limit)


@mcp.tool()
def search_notes(query: str, limit: int = 10) -> str:
    """Поиск подстроки в названиях и тексте заметок (без учёта регистра).

    Args:
        query: что искать, например "гарбузов" или "архитектура выбора".
        limit: сколько совпадений вернуть (по умолчанию 10).
    """
    return notes.search_notes(query, limit)


@mcp.tool()
def read_note(path: str) -> str:
    """Прочитать содержимое одной заметки по относительному пути.

    Args:
        path: путь относительно vault, например "Naming policies.md"
              или "Основные темы/что-то.md".
    """
    return notes.read_note(path)


if __name__ == "__main__":
    # HTTP, чтобы клиент был на другой машине. Адрес задаёт он сам, через MCP_URL.
    host = os.getenv("MCP_HOST", "127.0.0.1")
    port = int(os.getenv("MCP_PORT", "8100"))
    mcp.run(transport="streamable-http", host=host, port=port)
