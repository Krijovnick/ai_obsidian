"""
Чтение заметок Obsidian без протокола.

nlweb_server.py собирает ответ POST /ask через find_notes:
полный обход хранилища и сортировка по score.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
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


def _excerpt(text: str, query: str, width: int = 2000) -> str:
    """Фрагмент подлиннее — его уходит в Schema.org и в промпт generate."""
    idx = text.lower().find(query.lower())
    if idx < 0:
        chunk = text[:width]
        start, end = 0, min(len(text), width)
    else:
        start = max(0, idx - width // 4)
        end = min(len(text), start + width)
        chunk = text[start:end]
    chunk = chunk.strip()
    if start > 0:
        chunk = "…" + chunk
    if end < len(text):
        chunk = chunk + "…"
    return chunk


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


@dataclass
class NoteHit:
    """Одно совпадение для NLWeb: путь, оценка, короткий и длинный фрагмент."""

    rel: str
    name: str
    snippet: str
    excerpt: str
    score: float


def _score(rel: str, stem: str, needle: str, in_body: bool) -> float:
    stem_l = stem.lower()
    rel_l = rel.lower()
    if stem_l == needle or stem_l.startswith(needle):
        return 1.0
    if needle in stem_l:
        return 0.85
    if needle in rel_l:
        return 0.7
    if in_body:
        return 0.45
    return 0.0


def find_notes(query: str, limit: int = 8) -> list[NoteHit]:
    """Все совпадения по имени и тексту, лучшие сверху.

    В отличие от search_notes, здесь обход полный и порядок по score.
    Так /ask отдаёт топ, а не первые файлы в алфавите.
    """
    query = query.strip()
    if not query:
        return []

    needle = query.lower()
    cap = max(1, min(limit, 20))
    hits: list[NoteHit] = []

    for path in iter_notes():
        rel = rel_path(path)
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue

        in_body = needle in text.lower()
        score = _score(rel, path.stem, needle, in_body)
        if score <= 0:
            continue

        hits.append(
            NoteHit(
                rel=rel,
                name=path.stem,
                snippet=_snippet(text, query),
                excerpt=_excerpt(text, query),
                score=score,
            )
        )

    hits.sort(key=lambda hit: (-hit.score, hit.rel))
    return hits[:cap]
