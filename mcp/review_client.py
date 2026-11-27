"""Клиент A2A: чат отдаёт ревьюеру уже готовый ответ."""

from __future__ import annotations

import os

import httpx
from a2a.client import ClientConfig, create_client
from a2a.client.errors import A2AClientError, AgentCardResolutionError
from a2a.helpers import get_artifact_text, get_message_text, new_text_message
from a2a.types import Role, SendMessageRequest, TaskState

REVIEWER_URL = os.getenv("REVIEWER_AGENT_URL", "http://127.0.0.1:10000").rstrip("/")

_BAD_STATES = {
    TaskState.TASK_STATE_FAILED,
    TaskState.TASK_STATE_REJECTED,
    TaskState.TASK_STATE_CANCELED,
}


class ReviewError(RuntimeError):
    """Ревьюер не ответил."""


def review_message(question: str, answer: str) -> str:
    return f"Вопрос:\n{question.strip()}\n\nОтвет:\n{answer.strip()}"


def _task_text(task) -> str:
    chunks = [get_artifact_text(artifact).strip() for artifact in task.artifacts]
    body = "\n".join(chunk for chunk in chunks if chunk)
    if body:
        return body
    if task.status.HasField("message"):
        return get_message_text(task.status.message).strip()
    return ""


async def request_review(
    question: str,
    answer: str,
    url: str | None = None,
    timeout: float = 120,
) -> str:
    """Отправить вопрос и ответ ревьюеру, вернуть текст рецензии."""
    base_url = (url or REVIEWER_URL).rstrip("/")
    payload = review_message(question, answer)
    http = httpx.AsyncClient(timeout=timeout)
    client = None
    try:
        client = await create_client(
            base_url,
            client_config=ClientConfig(streaming=False, httpx_client=http),
        )
        request = SendMessageRequest(
            message=new_text_message(payload, role=Role.ROLE_USER)
        )
        final = ""
        async for chunk in client.send_message(request):
            if chunk.HasField("task"):
                task = chunk.task
                final = _task_text(task)
                if task.status.state in _BAD_STATES:
                    raise ReviewError(final or "Ревьюер завершил задачу с ошибкой.")
            elif chunk.HasField("message"):
                final = get_message_text(chunk.message).strip()
            elif chunk.HasField("artifact_update"):
                piece = get_artifact_text(chunk.artifact_update.artifact).strip()
                if piece:
                    final = piece
        if not final:
            raise ReviewError("Ревьюер вернул пустой ответ.")
        return final
    except ReviewError:
        raise
    except (httpx.ConnectError, httpx.TimeoutException, AgentCardResolutionError) as exc:
        raise ReviewError(f"Ревьюер недоступен ({base_url}): {exc}") from exc
    except A2AClientError as exc:
        raise ReviewError(f"Ошибка A2A ({base_url}): {exc}") from exc
    finally:
        if client is not None:
            await client.close()
        else:
            await http.aclose()
