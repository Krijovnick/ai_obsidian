"""
Чтение заметок Obsidian без протокола.

server.py оборачивает list_notes, search_notes и read_note в MCP-tools.
"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


def vault() -> Path:
    """Папка хранилища. OBSIDIAN_VAULT читается на каждый вызов."""
    raw = os.getenv("OBSIDIAN_VAULT", "").strip()
    if not raw:
        raise ValueError("Задай OBSIDIAN_VAULT в .env — путь к папке хранилища.")
    return Path(raw)


def iter_notes() -> list[Path]:
    """Все .md файлы в vault, кроме служебной папки .obsidian."""
    root = vault()
    if not root.is_dir():
        raise FileNotFoundError(f"Vault не найден: {root}")

    notes: list[Path] = []
    for path in root.rglob("*.md"):
        if ".obsidian" in path.parts:
            continue
        notes.append(path)
    return sorted(notes)


def rel_path(path: Path) -> str:
    """Относительный путь заметки — так его видят tools и /ask."""
    return path.relative_to(vault()).as_posix()


def list_notes(limit: int = 50) -> str:
    """Текст со списком заметок. Тот же формат, что у MCP-tool list_notes."""
    notes = iter_notes()
    shown = notes[: max(1, min(limit, 200))]
    lines = [f"Всего заметок: {len(notes)}. Показано: {len(shown)}.", ""]
    lines.extend(f"- {rel_path(p)}" for p in shown)
    return "\n".join(lines)


def _snippet(text: str, query: str) -> str:
    """Короткий фрагмент вокруг первого совпадения."""
    needle = query.lower()
    idx = text.lower().find(needle)
    if idx < 0:
        return "(совпадение только в имени файла)"

    start = max(0, idx - 80)
    end = min(len(text), idx + len(query) + 120)
    snippet = text[start:end].replace("\n", " ").strip()
    if start > 0:
        snippet = "…" + snippet
    if end < len(text):
        snippet = snippet + "…"
    return snippet


def search_notes(query: str, limit: int = 10) -> str:
    """Поиск подстроки. Тот же текст, что у MCP-tool search_notes.

    Совпадения идут в порядке путей и обрываются на limit,
    без пересортировки по score.
    """
    query = query.strip()
    if not query:
        return "Пустой запрос — укажи query."

    needle = query.lower()
    hits: list[str] = []
    cap = max(1, min(limit, 30))

    for path in iter_notes():
        if len(hits) >= cap:
            break

        rel = rel_path(path)
        name_hit = needle in path.stem.lower() or needle in rel.lower()

        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError as exc:
            hits.append(f"## {rel}\n(не удалось прочитать: {exc})")
            continue

        if not name_hit and needle not in text.lower():
            continue

        hits.append(f"## {rel}\n{_snippet(text, query)}")

    if not hits:
        return f"Ничего не найдено по запросу: {query!r}"

    return f"Найдено совпадений (показано {len(hits)}):\n\n" + "\n\n".join(hits)


def read_note(path: str) -> str:
    """Текст одной заметки. Тот же формат, что у MCP-tool read_note."""
    rel = path.strip().lstrip("/\\")
    root = vault()
    target = (root / rel).resolve()

    try:
        target.relative_to(root.resolve())
    except ValueError:
        return "Ошибка: путь выходит за пределы хранилища."

    if not target.is_file():
        return f"Заметка не найдена: {rel}"

    if target.suffix.lower() != ".md":
        return "Можно читать только .md файлы."

    text = target.read_text(encoding="utf-8", errors="ignore")
    max_chars = 12_000
    if len(text) > max_chars:
        text = text[:max_chars] + "\n\n…[обрезано]"

    return f"# {rel}\n\n{text}"
