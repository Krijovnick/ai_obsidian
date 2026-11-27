"""
Слой LLM: сюда кладём конкретного провайдера.

client.py знает только про интерфейс Llm — без DeepSeek/OpenAI.
Чтобы заменить модель: напиши новый класс (как DeepSeekLlm) и подключи в create_llm().
"""

from __future__ import annotations

import json
import os
from abc import ABC, abstractmethod
from dataclasses import dataclass, field

from openai import OpenAI


@dataclass
class ToolCall:
    """Один вызов tool, который вернула модель."""

    id: str
    name: str
    arguments: dict


@dataclass
class LlmReply:
    """Ответ модели за один шаг: текст и/или запросы tool'ов."""

    content: str | None = None
    tool_calls: list[ToolCall] = field(default_factory=list)

    @property
    def wants_tools(self) -> bool:
        return bool(self.tool_calls)


class Llm(ABC):
    """Общий контракт. Любая новая LLM должна реализовать chat()."""

    @abstractmethod
    def chat(self, messages: list[dict], tools: list[dict]) -> LlmReply:
        """Один запрос к модели с историей и списком tools (OpenAI-формат)."""


class DeepSeekLlm(Llm):
    """DeepSeek через OpenAI-совместимый API."""

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        base_url: str | None = None,
    ) -> None:
        self.api_key = api_key or os.getenv("DEEPSEEK_API_KEY", "")
        self.model = model or os.getenv("DEEPSEEK_MODEL", "deepseek-chat")
        self.base_url = base_url or os.getenv(
            "DEEPSEEK_BASE_URL", "https://api.deepseek.com"
        )
        if not self.api_key:
            raise ValueError(
                "Задай DEEPSEEK_API_KEY в файле .env (см. .env.example)"
            )
        self._client = OpenAI(api_key=self.api_key, base_url=self.base_url)

    def chat(self, messages: list[dict], tools: list[dict]) -> LlmReply:
        # Пустой список tools — обычный ответ текстом (так зовёт NLWeb).
        kwargs: dict = {"model": self.model, "messages": messages}
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"
        response = self._client.chat.completions.create(**kwargs)
        message = response.choices[0].message
        tool_calls: list[ToolCall] = []

        for tc in message.tool_calls or []:
            try:
                args = json.loads(tc.function.arguments or "{}")
            except json.JSONDecodeError:
                args = {}
            tool_calls.append(
                ToolCall(id=tc.id, name=tc.function.name, arguments=args)
            )

        return LlmReply(content=message.content, tool_calls=tool_calls)


def create_llm() -> Llm:
    """Фабрика: какая LLM используется в проекте.

    Сейчас только deepseek. Позже, например:
      if provider == "openai":
          return OpenAiLlm()
    """
    provider = os.getenv("LLM_PROVIDER", "deepseek").lower()
    if provider == "deepseek":
        return DeepSeekLlm()
    raise ValueError(
        f"Неизвестный LLM_PROVIDER={provider!r}. "
        "Сейчас поддерживается: deepseek"
    )
